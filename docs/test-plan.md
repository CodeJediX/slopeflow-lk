# FloodSentinel Comprehensive Test Plan

## 1. Safety Rule Engine & Hysteresis Verification
* **Test Case 1.1: Threshold Escalation:**
  * Input: Progressive rise from 10cm to 90cm.
  * Expected: Transitions from GREEN $\rightarrow$ AMBER at 60cm, and AMBER $\rightarrow$ RED at 80cm. Actuators switch from OFF $\rightarrow$ SLOW $\rightarrow$ FAST.
* **Test Case 1.2: Hysteresis Anti-Flapping:**
  * Input: Level reaches 81cm (RED), then drops to 79cm.
  * Expected: System remains locked at RED until level falls strictly below 78cm (80 - 2cm hysteresis).
* **Test Case 1.3: Rate-of-Rise & Time-to-Overflow (TTO):**
  * Input: Rapid increase from 30cm to 50cm in 60 seconds (rate = 20cm/min). Remaining distance to overflow = 50cm.
  * Expected: TTO calculated as 2.5 minutes ($\le 10\text{ min}$). System triggers early RED alert regardless of absolute 50cm height.

## 2. Sensor Fault & Fusion Immunity
* **Test Case 2.1: Out-of-Range Spurious Reading:**
  * Input: HC-SR04 transmits 1.2cm (<2cm) or 450cm (>400cm).
  * Expected: Marked as `SENSOR FAULT`. Reading ignored, last valid height preserved. No false alarm raised.
* **Test Case 2.2: Obstruction / Sudden Jump:**
  * Input: Distance suddenly drops by 40cm (>15cm jump threshold) simulating someone placing a hand or debris below sensor.
  * Expected: Flagged as `SENSOR FAULT (Sudden distance jump)`. Alarm is NOT raised based on faulty single reading.
* **Test Case 2.3: Multimodal Discrepancy:**
  * Input: Ultrasonic indicates 35cm, but Camera Vision confirms staff gauge reading at 29cm ($>3\text{ cm}$ mismatch).
  * Expected: Flagged as `SENSOR FAULT`. Vision reading prioritized over ultrasonic.

## 3. Privacy by Design
* **Test Case 3.1: Human Detection in Frame:**
  * Input: Camera captures image with human face or limb near canal.
  * Expected: Vision agent flags `person_present: true`. Frame buffer purged immediately from memory; zero disk writes.

## 4. Autonomous Offline & Failsafe Resilience
* **Test Case 4.1: Cloud Connection Dropout:**
  * Input: Server disconnected from public internet.
  * Expected: Pipeline auto-switches to local Ollama Gemma 4 backend for edge gauge parsing; deterministic fallback templates broadcast alerts.
* **Test Case 4.2: Edge Node Local Failsafe:**
  * Input: Node disconnects from Wi-Fi for $>60\text{ seconds}$ while water level $\ge 80\text{ cm}$.
  * Expected: ESP32-CAM queries internal NVS flash and activates loud buzzer and strobe beacon autonomously.
