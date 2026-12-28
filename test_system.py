# test_system.py
# Stage 6 test: runs the whole system and repeats the demo scenarios of the README.
# The Data Manager, the Main GUI and all the emulators run together in this program,
# with hidden windows and the real broker, so it needs an internet connection.
# It uses its own topics and database, so it does not disturb a running system.
# Run: python test_system.py

import io
import os
import random
import socket
import sys
import threading
import time
os.environ["QT_QPA_PLATFORM"] = "offscreen"     # no windows on the screen
from PyQt5.QtWidgets import QApplication, QPushButton
import mqtt_init

# The other files copy these settings when they are imported, so change them first
real_topic = mqtt_init.base_topic
mqtt_init.base_topic = real_topic + "-test" + str(random.randrange(1, 10000000))
for name in ("emergency_topic", "control_topic", "events_topic"):
    setattr(mqtt_init, name, getattr(mqtt_init, name).replace(real_topic, mqtt_init.base_topic))
mqtt_init.db_name = "test_system.db"

import database
import data_manager
import main_gui
import mqtt_client
import BATTERY
import BUTTON
import RELAY

if os.path.exists(mqtt_init.db_name):
    os.remove(mqtt_init.db_name)

# The programs print every message. Keep that text and show it only if a check fails.
screen = sys.stdout
sys.stdout = programs_output = io.StringIO()

app = QApplication([])
windows = []
results = []


