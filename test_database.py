# test_database.py
# Stage 3 test: create a separate test database, insert rows, read them back.
# The real database (smart_shelter.db) is not touched.
# Run: python test_database.py

import os
import database

test_db = "test_smart_shelter.db"
if os.path.exists(test_db):
    os.remove(test_db)

database.init_db(test_db)
database.init_db(test_db)   # running it twice must not fail (CREATE TABLE IF NOT EXISTS)

database.add_battery_reading("shelter_01", 12.55, test_db)
database.add_battery_reading("shelter_02", 11.3, test_db)
database.add_event("INFO", "shelter_01", "Shelter unlocked", test_db)
database.add_event("ALARM", "", "Emergency - unlocking all shelters", test_db)

readings = database.get_last_battery_readings(10, test_db)
events = database.get_last_events(10, test_db)

print("Battery readings (newest first):")
for row in readings:
    print("  ", row)
print("Events (newest first):")
for row in events:
    print("  ", row)

ok = (len(readings) == 2 and readings[0][1] == "shelter_02" and readings[0][3] == 11.3
      and len(events) == 2 and events[0][3] == "ALARM" and events[1][4] == "Shelter unlocked")
os.remove(test_db)
print("TEST PASSED: database works" if ok else "TEST FAILED")
