# database.py
# SQLite helper functions for the Smart Shelter system.
# Based on the idea of data_acq.py in the lecturer's SmartHome project
# (create_connection, create tables, add data), simplified:
# Python's built-in sqlite3 only, no pandas / matplotlib.
#
# Only the Data Manager writes to the database.
# Every function opens its own connection and closes it at the end.
# This is simple and safe, because the Data Manager receives MQTT
# messages in a background thread, and an sqlite3 connection should
# not be shared between threads.

import sqlite3
from datetime import datetime
from mqtt_init import db_name

create_tables_sql = [
    """CREATE TABLE IF NOT EXISTS battery_readings (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        shelter_id  TEXT NOT NULL,
        timestamp   TEXT NOT NULL,
        voltage     REAL NOT NULL
    );""",
    """CREATE TABLE IF NOT EXISTS events (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp   TEXT NOT NULL,
        shelter_id  TEXT,
        level       TEXT NOT NULL,
        message     TEXT NOT NULL
    );"""
]


def timestamp():
    """Current time as text, e.g. 2027-01-10 14:03:22"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def create_connection(db_file=db_name):
    return sqlite3.connect(db_file)


def init_db(db_file=db_name):
    """Create the tables if they do not exist yet."""
    conn = create_connection(db_file)
    for sql in create_tables_sql:
        conn.execute(sql)
    conn.commit()
    conn.close()


def add_battery_reading(shelter_id, voltage, db_file=db_name):
    conn = create_connection(db_file)
    # The ? placeholders let sqlite3 insert the values safely
    conn.execute("INSERT INTO battery_readings (shelter_id, timestamp, voltage) VALUES (?, ?, ?)",
                 (shelter_id, timestamp(), voltage))
    conn.commit()
    conn.close()


def add_event(level, shelter_id, message, db_file=db_name):
    """level is INFO, WARNING or ALARM. shelter_id may be '' for system-wide events."""
    conn = create_connection(db_file)
    conn.execute("INSERT INTO events (timestamp, shelter_id, level, message) VALUES (?, ?, ?, ?)",
                 (timestamp(), shelter_id, level, message))
    conn.commit()
    conn.close()


def get_last_battery_readings(count=10, db_file=db_name):
    """Return the newest readings as a list of rows (id, shelter_id, timestamp, voltage)."""
    conn = create_connection(db_file)
    rows = conn.execute("SELECT * FROM battery_readings ORDER BY id DESC LIMIT ?", (count,)).fetchall()
    conn.close()
    return rows


def get_last_events(count=10, db_file=db_name):
    """Return the newest events as a list of rows (id, timestamp, shelter_id, level, message)."""
    conn = create_connection(db_file)
    rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (count,)).fetchall()
    conn.close()
    return rows
