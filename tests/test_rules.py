import unittest
import time
from backend.rules.safety_engine import SafetyRuleEngine
from backend.rules.validator import SensorValidator
from backend.app.schemas import AlertLevel, VisionReading

class TestFloodSentinelRules(unittest.TestCase):
    def setUp(self):
        # 100 cm overflow, 60% amber (60cm), 80% red (80cm), 2cm hysteresis
        self.engine = SafetyRuleEngine(
            overflow_height_cm=100.0,
            amber_ratio=0.60,
            red_ratio=0.80,
            hysteresis_cm=2.0
        )
        self.validator = SensorValidator()

    def test_default_thresholds_green(self):
        eff, rule, rate, tto = self.engine.evaluate(water_level_cm=20.0, current_time=1000.0)
        self.assertEqual(eff, AlertLevel.GREEN)
        self.assertEqual(rule, AlertLevel.GREEN)

    def test_amber_threshold_escalation(self):
        eff, rule, rate, tto = self.engine.evaluate(water_level_cm=61.0, current_time=1000.0)
        self.assertEqual(eff, AlertLevel.AMBER)
        self.assertEqual(rule, AlertLevel.AMBER)

    def test_red_threshold_escalation(self):
        eff, rule, rate, tto = self.engine.evaluate(water_level_cm=81.0, current_time=1000.0)
        self.assertEqual(eff, AlertLevel.RED)
        self.assertEqual(rule, AlertLevel.RED)

    def test_time_to_overflow_escalation(self):
        # Push 2 samples showing rapid rise: 30cm to 50cm in 1 minute -> rate = 20 cm/min
        # Remaining height to 100cm is 50cm -> TTO = 50 / 20 = 2.5 min (<= 10 min -> RED)
        self.engine.evaluate(water_level_cm=30.0, current_time=1000.0)
        eff, rule, rate, tto = self.engine.evaluate(water_level_cm=50.0, current_time=1060.0)
        self.assertIsNotNone(tto)
        self.assertLessEqual(tto, 10.0)
        self.assertEqual(eff, AlertLevel.RED)

    def test_hysteresis_prevents_flapping(self):
        # Escalate to RED at 82 cm
        self.engine.evaluate(water_level_cm=82.0, current_time=1000.0)
        self.assertEqual(self.engine.current_rule_level, AlertLevel.RED)

        # Drop to 79 cm (below 80cm red threshold, but within 2cm hysteresis: 80 - 2 = 78cm)
        eff, rule, _, _ = self.engine.evaluate(water_level_cm=79.0, current_time=1010.0)
        self.assertEqual(rule, AlertLevel.RED, "Should stay RED due to hysteresis until < 78cm")

        # Drop to 77 cm (below 78cm, still above 60cm amber)
        eff, rule, _, _ = self.engine.evaluate(water_level_cm=77.0, current_time=1020.0)
        self.assertEqual(rule, AlertLevel.AMBER, "Should transition to AMBER once below hysteresis threshold")

    def test_ai_safety_floor_escalates_only(self):
        # Water is 20cm (Rule is GREEN)
        eff, rule, _, _ = self.engine.evaluate(water_level_cm=20.0, ai_suggested_level=AlertLevel.RED)
        self.assertEqual(rule, AlertLevel.GREEN)
        self.assertEqual(eff, AlertLevel.RED, "AI can escalate GREEN -> RED based on verified forecast")

        # Water is 85cm (Rule is RED). AI tries to demote to GREEN (e.g. hallucination or error)
        eff, rule, _, _ = self.engine.evaluate(water_level_cm=85.0, ai_suggested_level=AlertLevel.GREEN)
        self.assertEqual(rule, AlertLevel.RED)
        self.assertEqual(eff, AlertLevel.RED, "AI CANNOT demote RED down to GREEN; safety floor holds")

    def test_sensor_fault_rejection_and_retention(self):
        # 1. Normal reading
        fused, fault, reason, src = self.validator.validate_and_fuse(raw_distance=70.0, sensor_height=100.0)
        self.assertFalse(fault)
        self.assertEqual(fused, 30.0)

        # 2. Out of range (> 400 cm)
        fused, fault, reason, src = self.validator.validate_and_fuse(raw_distance=450.0, sensor_height=100.0)
        self.assertTrue(fault)
        self.assertEqual(src, "held_last_valid")

        # 3. Sudden jump > 15 cm
        fused, fault, reason, src = self.validator.validate_and_fuse(raw_distance=50.0, sensor_height=100.0)
        self.assertTrue(fault, "Jump from 70cm to 50cm is 20cm (>15cm)")

        # 4. Never silently clear existing RED on sensor fault
        self.engine.evaluate(water_level_cm=85.0, current_time=1000.0)
        self.assertEqual(self.engine.current_rule_level, AlertLevel.RED)

        eff, rule, _, _ = self.engine.evaluate(water_level_cm=10.0, current_time=1010.0, is_sensor_fault=True)
        self.assertEqual(eff, AlertLevel.RED, "Fault must freeze previous alert, never silently clear")

    def test_vision_cross_validation_fusion(self):
        # Baseline distance = 70cm (level = 30cm)
        self.validator.validate_and_fuse(raw_distance=70.0, sensor_height=100.0)

        # Ultrasonic reading suddenly 65cm (level 35cm), but vision says 29cm (mismatch = 6cm > 3cm)
        vision = VisionReading(gauge_cm=29.0, confidence=0.85, debris_present=False)
        fused, fault, reason, src = self.validator.validate_and_fuse(raw_distance=65.0, vision_reading=vision, sensor_height=100.0)
        self.assertTrue(fault)
        self.assertEqual(src, "vision", "When confident vision is available during mismatch, use vision")
        self.assertEqual(fused, 29.0)

if __name__ == "__main__":
    unittest.main()
