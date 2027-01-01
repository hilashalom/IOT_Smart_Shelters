# test_data_manager.py
# Stage 4 test: checks every rule of the Data Manager WITHOUT a broker.
# Instead of the real MQTT client we use a small fake client that only
# remembers what the Manager publishes. A separate test database is used.
# Run: python test_data_manager.py

import os
from types import SimpleNamespace
import database
from data_manager import DataManager
from mqtt_client import Mqtt_client
from mqtt_init import (emergency_topic, control_topic, events_topic,
                       lock_cmd_topic, lock_sts_topic, battery_sts_topic)


class FakeMqttClient():
    """Remembers the published messages instead of sending them."""

    def __init__(self):
        """Start with an empty list of sent messages."""
        self.sent = []

    def publish_json(self, topic, data, qos=1):
        """Save the message instead of sending it to the broker."""
        self.sent.append((topic, data))


test_db = "test_manager.db"
if os.path.exists(test_db):
    os.remove(test_db)
database.init_db(test_db)

mc = FakeMqttClient()
manager = DataManager(mc, test_db)
results = []


def receive(topic, data):
    """Simulate a message from the broker and return what the Manager sent."""
    mc.sent = []
    manager.on_message(topic, data)
    return mc.sent


def commands(sent):
    """Return the lock commands from the sent messages as (shelter_id, command) pairs."""
    return [(t.split("/")[2], d["command"]) for t, d in sent if t.endswith("/lock/cmd")]


def events(sent):
    """Return the events from the sent messages as (level, shelter_id, message)."""
    return [(d["level"], d["shelter_id"], d["message"]) for t, d in sent if t == events_topic]


def check(name, condition):
    """Save the result of one check and print PASS or FAIL."""
    results.append(condition)
    print("PASS" if condition else "FAIL", "-", name)


# 1. Lock reports at start-up
sent = receive(lock_sts_topic("shelter_01"), {"status": "LOCKED"})
check("first lock report -> INFO", events(sent) == [("INFO", "shelter_01", "Shelter locked")])
sent = receive(lock_sts_topic("shelter_01"), {"status": "LOCKED"})
check("same lock report again -> nothing", sent == [])

# 2. GUI requests in normal mode
sent = receive(control_topic, {"action": "UNLOCK", "shelter_id": "shelter_01"})
check("GUI UNLOCK shelter_01 -> UNLOCK command", commands(sent) == [("shelter_01", "UNLOCK")])
sent = receive(control_topic, {"action": "LOCK", "shelter_id": "ALL"})
check("GUI LOCK ALL (normal) -> LOCK to both",
      commands(sent) == [("shelter_01", "LOCK"), ("shelter_02", "LOCK")])
sent = receive(control_topic, {"action": "OPEN", "shelter_id": "shelter_01"})
check("unknown action -> ignored", sent == [])
sent = receive(control_topic, {"action": "LOCK", "shelter_id": "shelter_99"})
check("unknown shelter -> ignored", sent == [])

# 3. Emergency
sent = receive(emergency_topic, {"event": "EMERGENCY"})
check("EMERGENCY -> ALARM", events(sent) == [("ALARM", "ALL", "Emergency - unlocking all shelters")])
check("EMERGENCY -> UNLOCK to both",
      commands(sent) == [("shelter_01", "UNLOCK"), ("shelter_02", "UNLOCK")])
sent = receive(emergency_topic, {"event": "EMERGENCY"})
check("second EMERGENCY (duplicate) -> nothing", sent == [])

sent = receive(lock_sts_topic("shelter_01"), {"status": "UNLOCKED"})
check("lock became UNLOCKED -> INFO", events(sent) == [("INFO", "shelter_01", "Shelter unlocked")])

sent = receive(control_topic, {"action": "LOCK", "shelter_id": "shelter_01"})
check("GUI LOCK during emergency -> rejected, WARNING",
      commands(sent) == [] and events(sent) == [("WARNING", "shelter_01", "Lock rejected during emergency")])

sent = receive(lock_sts_topic("shelter_02"), {"status": "LOCKED"})
check("LOCKED during emergency -> WARNING + UNLOCK",
      commands(sent) == [("shelter_02", "UNLOCK")] and events(sent)[-1][0] == "WARNING")

# 4. End of emergency
sent = receive(emergency_topic, {"event": "CLEAR"})
check("CLEAR -> INFO only, no auto-lock",
      commands(sent) == [] and events(sent) == [("INFO", "ALL", "Emergency ended")])
sent = receive(control_topic, {"action": "LOCK", "shelter_id": "shelter_01"})
check("GUI LOCK after CLEAR -> LOCK command", commands(sent) == [("shelter_01", "LOCK")])

