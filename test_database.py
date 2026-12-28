# test_database.py
# Stage 3 test: create a separate test database, insert rows, read them back.
# The real database (smart_shelter.db) is not touched.
# Run: python test_database.py

import os
import sqlite3
from datetime import datetime, timedelta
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

# Battery history: one shelter only, oldest first, without readings from before the time limit
old_time = (datetime.now() - timedelta(minutes=45)).strftime(database.time_format)
conn = database.create_connection(test_db)
conn.execute("INSERT INTO battery_readings (shelter_id, timestamp, voltage) VALUES (?, ?, ?)",
             ("shelter_01", old_time, 12.6))
conn.commit()
conn.close()
database.add_battery_reading("shelter_01", 12.5, test_db)

last_30_minutes = [voltage for time_text, voltage in database.get_battery_history("shelter_01", 30, test_db)]
last_hour = [voltage for time_text, voltage in database.get_battery_history("shelter_01", 60, test_db)]
print("Battery history of shelter_01, last 30 minutes:", last_30_minutes)
ok = ok and last_30_minutes == [12.55, 12.5] and len(last_hour) == 3

# A failed write must not lock the database for the next one
try:
    database.add_battery_reading("shelter_01", None, test_db)
    ok = False                      # the table does not accept an empty voltage
except sqlite3.IntegrityError:
    database.add_battery_reading("shelter_01", 12.4, test_db)
ok = ok and database.get_last_battery_readings(1, test_db)[0][3] == 12.4

os.remove(test_db)
print("TEST PASSED: database works" if ok else "TEST FAILED")
