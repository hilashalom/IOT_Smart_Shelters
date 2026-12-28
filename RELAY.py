# RELAY.py
# Emulator: the smart lock of one shelter.
# Based on the course file RELAY.py (Hands-On 4a / Assignment A2).
# Changes from the course version:
#   1. Uses the shared Mqtt_client class from mqtt_client.py.
#   2. The course version toggled ON/OFF on EVERY message. Here the relay
#      executes the explicit command: {"command": "LOCK"} or {"command": "UNLOCK"}.
#      A repeated command (e.g. UNLOCK when already unlocked) changes nothing.
#   3. The relay reports its status {"status": "LOCKED" / "UNLOCKED"}:
#      once when it connects, and then only when the status really changes.
#      (No status message for a repeated command -> no message loops.)
#   4. The window is updated through a Qt signal, because MQTT messages
#      arrive in a background thread.
#
# Run: python RELAY.py shelter_01

import sys
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from mqtt_init import lock_cmd_topic, lock_sts_topic
from mqtt_client import Mqtt_client


class ConnectionDock(QDockWidget):

    def __init__(self, mc, shelter_id):
        QDockWidget.__init__(self)
        self.mc = mc
        self.shelter_id = shelter_id
        self.status = "LOCKED"     # a shelter lock starts locked

        self.eConnectbtn = QPushButton("Connecting...", self)
        self.eConnectbtn.setStyleSheet("background-color: gray")

        self.eSubscribeTopic = QLineEdit()
        self.eSubscribeTopic.setText(lock_cmd_topic(shelter_id))
        self.eSubscribeTopic.setReadOnly(True)

        self.eStatus = QPushButton("", self)
        self.show_status()

        formLayot = QFormLayout()
        formLayot.addRow("Connection", self.eConnectbtn)
        formLayot.addRow("Sub topic", self.eSubscribeTopic)
        formLayot.addRow("Lock status", self.eStatus)

        widget = QWidget(self)
        widget.setLayout(formLayot)
        self.setTitleBarWidget(widget)
        self.setWidget(widget)

    def show_status(self):
        self.eStatus.setText(self.status)
        if self.status == "LOCKED":
            self.eStatus.setStyleSheet("background-color: red; color: white")
        else:
            self.eStatus.setStyleSheet("background-color: green; color: white")

    def publish_status(self):
        self.mc.publish_json(lock_sts_topic(self.shelter_id), {"status": self.status})

    def on_connected(self):
        self.eConnectbtn.setText("Connected")
        self.eConnectbtn.setStyleSheet("background-color: green")
        # Report the current status so the Manager and GUI know it
        self.publish_status()

    def on_disconnected(self):
        self.eConnectbtn.setText("Disconnected")
        self.eConnectbtn.setStyleSheet("background-color: red; color: white")

    def on_command(self, topic, data):
        command = data.get("command")
        if command == "LOCK":
            new_status = "LOCKED"
        elif command == "UNLOCK":
            new_status = "UNLOCKED"
        else:
            print("Unknown command ignored:", data)
            return
        if new_status == self.status:
            print("Already", self.status, "- nothing to do")
            return
        self.status = new_status
        self.show_status()
        self.publish_status()


class MainWindow(QMainWindow):
    # Signals used to update the window safely from the MQTT thread
    connected_signal = pyqtSignal()
    disconnected_signal = pyqtSignal()
    message_signal = pyqtSignal(str, dict)

    def __init__(self, shelter_id, parent=None):
        QMainWindow.__init__(self, parent)
        self.mc = Mqtt_client("RELAY-" + shelter_id)
        x = 30
        if shelter_id == "shelter_02":
            x = 470   # second shelter window to the right
        self.setGeometry(x, 300, 420, 150)
        self.setWindowTitle("RELAY - " + shelter_id + " lock")
        self.connectionDock = ConnectionDock(self.mc, shelter_id)
        self.addDockWidget(Qt.TopDockWidgetArea, self.connectionDock)

        self.connected_signal.connect(self.connectionDock.on_connected)
        self.disconnected_signal.connect(self.connectionDock.on_disconnected)
        self.message_signal.connect(self.connectionDock.on_command)
        self.mc.on_connected_to_form = self.connected_signal.emit
        self.mc.on_disconnected_to_form = self.disconnected_signal.emit
        self.mc.on_message_to_form = self.message_signal.emit
        self.mc.subscribe_to(lock_cmd_topic(shelter_id))
        self.mc.connect_to()


if __name__ == "__main__":
    shelter_id = "shelter_01"
    if len(sys.argv) > 1:
        shelter_id = sys.argv[1]
    app = QApplication(sys.argv)
    mainwin = MainWindow(shelter_id)
    mainwin.show()
    app.exec_()
