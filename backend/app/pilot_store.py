from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import secrets
import sqlite3
import time

from backend.sim.pilot import STATES


MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "001_dual_hazard.sql"
PILOT_NODES = Path(__file__).with_name("pilot_nodes.json")
HEARTBEAT_TIMEOUT = 90
NODE_FIELDS = ("device_id", "name", "hazard_type", "district", "town", "latitude", "longitude")
SAMPLE_FIELDS = (
    "water_level_cm", "threshold_pct", "secondary_sensor_triggered", "camera_snapshot_url",
    "axis_x", "axis_y", "axis_z", "tilt_delta_deg", "soil_moisture_pct",
)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def template(node, severity):
    flood = node["hazard_type"] == "FLOOD"
    hazard = "Flood" if flood else "Landslide"
    title = f"{hazard} {severity.lower()} warning"
    if node["simulated"]:
        return f"TEST · {title}", (
            f"Simulation for {node['town']}, {node['district']}. No action is required for this drill."
        )
    instructions = (
        "Keep away from floodwater. Follow updates from the authorities."
        if flood else "Keep away from unstable slopes. Follow updates from the authorities."
    )
    return title, f"{node['town']}, {node['district']}. {instructions}"


def broadcast_body(english, translations, demo):
    if demo:
        english = "Drill only. " + english.removeprefix("Drill only. ")
    if not translations:
        return english
    sinhala, tamil = translations["sinhala"], translations["tamil"]
    if demo:
        sinhala = "මෙය අභ්‍යාසයක් පමණි. " + sinhala.removeprefix("මෙය අභ්‍යාසයක් පමණි. ")
        tamil = "இது ஓர் ஒத்திகை மட்டுமே. " + tamil.removeprefix("இது ஓர் ஒத்திகை மட்டுமே. ")
    return f"English\n{english}\n\nසිංහල\n{sinhala}\n\nதமிழ்\n{tamil}"


