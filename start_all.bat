@echo off
rem Starts all the emulators of the Smart Shelter system (Windows).
rem The Main GUI will be added in the next stage.
start "Data Manager" python data_manager.py
timeout 2
start "BUTTON" python BUTTON.py
timeout 2
start "RELAY shelter_01" python RELAY.py shelter_01
start "RELAY shelter_02" python RELAY.py shelter_02
timeout 2
start "BATTERY shelter_01" python BATTERY.py shelter_01
start "BATTERY shelter_02" python BATTERY.py shelter_02
