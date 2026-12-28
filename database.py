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
from contextlib import closing
from datetime import datetime, timedelta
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
    );""",
    # Keeps the battery history query fast when the table has many readings
    """CREATE INDEX IF NOT EXISTS battery_readings_by_time
        ON battery_readings (shelter_id, timestamp);"""
]


time_format = "%Y-%m-%d %H:%M:%S"


def timestamp():
    """Current time as text, e.g. 2027-01-10 14:03:22"""
    return datetime.now().strftime(time_format)


def create_connection(db_file=db_name):
    # Wait only 1 second for a locked database (the default is 5). The Manager
    # handles one message at a time, so a long wait would also delay an emergency.
    return sqlite3.connect(db_file, timeout=1)


def init_db(db_file=db_name):
    """Create the tables if they do not exist yet."""
    with closing(create_connection(db_file)) as conn:
        for sql in create_tables_sql:
            conn.execute(sql)
        conn.commit()


def add_battery_reading(shelter_id, voltage, db_file=db_name):
    # closing() closes the connection even after an error. Otherwise the
    # unfinished write could keep the database locked.
    with closing(create_connection(db_file)) as conn:
        # The ? placeholders let sqlite3 insert the values safely
        conn.execute("INSERT INTO battery_readings (shelter_id, timestamp, voltage) VALUES (?, ?, ?)",
                     (shelter_id, timestamp(), voltage))
        conn.commit()


def add_event(level, shelter_id, message, db_file=db_name):
    """level is INFO, WARNING or ALARM. shelter_id is "ALL" for system-wide events."""
    with closing(create_connection(db_file)) as conn:
        conn.execute("INSERT INTO events (timestamp, shelter_id, level, message) VALUES (?, ?, ?, ?)",
                     (timestamp(), shelter_id, level, message))
        conn.commit()


def get_last_battery_readings(count=10, db_file=db_name):
    """Return the newest readings as a list of rows (id, shelter_id, timestamp, voltage)."""
    conn = create_connection(db_file)
    rows = conn.execute("SELECT * FROM battery_readings ORDER BY id DESC LIMIT ?", (count,)).fetchall()
    conn.close()
    return rows


def get_battery_history(shelter_id, minutes=30, db_file=db_name):
    """Return the recent readings of one shelter as (timestamp, voltage) rows, oldest first."""
    start = (datetime.now() - timedelta(minutes=minutes)).strftime(time_format)
    with closing(create_connection(db_file)) as conn:
        # The date is saved year first, so comparing the text also compares the time
        return conn.execute("SELECT timestamp, voltage FROM battery_readings "
                            "WHERE shelter_id = ? AND timestamp >= ? ORDER BY id",
                            (shelter_id, start)).fetchall()


def get_last_message(messages, db_file=db_name):
    """Return whichever of the given messages was saved last, or None."""
    marks = ", ".join("?" * len(messages))
    with closing(create_connection(db_file)) as conn:
        row = conn.execute("SELECT message FROM events WHERE message IN (" + marks + ") "
                           "ORDER BY id DESC LIMIT 1", messages).fetchone()
    return row[0] if row else None


def get_last_events(count=10, db_file=db_name):
    """Return the newest events as a list of rows (id, timestamp, shelter_id, level, message)."""
    conn = create_connection(db_file)
    rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (count,)).fetchall()
    conn.close()
    return rows
