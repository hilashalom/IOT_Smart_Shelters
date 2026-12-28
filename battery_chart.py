# battery_chart.py
# Battery history window: the voltage of every shelter battery in the last 30 minutes.
# Opened with the "Show battery history" button of the Main GUI.
# The chart uses pyqtgraph, like the graphs in the lecturer's SmartHome gui.py.
#
# The window only reads from the database. It is not modal, so the operator
# can keep it open and still lock and unlock shelters in the Main GUI.

import sqlite3
from datetime import datetime
import numpy as np
import pyqtgraph as pg
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import QColor
import database
from mqtt_init import (shelters, battery_full_voltage, battery_low_voltage,
                       battery_critical_voltage, db_name)

history_minutes = 30
refresh_rate = 5000     # in msec, same as the BATTERY emulator
max_gap = 15            # in sec, a longer pause means that readings are missing

# Line colors. Orange and red are left out because they mark the warning levels.
shelter_colors = ["#257de0", "#00b894", "#6a4ce2", "#ee7fac"]


class BatteryChart(QDialog):

    def __init__(self, parent=None, db_file=db_name):
        QDialog.__init__(self, parent)
        self.db_file = db_file
        self.setWindowTitle("Battery history - last " + str(history_minutes) + " minutes")
        self.resize(800, 450)

        # Legend with the latest voltage of each shelter
        self.eLegend = QLabel()

        self.plot = pg.PlotWidget(background="w", axisItems={"bottom": pg.DateAxisItem()})
        self.plot.setLabel("left", "Voltage (V)")
        self.plot.showGrid(y=True, alpha=0.2)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        self.add_level_line(battery_low_voltage, "Low", "darkorange")
        self.add_level_line(battery_critical_voltage, "Critical", "red")

        self.colors = {}
        self.lines = {}
        for i, shelter_id in enumerate(shelters):
            self.colors[shelter_id] = shelter_colors[i % len(shelter_colors)]
            pen = pg.mkPen(self.colors[shelter_id], width=2)
            self.lines[shelter_id] = self.plot.plot(pen=pen, antialias=True)

        layout = QVBoxLayout()
        layout.addWidget(self.eLegend)
        layout.addWidget(self.plot)
        self.setLayout(layout)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def add_level_line(self, voltage, name, color):
        """Draw a dashed line at the voltage where a battery level starts."""
        self.plot.addLine(y=voltage, pen=pg.mkPen(QColor(color), width=2, style=Qt.DashLine),
                          label=name + ": below " + str(voltage) + " V",
                          labelOpts={"position": 0.01, "anchors": [(0, 1), (0, 1)], "color": "#666666"})

    # The timer runs only while the window is visible
    def showEvent(self, event):
        self.refresh()
        self.timer.start(refresh_rate)
        QDialog.showEvent(self, event)

    def hideEvent(self, event):
        self.timer.stop()
        QDialog.hideEvent(self, event)

    def refresh(self):
        """Read the last readings from the database and redraw the lines."""
        try:
            history = {s: database.get_battery_history(s, history_minutes, self.db_file)
                       for s in shelters}
        except sqlite3.Error as e:
            # Keep the last chart on screen; the next refresh tries again
            self.eLegend.setText("Can't read the database: " + str(e))
            return

        legend = []
        # Both warning levels stay in view even when the batteries are full
        lowest, highest = battery_critical_voltage - 0.5, battery_full_voltage + 0.4
        for shelter_id, rows in history.items():
            times = [datetime.fromisoformat(time_text).timestamp() for time_text, voltage in rows]
            voltages = [voltage for time_text, voltage in rows]
            # Leave a break in the line where readings are missing
            joined = np.diff(times, append=times[-1:]) <= max_gap
            self.lines[shelter_id].setData(times, voltages, connect=joined)
            latest = "no readings"
            if voltages:
                latest = str(voltages[-1]) + " V"
                lowest = min(lowest, min(voltages) - 0.2)
                highest = max(highest, max(voltages) + 0.2)
            legend.append('<span style="color:' + self.colors[shelter_id] + '">&#9632;</span> ' +
                          shelter_id + ": " + latest)
        self.eLegend.setText("&nbsp;&nbsp;&nbsp;&nbsp;".join(legend))
        self.plot.setYRange(lowest, highest, padding=0)
        # Always show the full period, so a battery that stopped reporting is easy to notice
        now = datetime.now().timestamp()
        self.plot.setXRange(now - history_minutes * 60, now, padding=0)
