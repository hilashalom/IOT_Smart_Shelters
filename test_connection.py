# test_connection.py
# Stage 1 test: connect to the broker, subscribe, publish one JSON message
# and check that the same message comes back.
# Run: python test_connection.py

import time
from mqtt_client import Mqtt_client
from mqtt_init import base_topic

test_topic = base_topic + "/test"
received = []


def on_message(topic, data):
    """Save every message that comes back from the broker."""
    received.append(data)


mc = Mqtt_client("Test")
mc.on_message_to_form = on_message
mc.subscribe_to(test_topic)
mc.connect_to()

# wait up to 5 seconds for the connection
for i in range(50):
    if mc.connected:
        break
    time.sleep(0.1)

if not mc.connected:
    print("TEST FAILED: could not connect to the broker")
else:
    time.sleep(1)  # give the subscription time to be registered
    mc.publish_json(test_topic, {"test": "hello", "number": 1})
    for i in range(50):
        if received:
            break
        time.sleep(0.1)
    if received == [{"test": "hello", "number": 1}]:
        print("TEST PASSED: message sent and received through the broker")
    else:
        print("TEST FAILED: received", received)

mc.disconnect_from()
