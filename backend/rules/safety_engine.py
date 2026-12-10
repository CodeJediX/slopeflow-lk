from typing import Optional, List, Tuple
from collections import deque
import time
from backend.app.schemas import AlertLevel
from backend.app.config import settings

class SafetyRuleEngine:
    """
    Deterministic safety floor rule engine:
    1. Thresholds: Amber >= 60% of overflow, Red >= 80% of overflow.
    2. Rate of Rise & Time to Overflow:
       - TTO <= 10 min -> RED
       - TTO <= 30 min -> AMBER
    3. Hysteresis: prevents flapping when dropping below thresholds (e.g. 2.0 cm).
    4. Sensor Fault Behavior:
       - Never silently clear existing AMBER or RED on fault.
       - Never raise alarms from unverified ultrasonic fault.
    5. AI Escalation rule: AI can ESCALATE (e.g. GREEN -> AMBER, AMBER -> RED),
       NEVER demote below rule_level.
    """
    def __init__(
        self,
        overflow_height_cm: float = settings.OVERFLOW_HEIGHT_CM,
        amber_ratio: float = settings.AMBER_RATIO,
        red_ratio: float = settings.RED_RATIO,
        hysteresis_cm: float = settings.HYSTERESIS_CM
    ):
        self.overflow_height_cm = overflow_height_cm
        self.amber_ratio = amber_ratio
        self.red_ratio = red_ratio
        self.hysteresis_cm = hysteresis_cm

        self.current_rule_level: AlertLevel = AlertLevel.GREEN
        self.current_effective_level: AlertLevel = AlertLevel.GREEN

        # Keep rolling window of (timestamp, level_cm) for rate of rise (last 10 samples)
        self.history: deque = deque(maxlen=10)

    @property
    def amber_threshold_cm(self) -> float:
        return self.overflow_height_cm * self.amber_ratio

    @property
    def red_threshold_cm(self) -> float:
        return self.overflow_height_cm * self.red_ratio

    def update_config(self, overflow_height_cm: Optional[float] = None, amber_ratio: Optional[float] = None, red_ratio: Optional[float] = None):
        if overflow_height_cm is not None:
            self.overflow_height_cm = overflow_height_cm
        if amber_ratio is not None:
            self.amber_ratio = amber_ratio
        if red_ratio is not None:
            self.red_ratio = red_ratio

    def calculate_rate_and_tto(self, current_time: float, current_level_cm: float) -> Tuple[float, Optional[float]]:
        self.history.append((current_time, current_level_cm))
        if len(self.history) < 2:
            return 0.0, None

        t_first, l_first = self.history[0]
        t_last, l_last = self.history[-1]
        dt_minutes = (t_last - t_first) / 60.0

        if dt_minutes <= 0.05:  # Less than 3 seconds
            return 0.0, None

        rate_cm_per_min = (l_last - l_first) / dt_minutes

        remaining_cm = self.overflow_height_cm - current_level_cm
        if rate_cm_per_min > 0.1 and remaining_cm > 0:
            tto_minutes = remaining_cm / rate_cm_per_min
        else:
            tto_minutes = None

        return rate_cm_per_min, tto_minutes

    def evaluate(
        self,
        water_level_cm: float,
        current_time: Optional[float] = None,
        is_sensor_fault: bool = False,
        ai_suggested_level: Optional[AlertLevel] = None
    ) -> Tuple[AlertLevel, AlertLevel, float, Optional[float]]:
        """
        Returns:
            effective_level: AlertLevel
            rule_level: AlertLevel
            rate_cm_per_min: float
            time_to_overflow_min: Optional[float]
        """
        now = current_time if current_time is not None else time.time()
        rate, tto = self.calculate_rate_and_tto(now, water_level_cm)

        # Fault Rule: Never silently clear existing AMBER/RED if a fault occurs
        if is_sensor_fault:
            # Maintain previous level as safety lock
            rule_level = self.current_rule_level
        else:
            # Determine target raw level based on height thresholds and TTO
            target_level = AlertLevel.GREEN

            # 1. TTO triggers
            if tto is not None:
                if tto <= settings.TIME_TO_OVERFLOW_RED_MIN:
                    target_level = AlertLevel.RED
                elif tto <= settings.TIME_TO_OVERFLOW_AMBER_MIN:
                    target_level = AlertLevel.AMBER

            # 2. Level threshold triggers (overrides/reinforces TTO)
            if water_level_cm >= self.red_threshold_cm:
                target_level = AlertLevel.RED
            elif water_level_cm >= self.amber_threshold_cm:
                if target_level != AlertLevel.RED:
                    target_level = AlertLevel.AMBER

            # 3. Apply Hysteresis for de-escalation
            if self.current_rule_level == AlertLevel.RED:
                if water_level_cm < (self.red_threshold_cm - self.hysteresis_cm):
                    if water_level_cm >= self.amber_threshold_cm:
                        rule_level = AlertLevel.AMBER
                    else:
                        rule_level = AlertLevel.GREEN
                else:
                    rule_level = AlertLevel.RED
            elif self.current_rule_level == AlertLevel.AMBER:
                if target_level == AlertLevel.RED:
                    rule_level = AlertLevel.RED
                elif water_level_cm < (self.amber_threshold_cm - self.hysteresis_cm):
                    rule_level = AlertLevel.GREEN
                else:
                    rule_level = AlertLevel.AMBER
            else:  # Current is GREEN
                rule_level = target_level

            self.current_rule_level = rule_level

        # 4. Enforce AI Safety Floor Rule:
        # AI can ONLY escalate (GREEN -> AMBER/RED, AMBER -> RED)
        # AI CANNOT demote below rule_level
        level_ranks = {AlertLevel.GREEN: 0, AlertLevel.AMBER: 1, AlertLevel.RED: 2}

        effective_level = rule_level
        if ai_suggested_level is not None:
            if level_ranks[ai_suggested_level] > level_ranks[rule_level]:
                effective_level = ai_suggested_level

        self.current_effective_level = effective_level
        return effective_level, rule_level, rate, tto

    def reset(self):
        self.current_rule_level = AlertLevel.GREEN
        self.current_effective_level = AlertLevel.GREEN
        self.history.clear()
