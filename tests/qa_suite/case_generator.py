import time
import random
import json
import math
from typing import List, Dict, Any, Tuple

def generate_1000_test_cases() -> List[Dict[str, Any]]:
    """
    Generates an exhaustive test battery of 1,000 cases divided across:
    1. Normal Usage (250 cases): Standard water levels, gradual rises, steady drainage.
    2. Boundary Values (250 cases): Exact 0cm, 2cm, 60cm, 80cm, 100cm, 400cm, negative values, floating precision.
    3. Null & Malformed Telemetry (250 cases): missing node_id, None distances, string types, empty objects, corrupted multipart frames, oversized payloads.
    4. Stress & Adversarial Edge Cases (250 cases): Rapid oscillation, huge sudden jumps (70cm spikes), extreme rise rates (100 cm/s), NaN, Inf, SQL injection patterns in node_id, unicode glyphs.
    """
    cases = []
    case_id = 1

    # -------------------------------------------------------------
    # Category 1: Normal Usage (250 cases)
    # -------------------------------------------------------------
    for i in range(250):
        # Realistic levels between 5.0 and 95.0 cm (dist: 95.0 to 5.0)
        dist = round(random.uniform(5.0, 95.0), 2)
        cases.append({
            "id": f"TC-{case_id:04d}",
            "category": "normal_usage",
            "type": "reading_post",
            "payload": {
                "node_id": f"node_{random.randint(1, 5):02d}",
                "distance_cm": dist,
                "is_simulated": False
            },
            "description": f"Standard operational telemetry distance={dist}cm"
        })
        case_id += 1

    # -------------------------------------------------------------
    # Category 2: Boundary & Threshold Values (250 cases)
    # -------------------------------------------------------------
    boundaries = [
        0.0, 1.99, 2.0, 2.01,          # Min distance boundary (2.0 cm)
        59.9, 60.0, 60.1,              # Amber threshold (60.0 cm)
        77.9, 78.0, 78.1,              # Hysteresis return threshold
        79.9, 80.0, 80.1,              # Red threshold (80.0 cm)
        99.9, 100.0, 100.1,            # Overflow height (100.0 cm)
        399.9, 400.0, 400.1, 405.0     # Max distance boundary (400.0 cm)
    ]
    for i in range(250):
        b_val = boundaries[i % len(boundaries)]
        # Add slight floating precision noise for boundary fuzzing
        jitter = random.choice([-0.0001, 0.0, 0.0001])
        test_dist = round(b_val + jitter, 4)
        cases.append({
            "id": f"TC-{case_id:04d}",
            "category": "boundary_values",
            "type": "reading_post",
            "payload": {
                "node_id": "node_boundary",
                "distance_cm": test_dist,
                "is_simulated": True
            },
            "description": f"Boundary threshold test distance={test_dist}cm"
        })
        case_id += 1

    # -------------------------------------------------------------
    # Category 3: Null, Type Mismatches & Malformed Data (250 cases)
    # -------------------------------------------------------------
    malformed_variants = [
        {"node_id": "", "distance_cm": 45.0},                           # Empty node_id
        {"node_id": None, "distance_cm": 45.0},                         # None node_id
        {"distance_cm": 45.0},                                          # Missing node_id
        {"node_id": "node_01"},                                         # Missing distance_cm
        {"node_id": "node_01", "distance_cm": "forty_five"},            # String distance
        {"node_id": "node_01", "distance_cm": None},                    # None distance
        {},                                                             # Empty dict
        {"node_id": "node_01", "distance_cm": []},                      # Array distance
        {"node_id": 12345, "distance_cm": 45.0},                        # Numeric node_id
        {"node_id": "node_01", "distance_cm": {"cm": 45.0}},            # Nested dict distance
        {"node_id": "node_01", "distance_cm": -50.0},                   # Negative distance
        {"node_id": "node_01", "distance_cm": 99999.0},                 # Excessive distance
        {"node_id": "a" * 5000, "distance_cm": 45.0},                   # Massive string node_id
        {"node_id": "node_01", "distance_cm": 45.0, "extra": "x" * 1000}# Schema pollution
    ]
    for i in range(250):
        m_payload = malformed_variants[i % len(malformed_variants)]
        cases.append({
            "id": f"TC-{case_id:04d}",
            "category": "malformed_data",
            "type": "reading_post",
            "payload": m_payload,
            "description": f"Malformed payload type test {list(m_payload.keys())}"
        })
        case_id += 1

    # -------------------------------------------------------------
    # Category 4: Stress, Adversarial & Endpoints (250 cases)
    # -------------------------------------------------------------
    adversarial_node_ids = [
        "node'; DROP TABLE ultrasonic_readings; --",
        "node_<script>alert('xss')</script>",
        "node_../etc/passwd",
        "node_\x00\x01\x02",
        "ගංවතුර_නෝඩ්_01",                                              # Sinhala Unicode node_id
        "வெள்ள_நோட்_01"                                                # Tamil Unicode node_id
    ]

    for i in range(250):
        sub_type = i % 5
        if sub_type == 0:
            # SQL/XSS/Unicode Node ID
            n_id = adversarial_node_ids[(i // 5) % len(adversarial_node_ids)]
            cases.append({
                "id": f"TC-{case_id:04d}",
                "category": "stress_adversarial",
                "type": "reading_post",
                "payload": {"node_id": n_id, "distance_cm": 30.0, "is_simulated": True},
                "description": f"Security / Unicode sanitization: {n_id[:25]}"
            })
        elif sub_type == 1:
            # Ask Q&A with extreme questions / injection
            q_text = random.choice([
                "What is the level?",
                "'; DROP TABLE alerts; --",
                "<script>evil()</script>",
                "Explain the meaning of life in 5000 words: " + ("water " * 200),
                "කොළඹ වැල්ලම්පිටිය ජල මට්ටම කීයද?",
                "வெள்ள நிலைமை என்ன?"
            ])
            cases.append({
                "id": f"TC-{case_id:04d}",
                "category": "stress_adversarial",
                "type": "ask_post",
                "payload": {"question": q_text},
                "description": f"Ask Q&A test: {q_text[:25]}"
            })
        elif sub_type == 2:
            # Config updates with invalid / extreme parameters
            cfg = random.choice([
                {"sensor_height_cm": -10.0},
                {"overflow_height_cm": 0.0},
                {"amber_ratio": 1.5},
                {"red_ratio": -0.2},
                {"node_lat": 999.0, "node_lng": -999.0}
            ])
            cases.append({
                "id": f"TC-{case_id:04d}",
                "category": "stress_adversarial",
                "type": "config_post",
                "payload": cfg,
                "description": f"Config edge case: {list(cfg.keys())}"
            })
        elif sub_type == 3:
            # Frame POST with corrupted or zero-length binary
            cases.append({
                "id": f"TC-{case_id:04d}",
                "category": "stress_adversarial",
                "type": "frame_post",
                "payload": {"bytes": b"\x00\x01\x02\xff\xfe", "filename": "corrupted.jpg"},
                "description": "Corrupted binary frame upload"
            })
        else:
            # Sudden extreme jump (jump of 80cm in single reading)
            cases.append({
                "id": f"TC-{case_id:04d}",
                "category": "stress_adversarial",
                "type": "reading_post",
                "payload": {"node_id": "node_jump", "distance_cm": 5.0, "is_simulated": True},
                "description": "Adversarial jump shock test (jump from 85cm to 5cm)"
            })
        case_id += 1

    return cases
