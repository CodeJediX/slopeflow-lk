import json


def classify(node, sample, history, now):
    rules = json.loads(node["rules"])
    previous = node["risk_state"]
    if node["hazard_type"] == "LANDSLIDE":
        tilt = sample["tilt_delta_deg"]
        moisture = sample["soil_moisture_pct"]
        if tilt >= rules["critical_tilt_deg"] and moisture >= rules["critical_moisture_pct"]:
            return "CRITICAL"
        if tilt >= rules["moderate_tilt_deg"] or moisture >= rules["moderate_moisture_pct"]:
            return "MODERATE"
        return "NORMAL"

    level = sample["water_level_cm"]
    percent = 100 * level / rules["overflow_cm"]
    if abs(percent - sample["threshold_pct"]) > rules["reported_ratio_tolerance_pct"]:
        raise ValueError("Water level and threshold percentage disagree with device calibration")
    oldest = history[-1] if history else None
    overflow_minutes = None
    if oldest and level < rules["overflow_cm"]:
        duration = (now - oldest["recorded_at"]) / 60
        if duration >= 0.05:
            rate = (level - oldest["water_level_cm"]) / duration
            if rate > 0.1:
                overflow_minutes = (rules["overflow_cm"] - level) / rate
    hysteresis = rules["hysteresis_pct"]
    critical = rules["critical_pct"] - (hysteresis if previous == "CRITICAL" else 0)
    moderate = rules["moderate_pct"] - (hysteresis if previous in ("CRITICAL", "MODERATE") else 0)
    if percent >= critical or (overflow_minutes is not None and overflow_minutes <= rules["critical_tto_min"]):
        return "CRITICAL"
    if percent >= moderate or (overflow_minutes is not None and overflow_minutes <= rules["moderate_tto_min"]):
        return "MODERATE"
    return "DRY" if level == 0 else "NORMAL"


def validate_provisioned_rules(node):
    rules = node["rules"]
    if node["hazard_type"] == "LANDSLIDE":
        pairs = (("moderate_tilt_deg", "critical_tilt_deg", 180),
                 ("moderate_moisture_pct", "critical_moisture_pct", 100))
        if all(0 < float(rules[a]) < float(rules[b]) <= maximum for a, b, maximum in pairs):
            return
    elif node["hazard_type"] == "FLOOD":
        if (0 < rules["overflow_cm"] <= 3000
                and 0 <= rules["hysteresis_pct"] < rules["moderate_pct"] < rules["critical_pct"] <= 500
                and 0 < rules["critical_tto_min"] < rules["moderate_tto_min"]
                and 0 < rules["reported_ratio_tolerance_pct"] <= 20):
            return
    raise ValueError(f"Invalid calibrated thresholds for {node['device_id']}")
