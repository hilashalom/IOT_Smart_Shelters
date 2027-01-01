# main_gui.py
# Main GUI: the city operator's control window.
# Based on Monitor_GUI.py (Assignment A3): PyQt5 window + pyqtSignal, so that
# messages from the MQTT background thread update the window safely.
#
# What it shows:
#   - Connection and system status (NORMAL / EMERGENCY)
#   - Table of the shelters: lock status (from the RELAY report only),
#     battery voltage and battery level
#   - Event log with INFO / WARNING / ALARM from the Data Manager (colored)
# What it does:
#   - Lock / Unlock buttons send a REQUEST to the Data Manager
#     (control/request). The GUI never sends commands to the locks directly.
#   - "Show DB history" reads the last events from the database (read only,
#     like the "Show" buttons in the lecturer's SmartHome gui.py).
#   - "Show battery history" opens a chart of the battery voltages (battery_chart.py).
#
# Run: python main_gui.py

import sys
import sqlite3
import database
from datetime import datetime
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import QColor
from mqtt_init import (emergency_topic, control_topic, events_topic, shelters,
                       lock_sts_topic, battery_sts_topic, parse_voltage)
from mqtt_client import Mqtt_client
from data_manager import battery_level, emergency_in_database
from battery_chart import BatteryChart

# Colors used in the window
level_colors = {"INFO": "black", "WARNING": "darkorange", "ALARM": "red"}
lock_colors = {"LOCKED": "red", "UNLOCKED": "green", "Unknown": "gray"}
battery_colors = {"NORMAL": "green", "LOW": "darkorange", "CRITICAL": "red"}

# Table columns
COL_SHELTER, COL_LOCK, COL_VOLTAGE, COL_BATTERY, COL_LOCK_BTN, COL_UNLOCK_BTN = range(6)