class PilotStore:
    def __init__(self, filename, demo, provisioned_nodes=(), journal_mode="WAL"):
        self.filename = Path(filename)
        self.demo = demo
        journal_mode = journal_mode.upper()
        if journal_mode not in {"WAL", "DELETE"}:
            raise ValueError("SQLite journal mode must be WAL or DELETE")
        self.filename.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            selected_mode = db.execute(f"PRAGMA journal_mode={journal_mode}").fetchone()[0]
            if selected_mode.upper() != journal_mode:
                raise RuntimeError("The configured SQLite journal mode could not be applied")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(alerts)")}
            if columns and "alert_id" not in columns:
                db.execute("ALTER TABLE alerts RENAME TO legacy_trilingual_alerts")
            db.executescript(MIGRATION.read_text(encoding="utf-8"))
            mode = "demo" if demo else "live"
            db.execute("INSERT OR IGNORE INTO pilot_metadata(key,value) VALUES ('mode',?)", (mode,))
            if db.execute("SELECT value FROM pilot_metadata WHERE key='mode'").fetchone()[0] != mode:
                raise ValueError("Demo and live installations must have different database files")
            nodes = json.loads(PILOT_NODES.read_text(encoding="utf-8")) if demo else provisioned_nodes
            db.executemany(
                """INSERT INTO sensor_nodes (
                    device_id, name, hazard_type, district, town, latitude, longitude, simulated, rules
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(device_id) DO NOTHING""",
                [(*[node[key] for key in NODE_FIELDS], int(demo), json.dumps(node.get("rules", {}))) for node in nodes],
            )
            if demo:
                now = time.time()
                db.execute(
                    """UPDATE sensor_nodes SET sim_status='ONLINE', last_heartbeat=?
                       WHERE simulated=1 AND last_heartbeat IS NULL""", (now,)
                )
                _, risk, baseline = STATES["NO_SLIDE"]
                db.execute(
                    """INSERT INTO telemetry_logs
                       (device_id, event_id, recorded_at, simulated, risk_state,
                        axis_x, axis_y, axis_z, tilt_delta_deg, soil_moisture_pct)
                       SELECT n.device_id, 'pilot-slope-baseline', ?, 1, ?, ?, ?, ?, ?, ?
                       FROM sensor_nodes n WHERE n.simulated=1 AND n.hazard_type='LANDSLIDE'
                       AND NOT EXISTS (SELECT 1 FROM telemetry_logs t WHERE t.device_id=n.device_id)""",
                    (now, risk, baseline["axis_x"], baseline["axis_y"], baseline["axis_z"],
                     baseline["tilt_delta_deg"], baseline["soil_moisture_pct"]),
                )

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.filename, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def public_node(self, row):
        node = {key: value for key, value in dict(row).items() if key != "rules"}
        elapsed = time.time() - (node["last_heartbeat"] or 0)
        if node["sim_status"] == "OFFLINE" or (elapsed > HEARTBEAT_TIMEOUT and not node["simulated"]):
            node["sim_status"] = "OFFLINE"
        return node

    def nodes(self):
        with self.connect() as db:
            return [self.public_node(row) for row in db.execute(
                "SELECT * FROM sensor_nodes WHERE simulated=? ORDER BY district, town, device_id", (self.demo,)
            )]

    def require_node(self, db, device_id):
        row = db.execute("SELECT * FROM sensor_nodes WHERE device_id=? AND simulated=?", (device_id, self.demo)).fetchone()
        if not row:
            raise LookupError("Unknown device")
        return row

    def coverage(self):
        with self.connect() as db:
            rows = db.execute(
                """SELECT DISTINCT district, town FROM sensor_nodes WHERE simulated=?
                   ORDER BY district, town""", (self.demo,)
            )
            districts = {}
            for row in rows:
                districts.setdefault(row["district"], []).append(row["town"])
            return [{"district": district, "towns": towns} for district, towns in districts.items()]

    def heartbeat(self, device_id, online=True):
        with self.connect(write=True) as db:
            self.require_node(db, device_id)
            db.execute(
                """UPDATE sensor_nodes SET sim_status=?, last_heartbeat=
                   CASE WHEN ? THEN ? ELSE last_heartbeat END WHERE device_id=?""",
                ("ONLINE" if online else "OFFLINE", online, time.time(), device_id),
            )
            return self.public_node(self.require_node(db, device_id))

    def telemetry(self, device_id, limit):
        with self.connect() as db:
            node = self.require_node(db, device_id)
            rows = db.execute(
                "SELECT * FROM telemetry_logs WHERE device_id=? ORDER BY id DESC LIMIT ?", (device_id, limit)
            )
            return {"node": self.public_node(node), "telemetry": [dict(row) for row in rows]}

    def record(self, device_id, hazard, event_id, fields, resolve_risk, scenario=None):
        with self.connect(write=True) as db:
            node = self.require_node(db, device_id)
            if node["hazard_type"] != hazard:
                raise ValueError("Telemetry does not match the registered hazard")
            previous = db.execute(
                "SELECT risk_state FROM telemetry_logs WHERE device_id=? AND event_id=?", (device_id, event_id)
            ).fetchone()
            if previous:
                return {"device_id": device_id, "risk_state": previous["risk_state"], "duplicate": True}

            now = time.time()
            history = db.execute(
                """SELECT recorded_at, water_level_cm FROM telemetry_logs WHERE device_id=?
                   AND simulated=0 AND recorded_at>=? ORDER BY id DESC LIMIT 10""",
                (device_id, now - 300),
            ).fetchall()
            risk = resolve_risk(node, fields, history, now)
            values = [fields.get(name) for name in SAMPLE_FIELDS]
            placeholders = ", ".join("?" for _ in range(5 + len(SAMPLE_FIELDS)))
            db.execute(
                f"""INSERT INTO telemetry_logs (device_id, event_id, recorded_at, simulated, risk_state,
                    {', '.join(SAMPLE_FIELDS)}) VALUES ({placeholders})""",
                (device_id, event_id, now, node["simulated"], risk, *values),
            )
            db.execute(
                """UPDATE sensor_nodes SET risk_state=?, scenario=?, last_heartbeat=?, sim_status='ONLINE'
                   WHERE device_id=?""", (risk, scenario, now, device_id)
            )
            alert_id = None
            if risk != node["risk_state"]:
                db.execute("UPDATE warnings SET status='CLOSED' WHERE device_id=? AND status='ACTIVE'", (device_id,))
                if risk == "MODERATE":
                    db.execute(
                        "INSERT INTO warnings(device_id, created_at, status) VALUES (?, ?, 'ACTIVE')", (device_id, now)
                    )
                elif risk == "CRITICAL":
                    title, message = template(node, risk)
                    alert_id, _ = self.queue_alert(db, node, risk, "AUTO_AGENT", title, message)
            return {"device_id": device_id, "risk_state": risk, "alert_id": alert_id, "duplicate": False}

    def warnings(self):
        with self.connect() as db:
            rows = db.execute(
                """SELECT w.*, n.name, n.hazard_type, n.district, n.town, n.simulated
                   FROM warnings w JOIN sensor_nodes n USING(device_id)
                   WHERE w.status='ACTIVE' AND n.simulated=? ORDER BY w.warning_id DESC""", (self.demo,)
            )
            return [dict(row) for row in rows]

    def active_warning(self, db, warning_id):
        warning = db.execute(
            """SELECT w.*, n.hazard_type, n.district, n.town, n.simulated FROM warnings w
               JOIN sensor_nodes n USING(device_id) WHERE warning_id=? AND n.simulated=?""", (warning_id, self.demo)
        ).fetchone()
        if not warning:
            raise LookupError("Unknown warning")
        if warning["status"] != "ACTIVE":
            raise ValueError("This warning is no longer active")
        return warning

    def preview(self, warning_id):
        with self.connect() as db:
            row = self.active_warning(db, warning_id)
            count = db.execute(
                "SELECT COUNT(*) FROM citizens WHERE district=? AND town=?", (row["district"], row["town"])
            ).fetchone()[0]
            title, message = template(row, "MODERATE")
            return {"district": row["district"], "town": row["town"], "recipient_count": count,
                    "title": title, "message": message, "hazard_type": row["hazard_type"],
                    "device_id": row["device_id"], "simulated": bool(row["simulated"])}

    def queue_alert(self, db, node, severity, mode, title, message, warning_id=None):
        alert_id = db.execute(
            """INSERT INTO alerts (device_id, warning_id, hazard_type, severity, dispatch_mode,
               district, town, title, message, created_at, simulated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (node["device_id"], warning_id, node["hazard_type"], severity, mode, node["district"], node["town"],
             title, message, time.time(), node["simulated"]),
        ).lastrowid
        count = db.execute(
            """INSERT INTO alert_recipients(alert_id, user_id, location_revision)
               SELECT ?, user_id, location_revision FROM citizens WHERE district=? AND town=?""",
            (alert_id, node["district"], node["town"]),
        ).rowcount
        return alert_id, count

    def dispatch(self, warning_id, title, message, translations=None):
        with self.connect(write=True) as db:
            existing = db.execute(
                """SELECT a.alert_id, (SELECT COUNT(*) FROM alert_recipients r WHERE r.alert_id=a.alert_id) AS n
                   FROM alerts a WHERE a.warning_id=? AND a.simulated=?""", (warning_id, self.demo)
            ).fetchone()
            if existing:
                return {"alert_id": existing["alert_id"], "recipient_count": existing["n"], "duplicate": True}
            warning = self.active_warning(db, warning_id)
            if self.demo:
                title = "TEST · " + title.removeprefix("TEST · ").removeprefix("TEST - ")
            message = broadcast_body(message, translations, self.demo)
            alert_id, count = self.queue_alert(db, warning, "MODERATE", "MANUAL_HOST", title, message, warning_id)
            db.execute("UPDATE warnings SET status='DISPATCHED' WHERE warning_id=?", (warning_id,))
            return {"alert_id": alert_id, "recipient_count": count, "duplicate": False}

    def manual_alert(self, body):
        evacuation = body.kind == "evacuation"
        with self.connect(write=True) as db:
            existing = db.execute(
                """SELECT a.alert_id, a.device_id, a.simulated, m.kind,
                          (SELECT COUNT(*) FROM alert_recipients r WHERE r.alert_id=a.alert_id) AS n
                   FROM manual_town_alerts m JOIN alerts a USING(alert_id) WHERE m.event_id=?""",
                (body.event_id,),
            ).fetchone()
            if existing:
                if (existing["device_id"], existing["kind"], bool(existing["simulated"])) != (body.device_id, body.kind, self.demo):
                    raise ValueError("This broadcast reference was already used")
                return {"alert_id": existing["alert_id"], "recipient_count": existing["n"], "duplicate": True}
            node = db.execute("SELECT * FROM sensor_nodes WHERE device_id=? AND simulated=?",
                              (body.device_id, self.demo)).fetchone()
            if not node:
                raise LookupError("Unknown sensor or town")
            title = "EVACUATION · " + body.title if evacuation else body.title
            if self.demo:
                title = "TEST · " + title
            message = broadcast_body(body.message, body.translations.model_dump(), self.demo)
            if evacuation and body.authority_reference:
                message += f"\n\nOfficial reference / යොමුව / குறிப்பு: {body.authority_reference}"
            alert_id, count = self.queue_alert(db, node, "CRITICAL" if evacuation else "MODERATE",
                                               "MANUAL_HOST", title, message)
            db.execute("INSERT INTO manual_town_alerts VALUES (?, ?, ?, ?)",
                       (body.event_id, alert_id, body.kind, body.authority_reference))
            return {"alert_id": alert_id, "recipient_count": count, "duplicate": False}

    def register(self, token, profile):
        with self.connect(write=True) as db:
            covered = db.execute(
                "SELECT 1 FROM sensor_nodes WHERE district=? AND town=? AND simulated=? LIMIT 1",
                (profile["district"], profile["town"], self.demo),
            ).fetchone()
            if not covered:
                raise ValueError("Select a covered town in this district")
            digest = token_hash(token)
            previous = db.execute("SELECT * FROM citizens WHERE secret_hash=?", (digest,)).fetchone()
            if previous:
                changed = (previous["district"], previous["town"]) != (profile["district"], profile["town"])
                revision = previous["location_revision"] + int(changed)
                user_id = previous["user_id"]
            else:
                revision, user_id = 1, secrets.token_hex(16)
            push_token = profile.get("push_token")
            if push_token:
                db.execute("UPDATE citizens SET push_token=NULL WHERE push_token=? AND user_id!=?",
                           (push_token, user_id))
            db.execute(
                """INSERT INTO citizens(user_id, secret_hash, name, district, town, push_token, location_revision)
                   VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET
                   name=excluded.name, district=excluded.district, town=excluded.town,
                   push_token=excluded.push_token, location_revision=excluded.location_revision""",
                (user_id, digest, profile["name"], profile["district"], profile["town"], push_token, revision),
            )
            return {key: profile[key] for key in ("name", "district", "town")} | {
                "user_id": user_id, "location_revision": revision,
            }

    def inbox(self, token, after):
        with self.connect() as db:
            user = db.execute("SELECT * FROM citizens WHERE secret_hash=?", (token_hash(token),)).fetchone()
            if not user:
                raise LookupError("Registration not found")
            items = db.execute(
                """SELECT a.* FROM alert_recipients r JOIN alerts a USING(alert_id)
                   WHERE r.user_id=? AND r.location_revision=? AND a.simulated=?
                   AND a.district=? AND a.town=? AND a.alert_id>?
                   ORDER BY a.alert_id LIMIT 100""",
                (user["user_id"], user["location_revision"], self.demo, user["district"], user["town"], after),
            )
            return {"location_revision": user["location_revision"], "alerts": [dict(row) for row in items]}

    def update_push_token(self, token, push_token):
        with self.connect(write=True) as db:
            user = db.execute("SELECT user_id FROM citizens WHERE secret_hash=?", (token_hash(token),)).fetchone()
            if not user:
                raise LookupError("Registration not found")
            db.execute("UPDATE citizens SET push_token=NULL WHERE push_token=? AND user_id!=?",
                       (push_token, user["user_id"]))
            db.execute("UPDATE citizens SET push_token=? WHERE user_id=?", (push_token, user["user_id"]))

    def push_batch(self):
        with self.connect(write=True) as db:
            db.execute(
                """UPDATE alert_recipients AS r SET push_state='CANCELLED'
                   WHERE push_state='PENDING' AND EXISTS(
                       SELECT 1 FROM citizens c WHERE c.user_id=r.user_id AND c.location_revision!=r.location_revision
                   )"""
            )
            rows = db.execute(
                """SELECT a.*, r.user_id, r.location_revision, r.attempts, c.push_token
                   FROM alert_recipients r JOIN alerts a USING(alert_id) JOIN citizens c USING(user_id)
                   WHERE r.push_state='PENDING' AND r.retry_at<=? AND c.push_token IS NOT NULL
                   AND c.location_revision=r.location_revision AND c.district=a.district AND c.town=a.town
                   AND a.simulated=? ORDER BY r.alert_id LIMIT 50""", (time.time(), self.demo)
            ).fetchall()
            return [dict(row) for row in rows]

    def push_result(self, delivery, state):
        attempts = delivery["attempts"] + 1
        if state == "PENDING" and attempts >= 8:
            state = "FAILED"
        with self.connect(write=True) as db:
            db.execute(
                """UPDATE alert_recipients SET push_state=?, attempts=?, retry_at=?
                   WHERE alert_id=? AND user_id=? AND location_revision=?""",
                (state, attempts, time.time() + min(300, 2 ** attempts), delivery["alert_id"],
                 delivery["user_id"], delivery["location_revision"]),
            )
            if state == "INVALID":
                db.execute("UPDATE citizens SET push_token=NULL WHERE user_id=? AND push_token=?",
                           (delivery["user_id"], delivery["push_token"]))
