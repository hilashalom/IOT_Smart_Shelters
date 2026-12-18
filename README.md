# Smart Shelter – IoT-Based Municipal Emergency Shelter Management System

Final project, course "IoT Software Development for Smart City Environments" (65348), HIT.

An academic simulation of a city control system that **automatically unlocks public
shelters when a war-time emergency siren is received**, and lets the municipal control
center monitor the shelter locks and their backup batteries and control them remotely.
No physical locks, Home Front Command services or real city infrastructure are connected.

## Components
| File | Role |
|---|---|
| `mqtt_init.py` | Settings: broker, topics, shelters, battery thresholds |
| `mqtt_client.py` | Shared MQTT client class (based on the course `Mqtt_client`) |
| `BUTTON.py` | Emulator: city emergency button (EMERGENCY / CLEAR) |
| `RELAY.py` | Emulator: shelter smart lock (LOCK / UNLOCK) |
| `BATTERY.py` | Emulator: lock backup battery voltage |
| `data_manager.py` | Collects messages, stores them in SQLite, runs the control logic, sends Info/Warning/Alarm |
| `database.py` | SQLite helper functions |
| `main_gui.py` | Main GUI: shelters status, lock controls, Info/Warning/Alarm log |

*(The Data Manager, database and GUI are added in the next development stages.)*

## Technologies
Python 3.14, paho-mqtt 2.2.0, PyQt5 5.15.11, SQLite (`sqlite3`), JSON.
MQTT broker: public `broker.hivemq.com:1883`, topic prefix `smart_shelter/6518`.

## Installation
```
pip install -r requirements.txt
```

## Tests
Stage 1 – broker connection:
```
python test_connection.py
```
Expected output: `TEST PASSED: message sent and received through the broker`

Stage 2 – emulators:
```
.\start_all.bat
```
Opens 5 windows: BUTTON, RELAY x2, BATTERY x2. Watch the messages with any MQTT monitor
(for example the Assignment A3 Monitor GUI) subscribed to `smart_shelter/6518/#`, and test a lock
by publishing `{"command": "UNLOCK"}` to `smart_shelter/6518/shelter_01/lock/cmd`.

Stage 3 – database:
```
python test_database.py
```
Creates a separate test database, writes 2 battery readings and 2 events, reads them back and
deletes the test file. Expected output ends with: `TEST PASSED: database works`

Stage 4 – Data Manager:
```
python test_data_manager.py
```
Checks every Manager rule without a broker (a fake MQTT client and a separate test database).
Expected output ends with: `TEST PASSED: data manager rules work`.
To run the full system so far: `.\start_all.bat` (now also opens the Data Manager console window).

Stage 5 – Main GUI:
```
.\start_all.bat
```
Opens the Data Manager, the Main GUI and the 5 emulator windows. In the Main GUI check: both
locks show LOCKED, the voltages update every 5 seconds, Unlock / Lock buttons change the lock
status, the emergency button turns the system status to EMERGENCY and opens both shelters,
Lock All is rejected during an emergency, and a low "Set voltage" value shows a WARNING / ALARM.
Note: the GUI shows "Unknown" for a lock until the RELAY reports its status, so start the GUI
before the RELAY windows (start_all.bat already does this).

Stage 6 – integration test (the demo scenarios):

Routine:
1. Run `.\start_all.bat`. The locks show Unknown, then LOCKED. Voltages update every 5 seconds.
2. Main GUI: Unlock shelter_01, then Lock shelter_01 -> two INFO events.
3. BATTERY shelter_02: Set voltage 11.2 -> WARNING, 10.3 -> ALARM, 12.5 -> INFO "Battery back to normal".

Emergency:
4. Press the BUTTON -> ALARM, both locks UNLOCKED (green), system status EMERGENCY.
5. Main GUI: Lock shelter_01 -> WARNING "Lock rejected during emergency", the lock stays open.
6. Press the BUTTON again -> INFO "Emergency ended", the locks stay open.
7. Check the database (in a new PowerShell window, in the project folder):
```
python -c "import database; [print(r) for r in database.get_last_events(20)]"
python -c "import database; [print(r) for r in database.get_last_battery_readings(5)]"
```
