@echo off
rem Starts the whole Smart Shelter system (Windows).
rem The Data Manager and the Main GUI start first, so they receive the
rem first lock status that each RELAY reports when it connects.
start "Data Manager" python data_manager.py
start "Main GUI" python main_gui.py
timeout 3
start "BUTTON" python BUTTON.py
timeout 2
start "RELAY shelter_01" python RELAY.py shelter_01
start "RELAY shelter_02" python RELAY.py shelter_02
timeout 2
start "BATTERY shelter_01" python BATTERY.py shelter_01
start "BATTERY shelter_02" python BATTERY.py shelter_02
