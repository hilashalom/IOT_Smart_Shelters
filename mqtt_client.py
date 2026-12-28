# mqtt_client.py
# Shared MQTT client used by all the emulators, the Data Manager and the GUI.
# Based on the Mqtt_client class from the course files (BUTTON.py, DHT.py, RELAY.py).
# Changes from the course version:
#   1. One shared file instead of a copy inside every emulator (like agent.py in SmartHome).
#   2. Subscriptions are made inside on_connect, so they are renewed automatically
#      after the client reconnects to the broker.
#   3. publish_json() sends a Python dict as a JSON text.
#   4. The setters / getters that the project does not use were removed.
#   5. Messages that are not a JSON object are ignored.
#   6. The owner is told when the connection is lost, and a program that starts
#      without a connection keeps trying instead of stopping with an error.

import json
import random
import paho.mqtt.client as mqtt
from mqtt_init import broker_host, broker_port, username, password

# In seconds. The defaults of paho (60 and 120) are too slow for an emergency system.
keepalive = 15              # a dead connection is noticed after 15-30 seconds
max_reconnect_delay = 5     # the longest wait between two attempts to connect


class Mqtt_client():

    def __init__(self, name):
        # Client ID must be unique on the broker, so we add a random number
        self.clientname = name + "-" + str(random.randrange(1, 10000000))
        self.connected = False
        self.topics_to_subscribe = []
        # Functions that the owner of this object can set:
        self.on_connected_to_form = None   # called after a successful connection
        self.on_disconnected_to_form = None  # called when the connection is lost
        self.on_message_to_form = None     # called with (topic, data) for every message
        # Init paho mqtt client class (paho-mqtt 2.x, callback API version 1 as in the course)
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
            client_id=self.clientname,
            clean_session=True
            )
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_connect_fail = self.on_connect_fail
        self.client.on_message = self.on_message
        self.client.reconnect_delay_set(max_delay=max_reconnect_delay)
        if username != "":
            self.client.username_pw_set(username, password)

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(self.clientname, "connected OK")
            self.connected = True
            # (Re)subscribe every time we connect - this also covers reconnection
            for topic in self.topics_to_subscribe:
                self.client.subscribe(topic, qos=1)
            if self.on_connected_to_form:
                self.on_connected_to_form()
        else:
            print(self.clientname, "bad connection, returned code =", rc)

    def on_disconnect(self, client, userdata, rc=0):
        self.connected = False
        print(self.clientname, "disconnected, result code", rc)
        if self.on_disconnected_to_form:
            self.on_disconnected_to_form()

    def on_connect_fail(self, client, userdata):
        print(self.clientname, "can't reach the broker, trying again")

    def on_message(self, client, userdata, msg):
        text = msg.payload.decode("utf-8", "ignore")
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            data = None
        # Anyone can publish to the public broker. An error in this callback stops
        # the MQTT thread, and the program receives no more messages.
        if not isinstance(data, dict):
            print("Ignored a message that is not a JSON object:", msg.topic, text[:100])
            return
        print("message from:", msg.topic, data)
        if self.on_message_to_form:
            self.on_message_to_form(msg.topic, data)

    def connect_to(self):
        print("Connecting to broker", broker_host)
        # connect_async() only saves the address, so it does not fail without internet
        self.client.connect_async(broker_host, broker_port, keepalive)
        # loop_start() runs the network loop in a background thread. It connects,
        # and tries again if there is no connection or if the connection is lost.
        self.client.loop_start()

    def disconnect_from(self):
        self.client.loop_stop()
        self.client.disconnect()

    def subscribe_to(self, topic):
        # Remember the topic; the actual subscribe happens in on_connect
        self.topics_to_subscribe.append(topic)
        if self.connected:
            self.client.subscribe(topic, qos=1)

    def publish_json(self, topic, data, qos=1):
        # Commands are never sent as retained messages (retain=False)
        # because the broker would send an old LOCK again to a RELAY that reconnects.
        if self.connected:
            self.client.publish(topic, json.dumps(data), qos=qos, retain=False)
        else:
            print("Can't publish. Connection should be established first")