def wait_for(condition, seconds=10):
    """Keep the windows working until the condition is true. Return False if it takes too long."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


def check(name, condition):
    results.append(condition)
    print("PASS" if condition else "FAIL", "-", name, file=screen, flush=True)


def finish():
    """Close the connections, delete the test database and print the result."""
    for window in windows:
        window.mc.disconnect_from()
    time.sleep(1)       # let the Manager save the last messages
    if os.path.exists(mqtt_init.db_name):
        os.remove(mqtt_init.db_name)
    sys.stdout = screen
    if all(results):
        print("TEST PASSED: the whole system works")
        sys.exit(0)
    print("\nOutput of the programs:\n" + programs_output.getvalue())
    print("TEST FAILED")
    sys.exit(1)


def open_window(window):
    windows.append(window)
    window.show()
    if not wait_for(lambda: window.mc.connected, 30):
        check(window.windowTitle() + " connected to the broker", False)
        finish()
    return window


def locks():
    """The real status of the locks, from the RELAY windows."""
    return [relay.connectionDock.status for relay in relays]


def gui_column(column):
    return [gui.table.item(row, column).text() for row in range(gui.table.rowCount())]


def click(text):
    """Click a button of the Main GUI, found by its text."""
    [button for button in gui.findChildren(QPushButton) if button.text() == text][0].click()


def connection_labels():
    return [gui.eConnection.text()] + [window.connectionDock.eConnectbtn.text()
                                       for window in [button] + relays + batteries]


def set_voltage(battery, voltage):
    battery.connectionDock.eSetValue.setText(voltage)
    battery.connectionDock.eSetBtn.click()


# 1. Start everything in the same order as start_all.bat
threading.Thread(target=data_manager.main, daemon=True).start()
if not wait_for(lambda: "connected OK" in programs_output.getvalue(), 30):
    check("Data Manager connected to the broker", False)
    finish()
gui = open_window(main_gui.MainWindow())
button = open_window(BUTTON.MainWindow())
wait_for(lambda: False, 1)      # give the subscriptions time to be registered
relays = [open_window(RELAY.MainWindow(shelter_id)) for shelter_id in mqtt_init.shelters]
batteries = [open_window(BATTERY.MainWindow(shelter_id)) for shelter_id in mqtt_init.shelters]
check("start -> the GUI shows both shelters LOCKED",
      wait_for(lambda: gui_column(main_gui.COL_LOCK) == ["LOCKED", "LOCKED"]))
check("start -> system status NORMAL", gui.eSystemStatus.text() == "NORMAL")

# 2. Lock and unlock one shelter from the GUI
gui.table.cellWidget(0, main_gui.COL_UNLOCK_BTN).click()
check("GUI Unlock shelter_01 -> only shelter_01 opens",
      wait_for(lambda: gui_column(main_gui.COL_LOCK) == ["UNLOCKED", "LOCKED"])
      and locks() == ["UNLOCKED", "LOCKED"])
gui.table.cellWidget(0, main_gui.COL_LOCK_BTN).click()
check("GUI Lock shelter_01 -> both locked",
      wait_for(lambda: gui_column(main_gui.COL_LOCK) == ["LOCKED", "LOCKED"]))

# 3. Battery levels
for voltage, level, message in (("11.2", "LOW", "Battery low"),
                                ("10.3", "CRITICAL", "Battery critical"),
                                ("12.5", "NORMAL", "Battery back to normal")):
    set_voltage(batteries[1], voltage)
    check("shelter_02 battery " + voltage + " V -> " + level + " and an event",
          wait_for(lambda: gui_column(main_gui.COL_BATTERY)[1] == level
                   and message in gui.eLog.toPlainText()))

# 4. The connection is lost and comes back. The next steps check that everything still works.
for window in windows:
    window.mc.client.socket().shutdown(socket.SHUT_RDWR)
check("connection lost -> every window shows Disconnected",
      wait_for(lambda: set(connection_labels()) == {"Disconnected"}))
check("connection back -> every window shows Connected",
      wait_for(lambda: set(connection_labels()) == {"Connected"}, 30))
wait_for(lambda: False, 1)      # give the subscriptions time to be registered

# 5. Emergency. A message that is not a JSON object comes first and must not stop anything.
button.mc.publish_json(mqtt_init.emergency_topic, 5)
button.connectionDock.ePushtbtn.click()
check("EMERGENCY -> both shelters open", wait_for(lambda: locks() == ["UNLOCKED", "UNLOCKED"]))
check("EMERGENCY -> the GUI shows it",
      wait_for(lambda: gui.eSystemStatus.text() == "EMERGENCY"
               and gui_column(main_gui.COL_LOCK) == ["UNLOCKED", "UNLOCKED"]))
click("Lock All")
check("GUI Lock All during the emergency -> rejected",
      wait_for(lambda: "Lock rejected during emergency" in gui.eLog.toPlainText())
      and locks() == ["UNLOCKED", "UNLOCKED"])
second_gui = open_window(main_gui.MainWindow())
check("a GUI opened during the emergency -> shows EMERGENCY",
      second_gui.eSystemStatus.text() == "EMERGENCY")

# 6. End of the emergency
button.connectionDock.ePushtbtn.click()
check("CLEAR -> system status NORMAL, the shelters stay open",
      wait_for(lambda: gui.eSystemStatus.text() == "NORMAL"
               and "Emergency ended" in gui.eLog.toPlainText())
      and locks() == ["UNLOCKED", "UNLOCKED"])
click("Lock All")
check("GUI Lock All after the emergency -> both locked",
      wait_for(lambda: locks() == ["LOCKED", "LOCKED"]))

# 7. The GUI is disconnected when an emergency starts
gui.mc.disconnect_from()
button.connectionDock.ePushtbtn.click()
wait_for(lambda: locks() == ["UNLOCKED", "UNLOCKED"])
gui.mc.connect_to()
check("the GUI connects again during the emergency -> shows EMERGENCY",
      wait_for(lambda: gui.eConnection.text() == "Connected"
               and gui.eSystemStatus.text() == "EMERGENCY"))
button.connectionDock.ePushtbtn.click()
wait_for(lambda: gui.eSystemStatus.text() == "NORMAL")
wait_for(lambda: False, 1)      # give the subscriptions time to be registered
click("Lock All")
wait_for(lambda: locks() == ["LOCKED", "LOCKED"])

# 8. The siren message does not reach the Manager
real_publish = button.mc.publish_json
button.mc.publish_json = lambda topic, data: None       # the message is lost
button.connectionDock.ePushtbtn.click()
button.mc.publish_json = real_publish
check("the siren message is lost -> sent again, both shelters open",
      wait_for(lambda: locks() == ["UNLOCKED", "UNLOCKED"]))
check("the Manager confirms the emergency -> the button stops repeating",
      wait_for(lambda: not button.connectionDock.repeat_timer.isActive()))

# 9. Database
levels = [row[3] for row in database.get_last_events(100)]
voltages = [voltage for time_text, voltage in database.get_battery_history("shelter_02")]
check("INFO, WARNING and ALARM events are saved", {"INFO", "WARNING", "ALARM"} <= set(levels))
check("the critical battery reading and the recovery are saved",
      voltages != [] and min(voltages) < mqtt_init.battery_critical_voltage < voltages[-1])

# 10. A program that starts without a connection
mqtt_client.broker_host, mqtt_client.broker_port = "127.0.0.1", 1      # no broker is there
offline_button = BUTTON.MainWindow()
windows.append(offline_button)
check("start without a connection -> the window opens and keeps trying",
      wait_for(lambda: "can't reach the broker" in programs_output.getvalue())
      and offline_button.connectionDock.eConnectbtn.text() == "Connecting...")

finish()
