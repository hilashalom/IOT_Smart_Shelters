# data_manager.py
# The Data Manager: the "brain" of the Smart Shelter system.
# Based on manager.py in the lecturer's SmartHome project: a console program
# (no window) that listens to the broker, saves data to the database and
# sends commands and alarms.
#
# What it does:
#   1. Saves every battery reading and every event to SQLite (database.py).
#   2. Decides which command to send to the locks (the GUI never sends
#      commands to the locks directly, it only sends requests to the Manager).
#   3. Publishes INFO / WARNING / ALARM events for the Main GUI and the BUTTON.
#
# Rules:
#   EMERGENCY                    -> ALARM + UNLOCK to all locks
#   CLEAR                        -> INFO only (the locks are NOT locked automatically)
#   lock status changed          -> INFO
#   LOCKED during an emergency   -> WARNING + UNLOCK again
#   GUI UNLOCK                   -> UNLOCK
#   GUI LOCK (normal mode)       -> LOCK
#   GUI LOCK during an emergency -> rejected, WARNING
#   battery level changed        -> LOW: WARNING, CRITICAL: ALARM, back to NORMAL: INFO
#   impossible battery voltage   -> ignored, not saved
#
# Database errors:
#   - An error while opening or saving is printed and does not stop the Manager, so
#     the shelters are unlocked in an emergency even if the event can't be saved.
#
# Restart during an emergency:
#   - The Manager finds the emergency in the saved events and unlocks the shelters
#     again. It stays in emergency until it receives CLEAR.
#
# Duplicates and loops:
#   - A repeated EMERGENCY / CLEAR, lock status or battery level is ignored,
#     so the same event is not sent again and again.
#   - The Manager does not subscribe to the topics it publishes
#     (lock/cmd and events), so it never reacts to its own messages.
#
# Run: python data_manager.py   (stop with Ctrl+C)

import time
import sqlite3
import database
from mqtt_init import (emergency_topic, control_topic, events_topic, shelters,
                       lock_cmd_topic, lock_sts_topic, battery_sts_topic,
                       battery_low_voltage, battery_critical_voltage, db_name,
                       parse_voltage)
from mqtt_client import Mqtt_client

# The events that mark the start and the end of an emergency in the database
emergency_started = "Emergency - unlocking all shelters"
emergency_ended = "Emergency ended"


def emergency_in_database(db_file=db_name):
    """Return True if the last emergency in the database has not ended yet."""
    try:
        return database.get_last_message((emergency_started, emergency_ended), db_file) == emergency_started
    except sqlite3.Error as e:
        print("Can't read the last emergency from the database:", e)
        return False


def battery_level(voltage):
    """Return NORMAL, LOW or CRITICAL for a battery voltage."""
    if voltage < battery_critical_voltage:
        return "CRITICAL"
    if voltage < battery_low_voltage:
        return "LOW"
    return "NORMAL"