class MainWindow(QMainWindow):
    """Main window of the city control center: system status, shelters table and event log."""
    # Signals used to update the window safely from the MQTT thread
    connected_signal = pyqtSignal()
    disconnected_signal = pyqtSignal()
    message_signal = pyqtSignal(str, dict)

    def __init__(self, parent=None):
        """Build the window and connect to the broker."""
        QMainWindow.__init__(self, parent)
        self.setWindowTitle("Smart Shelters - City Control")
        self.setGeometry(900, 100, 700, 600)
        self.mc = Mqtt_client("MainGUI")

        # ---- status line ----
        self.eConnection = QLabel("Connecting...")
        self.eSystemStatus = QLabel()
        self.load_system_status()

        # ---- shelters table ----
        self.table = QTableWidget(len(shelters), 6)
        self.table.setHorizontalHeaderLabels(
            ["Shelter", "Lock", "Voltage (V)", "Battery", "", ""])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for row, shelter_id in enumerate(shelters):
            self.set_cell(row, COL_SHELTER, shelter_id)
            self.set_cell(row, COL_LOCK, "Unknown", lock_colors["Unknown"])
            self.set_cell(row, COL_VOLTAGE, "-")
            self.set_cell(row, COL_BATTERY, "-")
            # s=shelter_id keeps the shelter of this row. Without it, all the
            # buttons would send the last shelter in the list.
            lock_btn = QPushButton("Lock")
            lock_btn.clicked.connect(lambda checked, s=shelter_id: self.send_request("LOCK", s))
            unlock_btn = QPushButton("Unlock")
            unlock_btn.clicked.connect(lambda checked, s=shelter_id: self.send_request("UNLOCK", s))
            self.table.setCellWidget(row, COL_LOCK_BTN, lock_btn)
            self.table.setCellWidget(row, COL_UNLOCK_BTN, unlock_btn)
        # All columns share the width; the table is only as high as its rows
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setFixedHeight(30 + 32 * len(shelters))

        # ---- Lock All / Unlock All ----
        lock_all_btn = QPushButton("Lock All")
        lock_all_btn.clicked.connect(lambda: self.send_request("LOCK", "ALL"))
        unlock_all_btn = QPushButton("Unlock All")
        unlock_all_btn.clicked.connect(lambda: self.send_request("UNLOCK", "ALL"))
        all_buttons = QHBoxLayout()
        all_buttons.addWidget(lock_all_btn)
        all_buttons.addWidget(unlock_all_btn)
        history_btn = QPushButton("Show DB history")
        history_btn.clicked.connect(self.show_db_history)
        all_buttons.addWidget(history_btn)
        self.battery_chart = BatteryChart(self)
        battery_btn = QPushButton("Show battery history")
        battery_btn.clicked.connect(self.show_battery_history)
        all_buttons.addWidget(battery_btn)

        # ---- event log ----
        self.eLog = QTextEdit()
        self.eLog.setReadOnly(True)

        # ---- layout ----
        status_line = QHBoxLayout()
        status_line.addWidget(QLabel("Connection:"))
        status_line.addWidget(self.eConnection)
        status_line.addStretch()
        status_line.addWidget(QLabel("System:"))
        status_line.addWidget(self.eSystemStatus)

        layout = QVBoxLayout()
        layout.addLayout(status_line)
        layout.addWidget(QLabel("Shelters"))
        layout.addWidget(self.table)
        layout.addLayout(all_buttons)
        layout.addWidget(QLabel("Events (INFO / WARNING / ALARM)"))
        layout.addWidget(self.eLog)
        widget = QWidget()
        widget.setLayout(layout)
        self.setCentralWidget(widget)

        # ---- MQTT ----
        self.connected_signal.connect(self.on_connected)
        self.disconnected_signal.connect(self.on_disconnected)
        self.message_signal.connect(self.on_message)
        self.mc.on_connected_to_form = self.connected_signal.emit
        self.mc.on_disconnected_to_form = self.disconnected_signal.emit
        self.mc.on_message_to_form = self.message_signal.emit
        self.mc.subscribe_to(emergency_topic)
        self.mc.subscribe_to(events_topic)
        for shelter_id in shelters:
            self.mc.subscribe_to(lock_sts_topic(shelter_id))
            self.mc.subscribe_to(battery_sts_topic(shelter_id))
        self.mc.connect_to()

    # ---------- helpers ----------

    def set_cell(self, row, col, text, color=None):
        """Write text into one table cell, with an optional text color."""
        item = QTableWidgetItem(text)
        if color:
            item.setForeground(QColor(color))
        self.table.setItem(row, col, item)

    def load_system_status(self):
        # An emergency may have started or ended while this window was closed or disconnected
        self.show_system_status("EMERGENCY" if emergency_in_database() else "NORMAL")

    def show_system_status(self, status):
        """Show NORMAL (green) or EMERGENCY (red) at the top of the window."""
        self.eSystemStatus.setText(status)
        if status == "EMERGENCY":
            self.eSystemStatus.setStyleSheet("background-color: red; color: white; font-weight: bold; padding: 4px")
        else:
            self.eSystemStatus.setStyleSheet("background-color: green; color: white; font-weight: bold; padding: 4px")

    def add_log(self, level, shelter_id, message):
        """Add one colored line to the event log: INFO black, WARNING orange, ALARM red."""
        time_now = datetime.now().strftime("%H:%M:%S")
        color = level_colors.get(level, "black")
        self.eLog.append('<span style="color:' + color + '">' + time_now + "  " +
                         level + "  " + shelter_id + "  " + message + "</span>")

    def send_request(self, action, shelter_id):
        """Send a LOCK / UNLOCK request to the Data Manager."""
        if not self.mc.connected:
            self.add_log("WARNING", shelter_id, "Not connected - request not sent")
            return
        self.mc.publish_json(control_topic, {"action": action, "shelter_id": shelter_id})

    def show_db_history(self):
        """Open a window with the last 20 events saved in the database."""
        try:
            rows = database.get_last_events(20)
        except sqlite3.Error as e:
            QMessageBox.warning(self, "DB history", "Can't read the database: " + str(e))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("DB history - last 20 events (smart_shelter.db)")
        dialog.resize(760, 450)
        table = QTableWidget(len(rows), 4)
        table.setHorizontalHeaderLabels(["Time", "Shelter", "Level", "Message"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for r, (event_id, time_text, shelter_id, level, message) in enumerate(rows):
            table.setItem(r, 0, QTableWidgetItem(time_text))
            table.setItem(r, 1, QTableWidgetItem(shelter_id))
            level_item = QTableWidgetItem(level)
            level_item.setForeground(QColor(level_colors.get(level, "black")))
            table.setItem(r, 2, level_item)
            table.setItem(r, 3, QTableWidgetItem(message))
        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)
        layout = QVBoxLayout()
        layout.addWidget(table)
        dialog.setLayout(layout)
        dialog.exec_()

    def show_battery_history(self):
        """Open the battery chart, or bring it to the front if it is already open."""
        self.battery_chart.show()
        self.battery_chart.raise_()
        self.battery_chart.activateWindow()

    # ---------- MQTT events (run in the GUI thread thanks to the signals) ----------

    def on_connected(self):
        """Runs in the GUI thread after the MQTT client has connected."""
        self.eConnection.setText("Connected")
        self.eConnection.setStyleSheet("color: green; font-weight: bold")
        # Wait for the subscriptions to start working. An emergency from before that is
        # already saved by then, and a later one arrives as a message.
        QTimer.singleShot(2000, self.load_system_status)

    def on_disconnected(self):
        self.eConnection.setText("Disconnected")
        self.eConnection.setStyleSheet("color: red; font-weight: bold")

    def on_message(self, topic, data):
        """Runs in the GUI thread for every MQTT message and updates the window."""
        if topic == emergency_topic:
            if data.get("event") == "EMERGENCY":
                self.show_system_status("EMERGENCY")
            elif data.get("event") == "CLEAR":
                self.show_system_status("NORMAL")
        elif topic == events_topic:
            self.add_log(str(data.get("level")), str(data.get("shelter_id")), str(data.get("message")))
        else:
            for row, shelter_id in enumerate(shelters):
                if topic == lock_sts_topic(shelter_id):
                    status = data.get("status")
                    if status in ("LOCKED", "UNLOCKED"):
                        self.set_cell(row, COL_LOCK, status, lock_colors[status])
                elif topic == battery_sts_topic(shelter_id):
                    voltage = parse_voltage(data.get("voltage"))
                    if voltage is None:
                        return
                    # The message has only the voltage, so the GUI finds the level
                    # with the same function as the Manager
                    level = battery_level(voltage)
                    self.set_cell(row, COL_VOLTAGE, str(voltage))
                    self.set_cell(row, COL_BATTERY, level, battery_colors[level])


if __name__ == "__main__":
    app = QApplication(sys.argv)
    mainwin = MainWindow()
    mainwin.show()
    app.exec_()
