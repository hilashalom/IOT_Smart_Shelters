# Smart Shelter – IoT-Based Municipal Emergency Shelter Management System

Final project, course "IoT Software Development for Smart City Environments" (65348), HIT.

Team: Hila Shalom, Yam Pilosof, Niv Tzalah. Lecturer: Yury Yurchenko.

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
| `main_gui.py` | Main GUI: shelters status, lock controls, Info/Warning/Alarm log, DB history window |
| `battery_chart.py` | Battery history window: live voltage chart of the last 30 minutes (pyqtgraph) |
| `start_all.bat` | Starts the whole system on Windows |
| `test_*.py` | Tests of the development stages |

## Architecture
```
 BUTTON ──emergency/event──►┌──────────────┐──lock/cmd──► RELAY shelter_01 / shelter_02
 RELAY  ──lock/sts─────────►│ Data Manager │──events───► Main GUI
 BATTERY──battery/sts──────►│              │──────────► SQLite (smart_shelter.db)
 Main GUI ──control/request►└──────────────┘
          (all messages go through the MQTT broker, as JSON)
```
The Main GUI also listens to `lock/sts`, `battery/sts` and `emergency/event` to show the live status.
The GUI never sends commands to the locks: it sends a request, and the Data Manager decides.

## MQTT topics (prefix `smart_shelter/6518/`)
| Topic | From → To | Example |
|---|---|---|
| `emergency/event` | BUTTON → Manager, GUI | `{"event": "EMERGENCY"}` / `{"event": "CLEAR"}` |
| `shelter_0X/lock/cmd` | Manager → RELAY | `{"command": "UNLOCK"}` |
| `shelter_0X/lock/sts` | RELAY → Manager, GUI | `{"status": "UNLOCKED"}` |
| `shelter_0X/battery/sts` | BATTERY → Manager, GUI | `{"voltage": 12.4}` |
| `control/request` | GUI → Manager | `{"action": "LOCK", "shelter_id": "ALL"}` |
| `events` | Manager → GUI, BUTTON | `{"level": "WARNING", "shelter_id": "shelter_01", "message": "..."}` |

No message is retained.

## Data Manager rules
| Received | Action |
|---|---|
| EMERGENCY | ALARM + UNLOCK to all shelters |
| CLEAR | INFO "Emergency ended" (the shelters are not locked automatically) |
| New lock status | INFO "Shelter locked / unlocked" |
| LOCKED during an emergency | WARNING + UNLOCK again |
| GUI UNLOCK | UNLOCK |
| GUI LOCK | LOCK in normal mode; rejected with WARNING during an emergency |
| Battery ≥ 11.5 V / 10.5–11.5 V / < 10.5 V | NORMAL / LOW → WARNING / CRITICAL → ALARM (an event only when the level changes) |
| Impossible voltage (below 0 or above 16 V, or not a number) | Ignored, not saved |
| Manager restarts during an emergency | Finds the emergency in the database and sends UNLOCK to all shelters again |

Reliability:
- The BUTTON repeats EMERGENCY every 5 seconds until the Manager confirms it with an ALARM event.
- If the database is locked or unavailable, the Manager prints the error and keeps working, so the shelters still open.
- Every window shows `Disconnected` when the broker connection is lost, and reconnects by itself (keepalive 15 s).
- After a restart, the Main GUI and the BUTTON read the saved events and show an emergency that is still active.

## Database (`smart_shelter.db`)
- `battery_readings(id, shelter_id, timestamp, voltage)` – every battery reading
- `events(id, timestamp, shelter_id, level, message)` – every INFO / WARNING / ALARM event

## Run
```
.\start_all.bat
```
Main GUI buttons: Lock / Unlock per shelter, Lock All, Unlock All, Show DB history (last 20 events)
and Show battery history (voltage chart of the last 30 minutes, updated every 5 seconds).

Before starting, close all the windows of a previous run (including the black console windows),
otherwise two Data Managers will save every message twice.

## Limitations
- The public broker has no authentication.
- The simulation does not check that a door was physically opened.
- A real system would need security, backup and manual emergency opening.

## Technologies
Python 3.14, paho-mqtt 2.2.0, PyQt5 5.15.11, pyqtgraph 0.14.0 (battery chart), SQLite (`sqlite3`), JSON.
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
4. Main GUI: press "Show battery history" -> the chart shows the three changes of shelter_02.

Emergency:
5. Press the BUTTON -> ALARM, both locks UNLOCKED (green), system status EMERGENCY.
6. Main GUI: Lock shelter_01 (and Lock All) -> WARNING "Lock rejected during emergency", the locks stay open.
7. Press the BUTTON again -> INFO "Emergency ended", the locks stay open. Lock All -> back to routine.
8. Check the database: press "Show DB history" in the Main GUI, or in a new PowerShell window run:
```
python -c "import database; [print(r) for r in database.get_last_events(20)]"
python -c "import database; [print(r) for r in database.get_last_battery_readings(5)]"
```

Stage 7 – battery chart and whole system:
```
python test_battery_chart.py
python test_system.py
```
`test_battery_chart.py` checks the chart with a separate test database.
`test_system.py` runs the Data Manager, the Main GUI and all the emulators together (hidden windows,
own topics and database) against the real broker, repeats the demo scenarios, and also checks a lost
connection, a lost siren message, a GUI opened during an emergency and a start without a connection. It needs internet.
Expected output ends with: `TEST PASSED: the whole system works`

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| start_all.bat is not recognized | In PowerShell write .\start_all.bat, from the project folder. |
| Every event appears twice | Windows from an old run are still open, so two Data Managers run. Close all windows and start again. |
| A lock shows Unknown | The GUI did not get a report from the RELAY yet. Wait a few seconds, or close all windows and run start_all.bat again. |
| Lock / Unlock buttons do nothing | Check that the Data Manager window is open and connected. |
| No Connected / test_connection.py fails | Check the internet connection. Some networks block port 1883; try a home network or a phone hotspot. |
| No module named 'pyqtgraph' (or PyQt5, paho) | Run pip install -r requirements.txt in the project folder. |

## Screenshots

Main GUI - shelters table, event log and control buttons:

![Main GUI](screenshots/main_gui.png)

DB history window - the last 20 events read from the database:

![DB history](screenshots/db_history.png)
