# FloodSentinel 3-Minute Video Demonstration Script

**Target Time:** 2 minutes 50 seconds (Meets DevFest $\le$ 3:00 minute competition limit).  
**Track:** Sustainability Track — AI for Climate Resilience & Early Disaster Warning.

---

### [0:00 - 0:35] The Problem & The Solution
* **Visual:** Brief shot of flooded canal streets in Colombo/Kelani basin, transitioning to the $12 FloodSentinel hardware prototype mounted over a water test tray.
* **Narrator (Confident):**
  > *"In Sri Lanka, flash floods along the Kelani river and urban canal networks strike within minutes, catching dense residential communities unprepared. High-grade commercial telemetry stations cost thousands of dollars, leaving vulnerable neighbourhoods blind.
  > 
  > This is **FloodSentinel**: an open-source, resilient, sub-$15 IoT node combined with a Google AI multi-agent early warning pipeline that cross-checks physical sensor readings, predicts time-to-overflow, and broadcasts actionable trilingual alerts."*

---

### [0:35 - 1:20] How It Works: Sensor Fusion & Safety Floor
* **Visual:** Close-up of the AI Thinker ESP32-CAM, the HC-SR04 ultrasonic sensor, and the printed staff gauge. Screen capture of the dashboard showing live telemetry.
* **Narrator:**
  > *"The node combines an HC-SR04 ultrasonic sensor with an OV2640 camera watching a printed staff gauge.
  > 
  > In our backend, a deterministic safety rule engine calculates the rate of rise and time-to-overflow. Our core safety floor rule guarantees that AI may escalate alert levels based on upstream forecasts, but can never demote below physical safety thresholds.
  > 
  > Furthermore, our sensor validator eliminates false alarms: sudden jumps over 15cm or reading mismatches between ultrasonic and vision trigger a sensor fault lock rather than panic-inducing false alarms."*

---

### [1:20 - 2:05] Google AI Multi-Agent Pipeline & Grounding
* **Visual:** Screen capture showing the Multi-Agent Pipeline:
  1. Gemini Flash optical inspection of the staff gauge.
  2. Grounding with Google Search fetching rainfall advisories.
  3. Grounding with Google Maps identifying nearby shelters (e.g. Wellampitiya Community Centre).
  4. Trilingual output in Sinhala, Tamil, and English with Gemini TTS audio playback.
* **Narrator:**
  > *"When water rises, the Google AI pipeline springs into action:
  > 
  > 1. A Gemini Flash vision agent inspects the staff gauge while guaranteeing privacy: any frame detecting human presence is permanently purged immediately.
  > 2. A Risk Agent grounded with Google Search correlates real-time regional rainfall forecasts.
  > 3. A Responder Agent grounded with Google Maps identifies the nearest verified evacuation shelters and hospitals.
  > 4. Finally, our Alert Composer crafts culturally nuanced warnings in Sinhala, Tamil, and English, paired with spoken Gemini TTS broadcasts for non-literate community members."*

---

### [2:05 - 2:35] Edge Offline Resilience & Autonomous Failsafe
* **Visual:** Disconnecting the laptop Wi-Fi / running offline toggle. The local Ollama Gemma 4 fallback activates. Disconnecting the ESP32-CAM from Wi-Fi while water is high; the node triggers its local buzzer and strobe LED.
* **Narrator:**
  > *"True disaster resilience requires functioning when networks fail. If cloud connectivity drops, our backend seamlessly switches to an edge Gemma 4 model.
  > 
  > And even if all communications are severed, the ESP32-CAM's onboard NVS failsafe autonomously triggers its high-power flash beacon and buzzer if local water breaches critical levels."*

---

### [2:35 - 2:50] Conclusion & Submission Callout
* **Visual:** Dashboard displaying the live map, push-to-talk voice query, and final summary screen.
* **Narrator:**
  > *"With $12 in hardware and Google AI at its core, FloodSentinel proves that life-saving early warning systems can be decentralized, democratized, and deployed in every neighbourhood. Thank you."*
