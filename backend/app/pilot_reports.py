from collections import Counter
from time import perf_counter, time


def collect(store, scope, days):
    started = perf_counter()
    end = time()
    start = end - days * 86400
    hazard = {"flood": "FLOOD", "landslide": "LANDSLIDE"}.get(scope)
    with store.connect() as db:
        db.execute("BEGIN")
        sensors = db.execute(
            """SELECT n.*, COUNT(t.id) AS samples, MAX(t.recorded_at) AS last_sample,
               MAX(t.water_level_cm) AS peak_water_cm, MAX(t.threshold_pct) AS peak_threshold_pct,
               SUM(CASE WHEN t.secondary_sensor_triggered=1 THEN 1 ELSE 0 END) AS secondary_triggers,
               MAX(t.tilt_delta_deg) AS peak_tilt_deg, MAX(t.soil_moisture_pct) AS peak_moisture_pct,
               SUM(CASE WHEN t.risk_state='MODERATE' THEN 1 ELSE 0 END) AS moderate_samples,
               SUM(CASE WHEN t.risk_state='CRITICAL' THEN 1 ELSE 0 END) AS critical_samples
               FROM sensor_nodes n LEFT JOIN telemetry_logs t ON t.device_id=n.device_id
                 AND t.simulated=n.simulated AND t.recorded_at>=? AND t.recorded_at<=?
               WHERE n.simulated=? AND (? IS NULL OR n.hazard_type=?)
               GROUP BY n.device_id ORDER BY n.hazard_type, n.district, n.town, n.device_id""",
            (start, end, store.demo, hazard, hazard),
        ).fetchall()
        alerts = db.execute(
            """SELECT dispatch_mode, COUNT(*) AS total FROM alerts
               WHERE simulated=? AND created_at>=? AND created_at<=?
                 AND (? IS NULL OR hazard_type=?) GROUP BY dispatch_mode""",
            (store.demo, start, end, hazard, hazard),
        ).fetchall()
        reviews = db.execute(
            """SELECT COUNT(*) FROM warnings JOIN sensor_nodes USING (device_id)
               WHERE warnings.status='ACTIVE' AND simulated=?
                 AND (? IS NULL OR hazard_type=?)""",
            (store.demo, hazard, hazard),
        ).fetchone()[0]
    rows = [{k: v for k, v in store.public_node(row).items() if k in {
        "device_id", "name", "town", "district", "hazard_type", "risk_state", "sim_status", "last_heartbeat",
        "samples", "last_sample", "peak_water_cm", "peak_threshold_pct", "secondary_triggers",
        "peak_tilt_deg", "peak_moisture_pct", "moderate_samples", "critical_samples",
    }} for row in sensors]
    states = Counter(row["risk_state"] for row in rows)
    dispatch = {row["dispatch_mode"]: row["total"] for row in alerts}
    return {
        "scope": scope, "days": days, "start": start, "end": end, "simulated": store.demo,
        "sensors": rows, "states": dict(states), "samples": sum(row["samples"] for row in rows),
        "missing": sum(not row["samples"] for row in rows),
        "offline": sum(row["sim_status"] == "OFFLINE" for row in rows), "reviews": reviews,
        "manual_alerts": dispatch.get("MANUAL_HOST", 0), "automatic_alerts": dispatch.get("AUTO_AGENT", 0),
        "collection_ms": round((perf_counter() - started) * 1000, 1),
    }