# 5. Battery levels
sent = receive(battery_sts_topic("shelter_01"), {"voltage": 12.6})
check("first NORMAL reading -> no event", sent == [])
sent = receive(battery_sts_topic("shelter_01"), {"voltage": 12.5})
check("NORMAL again -> no event", sent == [])
sent = receive(battery_sts_topic("shelter_01"), {"voltage": 11.2})
check("LOW -> WARNING", [e[0] for e in events(sent)] == ["WARNING"])
sent = receive(battery_sts_topic("shelter_01"), {"voltage": 11.1})
check("LOW again -> no new event", sent == [])
sent = receive(battery_sts_topic("shelter_01"), {"voltage": 10.2})
check("CRITICAL -> ALARM", [e[0] for e in events(sent)] == ["ALARM"])
sent = receive(battery_sts_topic("shelter_01"), {"voltage": 12.6})
check("back to NORMAL -> INFO", [e[0] for e in events(sent)] == ["INFO"])
sent = receive(battery_sts_topic("shelter_01"), {"voltage": "abc"})
check("bad voltage -> ignored", sent == [])
for voltage in (float("nan"), float("inf"), -5, 999, 10 ** 400, None):
    sent = receive(battery_sts_topic("shelter_01"), {"voltage": voltage})
    check("impossible voltage " + str(voltage)[:10] + " -> ignored", sent == [])

# 6. Messages that are not a JSON object must not reach the Manager.
# The real client is used here, but it never connects to the broker.
client = Mqtt_client("Test")
received = []
client.on_message_to_form = lambda topic, data: received.append(data)
for payload in (b"5", b"null", b'"text"', b"[1, 2]", b"", b"not json", b"[" * 200000):
    client.on_message(None, None, SimpleNamespace(topic=emergency_topic, payload=payload))
check("messages that are not a JSON object -> ignored", received == [])
client.on_message(None, None, SimpleNamespace(topic=emergency_topic, payload=b'{"event": "EMERGENCY"}'))
check("a good message after them -> received", received == [{"event": "EMERGENCY"}])

# 7. Database
readings = database.get_last_battery_readings(100, test_db)
saved_events = database.get_last_events(100, test_db)
check("6 battery readings saved in the DB", len(readings) == 6)
check("10 events saved in the DB", len(saved_events) == 10)
print("Last 3 events in the DB:")
for row in saved_events[:3]:
    print("  ", row)

# 8. The database is locked by another program
other_program = database.create_connection(test_db)
other_program.execute("BEGIN IMMEDIATE")
sent = receive(emergency_topic, {"event": "EMERGENCY"})
check("EMERGENCY with a locked database -> UNLOCK to both",
      commands(sent) == [("shelter_01", "UNLOCK"), ("shelter_02", "UNLOCK")])
check("EMERGENCY with a locked database -> ALARM", [e[0] for e in events(sent)] == ["ALARM"])
sent = receive(battery_sts_topic("shelter_01"), {"voltage": 11.2})
check("LOW with a locked database -> WARNING", [e[0] for e in events(sent)] == ["WARNING"])
other_program.close()
receive(emergency_topic, {"event": "CLEAR"})
check("events are saved again after the lock is gone",
      database.get_last_events(1, test_db)[0][4] == "Emergency ended")

# 9. The Manager restarts
check("restart after CLEAR -> normal mode", not DataManager(mc, test_db).emergency)
receive(emergency_topic, {"event": "EMERGENCY"})
receive(control_topic, {"action": "LOCK", "shelter_id": "ALL"})     # adds one more event for ALL
manager = DataManager(mc, test_db)
mc.sent = []
manager.on_connected()
check("restart during an emergency -> UNLOCK to both",
      commands(mc.sent) == [("shelter_01", "UNLOCK"), ("shelter_02", "UNLOCK")])
sent = receive(control_topic, {"action": "LOCK", "shelter_id": "ALL"})
check("GUI LOCK after this restart -> rejected",
      commands(sent) == [] and [e[0] for e in events(sent)] == ["WARNING"])
receive(emergency_topic, {"event": "CLEAR"})
mc.sent = []
DataManager(mc, test_db).on_connected()
check("restart after the emergency ended -> no commands", mc.sent == [])

# 10. The Manager starts with a damaged database
with open(test_db, "w") as file:
    file.write("This is not a database")
manager = DataManager(mc, test_db)
sent = receive(emergency_topic, {"event": "EMERGENCY"})
check("EMERGENCY with a damaged database -> UNLOCK to both",
      commands(sent) == [("shelter_01", "UNLOCK"), ("shelter_02", "UNLOCK")])

os.remove(test_db)
print()
print(results.count(True), "of", len(results), "checks passed")
if all(results):
    print("TEST PASSED: data manager rules work")
else:
    print("TEST FAILED")
