# FloodSentinel Hardware Assembly & Wiring Guide

This guide details the complete hardware build for the FloodSentinel edge sensor node. Total hardware BOM is approximately $12 USD (~3,700 LKR).

## 1. Bill of Materials (BOM)
* **1x AI Thinker ESP32-CAM module** with OV2640 camera and CH340 USB-MB baseboard.
* **1x HC-SR04 Ultrasonic Ranging Sensor** (5V).
* **1x 1 kΩ Resistor** (1/4W through-hole).
* **1x 2 kΩ Resistor** (1/4W through-hole) - or two 1 kΩ in series.
* **1x 5V Active Buzzer** (Continuous tone when energized).
* **Breadboard / Perma-proto board & jumper wires**.
* **5V $\ge$2A Micro-USB Power Supply** (Dedicated phone charger adapter; do not power high-current flash from passive unpowered USB hubs).

---

## 2. Pin Mapping & Schematic Connections

### HC-SR04 Ultrasonic Sensor
| HC-SR04 Pin | ESP32-CAM Pin | Wiring Details |
| :--- | :--- | :--- |
| **VCC** | **5V** (Pin 5V on MB base) | Ultrasonic transmitter requires 5V to fire transducer pulses |
| **GND** | **GND** (Common Ground) | Direct connection |
| **TRIG** | **GPIO 13** | Direct connection (ESP32 output 3.3V easily triggers HC-SR04) |
| **ECHO** | **GPIO 14** (Via Divider) | **CRITICAL:** Echo outputs a 5V pulse which can damage the ESP32 3.3V pin. Wire voltage divider below! |

#### Echo Voltage Divider Circuit
```
HC-SR04 ECHO (5V pulse)
       │
      [1 kΩ]
       │
       ├───> ESP32-CAM GPIO 14 (Safe ~3.3V pulse)
       │
      [2 kΩ]
       │
      GND
```
*Calculation:* $V_{\text{out}} = 5\text{V} \times \frac{2\text{k}\Omega}{1\text{k}\Omega + 2\text{k}\Omega} = 3.33\text{V}$ (Ideal logic level).

### Active Buzzer
| Buzzer Pin | ESP32-CAM Pin | Details |
| :--- | :--- | :--- |
| **VCC (+)** | **GPIO 15** | Driven directly via software patterns |
| **GND (-)** | **GND** | Common ground |

### Flash Beacon
* Uses the high-power onboard transistor-driven white LED connected internally to **GPIO 4**. No external wiring required.

---

## 3. Physical Installation & Splash Shielding
1. **Camera Alignment:** Mount the ESP32-CAM perpendicular to the printed matte staff gauge ruler, approximately $30-50\text{ cm}$ away.
2. **Ultrasonic Orientation:** Mount HC-SR04 facing strictly downward perpendicular to the water surface. Ensure no mounting bracket ribs or canal side walls obstruct the $15^\circ$ ultrasonic cone.
3. **Moisture Protection:** Enclose electronics in a waterproof plastic junction box with a clear acrylic front window for the lens and downward-facing cutouts for ultrasonic cones. Add a desiccant pack inside.
