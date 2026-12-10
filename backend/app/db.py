import sqlite3
import os
import json
import time
from typing import Optional, List, Dict, Any
from backend.app.schemas import FusedState, AlertLevel, UltrasonicReading, VisionReading

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "floodsentinel.db")

class Database:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Readings table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS ultrasonic_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id TEXT NOT NULL,
                distance_cm REAL NOT NULL,
                is_simulated INTEGER NOT NULL,
                timestamp REAL NOT NULL
            )
            """)
            # Vision logs table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS vision_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gauge_cm REAL,
                confidence REAL NOT NULL,
                debris_present INTEGER NOT NULL,
                person_present INTEGER NOT NULL,
                notes TEXT,
                timestamp REAL NOT NULL
            )
            """)
            # Fused states table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS fused_states (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                water_level_cm REAL NOT NULL,
                rate_of_rise_cm_per_min REAL NOT NULL,
                time_to_overflow_min REAL,
                alert_level TEXT NOT NULL,
                rule_level TEXT NOT NULL,
                ai_escalated INTEGER NOT NULL,
                sensor_fault INTEGER NOT NULL,
                fault_reason TEXT,
                active_source TEXT NOT NULL,
                raw_ultrasonic_distance_cm REAL,
                raw_vision_gauge_cm REAL,
                beacon_state TEXT NOT NULL,
                buzzer_pattern TEXT NOT NULL,
                is_simulated INTEGER NOT NULL,
                offline_mode INTEGER NOT NULL
            )
            """)
            # Alerts table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_level TEXT NOT NULL,
                english_text TEXT NOT NULL,
                sinhala_text TEXT NOT NULL,
                tamil_text TEXT NOT NULL,
                english_audio_url TEXT,
                sinhala_audio_url TEXT,
                tamil_audio_url TEXT,
                sources_json TEXT,
                generated_at REAL NOT NULL
            )
            """)
            # Node commands cache
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS node_commands (
                node_id TEXT PRIMARY KEY,
                beacon_state TEXT NOT NULL,
                buzzer_pattern TEXT NOT NULL,
                capture_frame INTEGER NOT NULL,
                interval_s INTEGER NOT NULL,
                updated_at REAL NOT NULL
            )
            """)
            conn.commit()

    def record_reading(self, reading: UltrasonicReading):
        ts = reading.timestamp or time.time()
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO ultrasonic_readings (node_id, distance_cm, is_simulated, timestamp) VALUES (?, ?, ?, ?)",
                (reading.node_id, reading.distance_cm, 1 if reading.is_simulated else 0, ts)
            )
            conn.commit()

    def record_fused_state(self, state: FusedState):
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO fused_states (
                    timestamp, water_level_cm, rate_of_rise_cm_per_min, time_to_overflow_min,
                    alert_level, rule_level, ai_escalated, sensor_fault, fault_reason,
                    active_source, raw_ultrasonic_distance_cm, raw_vision_gauge_cm,
                    beacon_state, buzzer_pattern, is_simulated, offline_mode
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    state.timestamp, state.water_level_cm, state.rate_of_rise_cm_per_min, state.time_to_overflow_min,
                    state.alert_level.value, state.rule_level.value, 1 if state.ai_escalated else 0,
                    1 if state.sensor_fault else 0, state.fault_reason, state.active_source,
                    state.raw_ultrasonic_distance_cm, state.raw_vision_gauge_cm,
                    state.beacon_state, state.buzzer_pattern, 1 if state.is_simulated else 0,
                    1 if state.offline_mode else 0
                )
            )
            conn.commit()

    def get_latest_fused_state(self) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM fused_states ORDER BY id DESC LIMIT 1")
            row = cursor.fetchone()
            if row:
                return dict(row)
            return None

    def get_recent_readings(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM fused_states ORDER BY id DESC LIMIT ?", (limit,))
            rows = cursor.fetchall()
            return [dict(r) for r in reversed(rows)]

    def get_last_n_distances(self, n: int = 10) -> List[float]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT distance_cm FROM ultrasonic_readings ORDER BY id DESC LIMIT ?", (n,))
            rows = cursor.fetchall()
            return [r["distance_cm"] for r in rows]

db = Database()
