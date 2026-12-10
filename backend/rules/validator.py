from typing import Optional, Tuple
from backend.app.schemas import AlertLevel, VisionReading
from backend.app.config import settings

class SensorValidator:
    """
    Validates ultrasonic readings, handles vision cross-validation,
    and applies sensor-fault rules.
    Non-negotiable rule:
    Fault condition:
    1. Distance < 2 cm or > 400 cm.
    2. Jump > 15 cm between consecutive samples.
    3. Mismatch > 3 cm with confident vision reading (conf >= 0.70).
    In fault: never raise alarm from ultrasonic alone; use vision if confident;
    never silently clear existing AMBER/RED; flag SENSOR FAULT.
    """
    def __init__(self):
        self.last_valid_distance: Optional[float] = None
        self.last_fused_level: float = 0.0
        self.current_fault: bool = False
        self.fault_reason: Optional[str] = None

    def validate_and_fuse(
        self,
        raw_distance: float,
        vision_reading: Optional[VisionReading] = None,
        sensor_height: float = settings.SENSOR_HEIGHT_CM
    ) -> Tuple[float, bool, Optional[str], str]:
        """
        Returns:
            fused_level_cm: float
            is_fault: bool
            fault_reason: Optional[str]
            source_used: str ("ultrasonic", "vision", "held_last_valid")
        """
        is_fault = False
        reason = None
        ultrasonic_level = sensor_height - raw_distance

        # Rule 1: Range limits (2 cm to 400 cm)
        if raw_distance < settings.FAULT_MIN_DISTANCE_CM or raw_distance > settings.FAULT_MAX_DISTANCE_CM:
            is_fault = True
            reason = f"Distance {raw_distance:.1f}cm outside valid range ({settings.FAULT_MIN_DISTANCE_CM}-{settings.FAULT_MAX_DISTANCE_CM}cm)"

        # Rule 2: Jump > 15 cm between consecutive samples
        elif self.last_valid_distance is not None:
            jump = abs(raw_distance - self.last_valid_distance)
            if jump > settings.FAULT_MAX_JUMP_CM:
                is_fault = True
                reason = f"Sudden distance jump {jump:.1f}cm exceeded threshold {settings.FAULT_MAX_JUMP_CM}cm"

        # Rule 3: Cross-check with Vision if available and confident
        if vision_reading and vision_reading.confidence >= settings.VISION_MIN_CONFIDENCE and vision_reading.gauge_cm is not None:
            vision_level = vision_reading.gauge_cm
            mismatch = abs(ultrasonic_level - vision_level)
            if mismatch > settings.FAULT_FUSION_MISMATCH_MAX_CM:
                is_fault = True
                reason = f"Ultrasonic ({ultrasonic_level:.1f}cm) and Vision ({vision_level:.1f}cm) mismatch by {mismatch:.1f}cm"

        self.current_fault = is_fault
        self.fault_reason = reason

        if is_fault:
            # If vision is confident, use vision level
            if vision_reading and vision_reading.confidence >= settings.VISION_MIN_CONFIDENCE and vision_reading.gauge_cm is not None:
                self.last_fused_level = vision_reading.gauge_cm
                return self.last_fused_level, True, reason, "vision"
            # Otherwise, hold last valid level, do not allow erratic ultrasonic to trigger new alarms
            return self.last_fused_level, True, reason, "held_last_valid"

        # Valid reading
        self.last_valid_distance = raw_distance
        self.last_fused_level = max(0.0, ultrasonic_level)
        return self.last_fused_level, False, None, "ultrasonic"

    def reset(self):
        self.last_valid_distance = None
        self.last_fused_level = 0.0
        self.current_fault = False
        self.fault_reason = None
