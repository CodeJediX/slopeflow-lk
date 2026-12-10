from math import cos, radians, sin
from types import MappingProxyType


def slope_sample(tilt_degrees, moisture):
    roll = radians(tilt_degrees)
    return {"axis_x": round(sin(roll), 4), "axis_y": 0, "axis_z": round(cos(roll), 4),
            "tilt_delta_deg": tilt_degrees, "soil_moisture_pct": moisture}


STATES = MappingProxyType({
    "DRY": ("FLOOD", "DRY", {"water_level_cm": 0, "threshold_pct": 0, "secondary_sensor_triggered": False}),
    "NORMAL": ("FLOOD", "NORMAL", {"water_level_cm": 28, "threshold_pct": 28, "secondary_sensor_triggered": False}),
    "SLIGHTLY_ABOVE_THRESHOLD": (
        "FLOOD", "MODERATE", {"water_level_cm": 53, "threshold_pct": 53, "secondary_sensor_triggered": True},
    ),
    "WAY_ABOVE_THRESHOLD": (
        "FLOOD", "CRITICAL", {"water_level_cm": 95, "threshold_pct": 95, "secondary_sensor_triggered": True},
    ),
    "NO_SLIDE": ("LANDSLIDE", "NORMAL", slope_sample(0.4, 25)),
    "MODERATE_SLIDE": ("LANDSLIDE", "MODERATE", slope_sample(6.7, 63)),
    "MAJOR_LANDSLIDE": ("LANDSLIDE", "CRITICAL", slope_sample(19.6, 92)),
})