class DataManager():

    def __init__(self, mc, db_file=db_name):
        self.mc = mc
        self.db_file = db_file
        try:
            database.init_db(db_file)
        except sqlite3.Error as e:
            print("Can't open the database:", e)
        # The state of the system, kept in memory
        self.emergency = emergency_in_database(db_file)
        self.lock_status = {}      # shelter_id -> "LOCKED" / "UNLOCKED"
        self.battery_level = {}    # shelter_id -> "NORMAL" / "LOW" / "CRITICAL"
        for shelter_id in shelters:
            self.lock_status[shelter_id] = "UNKNOWN"
            self.battery_level[shelter_id] = "UNKNOWN"

    # ---------- helpers ----------

    def save(self, add_row, *values):
        """Save a row with one of the add functions of database.py. An error is only printed."""
        try:
            add_row(*values, self.db_file)
        except sqlite3.Error as e:
            print("Not saved to the database:", e)

    def send_event(self, level, shelter_id, message):
        """Save an event to the database and send it to the GUI."""
        print(level, shelter_id, message)
        self.save(database.add_event, level, shelter_id, message)
        self.mc.publish_json(events_topic, {"level": level,
                                            "shelter_id": shelter_id,
                                            "message": message})

    def send_command(self, shelter_id, command):
        """Send LOCK / UNLOCK to the relay of one shelter."""
        print("Command to", shelter_id, ":", command)
        self.mc.publish_json(lock_cmd_topic(shelter_id), {"command": command})

    # ---------- incoming messages ----------

    def on_connected(self):
        """Called by Mqtt_client after every connection to the broker."""
        if self.emergency:
            # A RELAY may have started, or missed the command, while the Manager was away
            print("The emergency is still active")
            for shelter_id in shelters:
                self.send_command(shelter_id, "UNLOCK")

    def on_message(self, topic, data):
        """Called by Mqtt_client for every message. Finds the right handler."""
        if topic == emergency_topic:
            self.handle_emergency(data)
        elif topic == control_topic:
            self.handle_control_request(data)
        else:
            for shelter_id in shelters:
                if topic == lock_sts_topic(shelter_id):
                    self.handle_lock_status(shelter_id, data)
                elif topic == battery_sts_topic(shelter_id):
                    self.handle_battery(shelter_id, data)

    def handle_emergency(self, data):
        event = data.get("event")
        if event == "EMERGENCY":
            if self.emergency:
                return                      # duplicate, already in emergency
            self.emergency = True
            self.send_event("ALARM", "ALL", emergency_started)
            for shelter_id in shelters:
                self.send_command(shelter_id, "UNLOCK")
        elif event == "CLEAR":
            if not self.emergency:
                return                      # duplicate, already normal
            self.emergency = False
            # The shelters stay open; locking them is the operator's decision
            self.send_event("INFO", "ALL", emergency_ended)
        else:
            print("Unknown emergency event ignored:", data)

    def handle_lock_status(self, shelter_id, data):
        status = data.get("status")
        if status not in ("LOCKED", "UNLOCKED"):
            print("Unknown lock status ignored:", data)
            return
        if status != self.lock_status[shelter_id]:
            self.lock_status[shelter_id] = status
            self.send_event("INFO", shelter_id, "Shelter " + status.lower())
        # During an emergency a shelter must stay open. A RELAY that starts now
        # also reports LOCKED, because every lock starts locked.
        if status == "LOCKED" and self.emergency:
            self.send_event("WARNING", shelter_id,
                            "Shelter locked during emergency - sending UNLOCK")
            self.send_command(shelter_id, "UNLOCK")

    def handle_control_request(self, data):
        action = data.get("action")
        target = data.get("shelter_id")
        if action not in ("LOCK", "UNLOCK"):
            print("Unknown action ignored:", data)
            return
        if target == "ALL":
            targets = shelters
        elif target in shelters:
            targets = [target]
        else:
            print("Unknown shelter ignored:", data)
            return
        if action == "LOCK" and self.emergency:
            self.send_event("WARNING", target, "Lock rejected during emergency")
            return
        for shelter_id in targets:
            self.send_command(shelter_id, action)

    def handle_battery(self, shelter_id, data):
        voltage = parse_voltage(data.get("voltage"))
        if voltage is None:
            print("Bad battery value ignored:", data)
            return
        self.save(database.add_battery_reading, shelter_id, voltage)
        level = battery_level(voltage)
        old_level = self.battery_level[shelter_id]
        if level == old_level:
            return                          # same level, no new event
        self.battery_level[shelter_id] = level
        if level == "LOW":
            self.send_event("WARNING", shelter_id, "Battery low (" + str(voltage) + " V)")
        elif level == "CRITICAL":
            self.send_event("ALARM", shelter_id,
                            "Battery critical (" + str(voltage) + " V) - lock may fail to unlock")
        elif old_level != "UNKNOWN":
            # Sent only if there was an earlier reading, so not when the Manager starts
            self.send_event("INFO", shelter_id, "Battery back to normal (" + str(voltage) + " V)")


def main():
    mc = Mqtt_client("Manager")
    manager = DataManager(mc)
    mc.on_connected_to_form = manager.on_connected
    mc.on_message_to_form = manager.on_message
    # The Manager listens to these topics only (not to lock/cmd and events)
    mc.subscribe_to(emergency_topic)
    mc.subscribe_to(control_topic)
    for shelter_id in shelters:
        mc.subscribe_to(lock_sts_topic(shelter_id))
        mc.subscribe_to(battery_sts_topic(shelter_id))
    mc.connect_to()
    print("Data Manager is running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)       # all the work is done in the MQTT callbacks
    except KeyboardInterrupt:
        print("Interrupted by keyboard")
    mc.disconnect_from()


if __name__ == "__main__":
    main()
