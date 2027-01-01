# BUTTON.py
# Emulator: city emergency button (war-time siren received by the city).
# Based on the course file BUTTON.py (Hands-On 4a / Assignment A2).
# Changes from the course version:
#   1. Uses the shared Mqtt_client class from mqtt_client.py.
#   2. Connects automatically when the window opens.
#   3. Each press toggles the emergency state and publishes JSON:
#      {"event": "EMERGENCY"}  or  {"event": "CLEAR"}
#   4. EMERGENCY is repeated until the Manager confirms it with an ALARM event.
#      The broker does not keep the message for a Manager that is not connected.
#   5. After connecting, the button reads the saved events (like the Main GUI), so
#      it shows EMERGENCY if the system was closed during an emergency.
#
# Run: python BUTTON.py

import sys
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from mqtt_init import emergency_topic, events_topic
from mqtt_client import Mqtt_client
from data_manager import emergency_in_database

repeat_rate = 5000  # in msec


class ConnectionDock(QDockWidget):

    def __init__(self, mc):
        QDockWidget.__init__(self)
        self.mc = mc
        self.emergency = False     # current state of the button

        self.repeat_timer = QTimer(self)
        self.repeat_timer.timeout.connect(self.send_emergency)

        self.eConnectbtn = QPushButton("Connecting...", self)
        self.eConnectbtn.setStyleSheet("background-color: gray")

        self.ePublisherTopic = QLineEdit()
        self.ePublisherTopic.setText(emergency_topic)
        self.ePublisherTopic.setReadOnly(True)

        self.ePushtbtn = QPushButton("PUSH BUTTON - START EMERGENCY", self)
        self.ePushtbtn.clicked.connect(self.push_button_click)
        self.ePushtbtn.setStyleSheet("background-color: red; color: white; font-weight: bold")

        self.eState = QLabel("NORMAL")

        formLayot = QFormLayout()
        formLayot.addRow("Connection", self.eConnectbtn)
        formLayot.addRow("Pub topic", self.ePublisherTopic)
        formLayot.addRow("Button", self.ePushtbtn)
        formLayot.addRow("State", self.eState)

        widget = QWidget(self)
        widget.setLayout(formLayot)
        self.setTitleBarWidget(widget)
        self.setWidget(widget)

    def on_connected(self):
        self.eConnectbtn.setText("Connected")
        self.eConnectbtn.setStyleSheet("background-color: green")
        # Wait like the Main GUI, so an emergency from before is already saved
        QTimer.singleShot(2000, self.load_state)

    def load_state(self):
        # Without this, the first press after such a restart sends EMERGENCY again,
        # the Manager ignores it, and the button repeats it every 5 seconds
        if emergency_in_database() and not self.emergency:
            self.emergency = True
            self.show_state()

    def show_state(self):
        if self.emergency:
            self.eState.setText("EMERGENCY")
            self.ePushtbtn.setText("PUSH BUTTON - END EMERGENCY")
            self.ePushtbtn.setStyleSheet("background-color: green; color: white; font-weight: bold")
        else:
            self.eState.setText("NORMAL")
            self.ePushtbtn.setText("PUSH BUTTON - START EMERGENCY")
            self.ePushtbtn.setStyleSheet("background-color: red; color: white; font-weight: bold")

    def on_disconnected(self):
        self.eConnectbtn.setText("Disconnected")
        self.eConnectbtn.setStyleSheet("background-color: red; color: white")

    def send_emergency(self):
        self.mc.publish_json(emergency_topic, {"event": "EMERGENCY"})

    def on_event(self, topic, data):
        # Only the start of an emergency is an ALARM for all the shelters
        if data.get("level") == "ALARM" and data.get("shelter_id") == "ALL":
            self.repeat_timer.stop()

    def push_button_click(self):
        if not self.mc.connected:
            print("Not connected yet - message was not sent")
            return
        # Toggle the state: first press = EMERGENCY, second press = CLEAR.
        # This comes after the connection check, so the window does not show
        # an emergency that was never sent.
        self.emergency = not self.emergency
        if self.emergency:
            self.send_emergency()
            self.repeat_timer.start(repeat_rate)
        else:
            self.repeat_timer.stop()
            self.mc.publish_json(emergency_topic, {"event": "CLEAR"})
        self.show_state()


class MainWindow(QMainWindow):
    # Signals used to update the window safely from the MQTT thread
    connected_signal = pyqtSignal()
    disconnected_signal = pyqtSignal()
    message_signal = pyqtSignal(str, dict)

    def __init__(self, parent=None):
        QMainWindow.__init__(self, parent)
        self.mc = Mqtt_client("BUTTON")
        self.setGeometry(30, 100, 420, 150)
        self.setWindowTitle("BUTTON - City Emergency")
        self.connectionDock = ConnectionDock(self.mc)
        self.addDockWidget(Qt.TopDockWidgetArea, self.connectionDock)

        self.connected_signal.connect(self.connectionDock.on_connected)
        self.disconnected_signal.connect(self.connectionDock.on_disconnected)
        self.message_signal.connect(self.connectionDock.on_event)
        self.mc.on_connected_to_form = self.connected_signal.emit
        self.mc.on_disconnected_to_form = self.disconnected_signal.emit
        self.mc.on_message_to_form = self.message_signal.emit
        self.mc.subscribe_to(events_topic)
        self.mc.connect_to()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    mainwin = MainWindow()
    mainwin.show()
    app.exec_()
