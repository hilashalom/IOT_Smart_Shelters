# BATTERY.py
# Emulator: voltage sensor of the backup battery of one shelter lock.
# Based on the course file DHT.py (Hands-On 4a / Assignment A2), which publishes
# a measurement every 5 seconds. The idea of a value that slowly drops is the
# same as in the lecturer's project example WDet.py (gas cylinder weight).
# Changes from the course version:
#   1. Uses the shared Mqtt_client class from mqtt_client.py.
#   2. Publishes one value, the voltage, as JSON: {"voltage": 12.4}
#   3. The voltage drops slowly by itself (battery discharge).
#   4. "Set voltage" lets us change the value immediately during the demo.
#
# Run: python BATTERY.py shelter_01

import sys
import random
from PyQt5 import QtCore
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from mqtt_init import (battery_sts_topic, battery_full_voltage, battery_max_voltage,
                       parse_voltage)
from mqtt_client import Mqtt_client

update_rate = 5000  # in msec, same as DHT.py


class ConnectionDock(QDockWidget):

    def __init__(self, mc, shelter_id):
        QDockWidget.__init__(self)
        self.mc = mc

        self.eConnectbtn = QPushButton("Connecting...", self)
        self.eConnectbtn.setStyleSheet("background-color: gray")

        self.ePublisherTopic = QLineEdit()
        self.ePublisherTopic.setText(battery_sts_topic(shelter_id))
        self.ePublisherTopic.setReadOnly(True)

        self.Voltage = QLineEdit()
        self.Voltage.setReadOnly(True)

        self.eSetValue = QLineEdit()
        self.eSetValue.setPlaceholderText("e.g. 11.2")
        self.eSetBtn = QPushButton("Set voltage", self)

        formLayot = QFormLayout()
        formLayot.addRow("Connection", self.eConnectbtn)
        formLayot.addRow("Pub topic", self.ePublisherTopic)
        formLayot.addRow("Voltage (V)", self.Voltage)
        formLayot.addRow(self.eSetValue, self.eSetBtn)

        widget = QWidget(self)
        widget.setLayout(formLayot)
        self.setTitleBarWidget(widget)
        self.setWidget(widget)

    def on_connected(self):
        self.eConnectbtn.setText("Connected")
        self.eConnectbtn.setStyleSheet("background-color: green")

    def on_disconnected(self):
        self.eConnectbtn.setText("Disconnected")
        self.eConnectbtn.setStyleSheet("background-color: red; color: white")


class MainWindow(QMainWindow):
    # Signals used to update the window safely from the MQTT thread
    connected_signal = pyqtSignal()
    disconnected_signal = pyqtSignal()

    def __init__(self, shelter_id, parent=None):
        QMainWindow.__init__(self, parent)
        self.shelter_id = shelter_id
        self.voltage = battery_full_voltage
        self.mc = Mqtt_client("BATTERY-" + shelter_id)

        x = 30
        if shelter_id == "shelter_02":
            x = 470   # second shelter window to the right
        self.setGeometry(x, 500, 420, 150)
        self.setWindowTitle("BATTERY - " + shelter_id)
        self.connectionDock = ConnectionDock(self.mc, shelter_id)
        self.addDockWidget(Qt.TopDockWidgetArea, self.connectionDock)
        self.connectionDock.eSetBtn.clicked.connect(self.set_voltage)
        self.connectionDock.Voltage.setText(str(self.voltage))

        self.connected_signal.connect(self.connectionDock.on_connected)
        self.disconnected_signal.connect(self.connectionDock.on_disconnected)
        self.mc.on_connected_to_form = self.connected_signal.emit
        self.mc.on_disconnected_to_form = self.disconnected_signal.emit
        self.mc.connect_to()

        # Timer: publish a new measurement every 5 seconds (as in DHT.py)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.update_data)
        self.timer.start(update_rate)

    def update_data(self):
        # Slow discharge: drop 0.01-0.03 V each time, never below 0
        self.voltage = max(0.0, self.voltage - random.randrange(1, 4) / 100)
        self.publish_voltage()

    def set_voltage(self):
        voltage = parse_voltage(self.connectionDock.eSetValue.text())
        if voltage is None:
            print("Please enter a number from 0 to", battery_max_voltage, "- for example 11.2")
            return
        self.voltage = voltage
        self.publish_voltage()

    def publish_voltage(self):
        self.voltage = round(self.voltage, 2)
        self.connectionDock.Voltage.setText(str(self.voltage))
        # QoS 0 is enough here, because the next reading replaces a lost one
        self.mc.publish_json(battery_sts_topic(self.shelter_id), {"voltage": self.voltage}, qos=0)


if __name__ == "__main__":
    shelter_id = "shelter_01"
    if len(sys.argv) > 1:
        shelter_id = sys.argv[1]
    app = QApplication(sys.argv)
    mainwin = MainWindow(shelter_id)
    mainwin.show()
    app.exec_()
