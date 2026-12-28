# mqtt_init.py
# System settings: MQTT broker, topics, shelters and battery thresholds.
# Based on the course file mqtt_init.py (Hands-On 4a / Assignment A2).
# Changes: one shared base topic for the project, helper functions that
# build the topic of each shelter, and the battery thresholds.

# ---------------- MQTT broker ----------------
# Public HiveMQ broker, as used in the course hands-on sessions.
# It needs no username or password. Never write real credentials in this file.
broker_host = "broker.hivemq.com"
broker_port = 1883
username = ""
password = ""

# ---------------- Topics ----------------
# All topics start with this prefix (6518 = last 4 digits of the student ID),
# so our messages do not mix with other users of the public broker.
base_topic = "smart_shelter/6518"

emergency_topic = base_topic + "/emergency/event"   # BUTTON  -> Manager
control_topic = base_topic + "/control/request"     # GUI     -> Manager
events_topic = base_topic + "/events"               # Manager -> GUI, BUTTON
all_topics = base_topic + "/#"                      # everything in the project


def lock_cmd_topic(shelter_id):
    """Manager -> RELAY: LOCK / UNLOCK command."""
    return base_topic + "/" + shelter_id + "/lock/cmd"


def lock_sts_topic(shelter_id):
    """RELAY -> Manager, GUI: reported lock status."""
    return base_topic + "/" + shelter_id + "/lock/sts"


def battery_sts_topic(shelter_id):
    """BATTERY -> Manager, GUI: backup battery voltage."""
    return base_topic + "/" + shelter_id + "/battery/sts"


# ---------------- Shelters ----------------
shelters = ["shelter_01", "shelter_02"]

# ---------------- Battery (12V backup battery of the smart lock) ----------------
# These values are our own demo choice, not an official standard.
battery_full_voltage = 12.6     # starting voltage of the emulator
battery_low_voltage = 11.5      # below this -> WARNING
battery_critical_voltage = 10.5 # below this -> ALARM (lock may fail to unlock)
battery_max_voltage = 16.0      # above this -> sensor error, the reading is ignored


def parse_voltage(value):
    """Return the value as a float, or None if it is not a possible battery voltage."""
    try:
        voltage = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    # float() also accepts "nan" and "inf", but they never pass this comparison
    if 0 <= voltage <= battery_max_voltage:
        return voltage
    return None


# ---------------- Database ----------------
db_name = "smart_shelter.db"
