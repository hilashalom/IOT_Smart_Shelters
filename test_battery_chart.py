# test_battery_chart.py
# Checks the battery history window without a broker and without opening it on the screen.
# A separate test database is used.
# Run: python test_battery_chart.py

import os
from datetime import datetime, timedelta
os.environ["QT_QPA_PLATFORM"] = "offscreen"    # must be set before Qt starts

from PyQt5.QtWidgets import QApplication
import database
from battery_chart import BatteryChart

test_db = "test_battery_chart.db"
if os.path.exists(test_db):
    os.remove(test_db)

app = QApplication([])
results = []


def check(name, condition):
    results.append(condition)
    print("PASS" if condition else "FAIL", "-", name)


def voltages(chart, shelter_id):
    """Return the voltages that are drawn now for one shelter."""
    data = chart.lines[shelter_id].getData()[1]
    return [] if data is None else list(data)


# 1. The Main GUI can start before the Data Manager creates the tables
chart = BatteryChart(db_file=test_db)
chart.show()
check("no tables yet -> message, no crash", "Can't read the database" in chart.eLegend.text())

# 2. Empty tables
database.init_db(test_db)
chart.refresh()
check("no readings yet -> empty chart",
      voltages(chart, "shelter_01") == [] and "no readings" in chart.eLegend.text())

# 3. Every shelter gets its own line
for voltage in (12.6, 12.4, 12.1):
    database.add_battery_reading("shelter_01", voltage, test_db)
database.add_battery_reading("shelter_02", 11.2, test_db)
chart.refresh()
check("shelter_01 line has its 3 readings in order", voltages(chart, "shelter_01") == [12.6, 12.4, 12.1])
check("shelter_02 line has its 1 reading", voltages(chart, "shelter_02") == [11.2])
check("legend shows the latest voltages",
      "shelter_01: 12.1 V" in chart.eLegend.text() and "shelter_02: 11.2 V" in chart.eLegend.text())

# 4. A very low voltage must not fall outside the chart
database.add_battery_reading("shelter_02", 3.0, test_db)
chart.refresh()
check("the voltage axis grows for a very low reading", chart.plot.viewRange()[1][0] < 3.0)

# 5. Missing readings are visible in the chart
conn = database.create_connection(test_db)
conn.execute("DELETE FROM battery_readings")
for seconds_ago in (605, 600, 305, 300):
    time_text = (datetime.now() - timedelta(seconds=seconds_ago)).strftime(database.time_format)
    conn.execute("INSERT INTO battery_readings (shelter_id, timestamp, voltage) VALUES (?, ?, ?)",
                 ("shelter_01", time_text, 12.0))
conn.commit()
conn.close()
chart.refresh()
check("the line breaks where readings are missing",
      list(chart.lines["shelter_01"].opts["connect"])[:3] == [True, False, True])
first, last = chart.plot.viewRange()[0]
check("the time axis shows the full period up to now",
      round(last - first) == 30 * 60 and abs(last - datetime.now().timestamp()) < 5)

# 6. The database is read again and again only while the window is open
check("window open -> refresh timer runs", chart.timer.isActive())
chart.close()
check("window closed -> refresh timer stops", not chart.timer.isActive())

os.remove(test_db)
print()
print(results.count(True), "of", len(results), "checks passed")
print("TEST PASSED: battery chart works" if all(results) else "TEST FAILED")
