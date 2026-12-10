# FloodSentinel Architecture

FloodSentinel is a resilient, sub-$15 IoT and Multi-Agent AI flood early warning system designed for Sri Lanka's urban drainage canals and flash-flood prone river basins (e.g. Kelani River, Wellampitiya, Kolonnawa).

```mermaid
flowchart TD
    subgraph EdgeNode["Physical Edge Node (~$12 USD)"]
        US[HC-SR04 Ultrasonic Sensor] -->|Median of 5 samples| ESP[ESP32-CAM AI Thinker]
        CAM[OV2640 Optical Camera] -->|VGA JPEG 60s| ESP
        DIV[1k/2k Echo Divider] -.-> ESP
        ESP --> BUZZ[Active Buzzer GPIO15]
        ESP --> LED[Flash Beacon GPIO4]
        NVS[(NVS Stored RED Threshold)] <--> ESP
    end

    subgraph Backend["FloodSentinel Backend (FastAPI + SQLite)"]
        API[FastAPI Endpoints]
        VAL[Deterministic Sensor Validator]
        RULE[Deterministic Safety Floor Engine]
        DB[(SQLite Telemetry & Alerts)]
        SIM[Scenario Simulator]

        API --> VAL
        VAL --> RULE
        RULE --> DB
        SIM -.-> API
    end

    subgraph GoogleAI["Google AI Multi-Agent Pipeline"]
        VISION[Agent 1: Gauge Vision Agent\nGemini 2.5 Flash]
        RISK[Agent 3: Risk Assessment Agent\nGrounding with Google Search]
        RESP[Agent 4: Responder Agent\nGrounding with Google Maps]
        COMP[Agent 5: Alert Composer Agent\nGemini + Gemini TTS]
    end

    subgraph OfflineEdge["Offline Resilience Fallback"]
        GEMMA[Ollama Gemma 4 / Gemma 2\nLocal Edge LLM]
        FAILSAFE[Node Local NVS Failsafe\nAutonomous Alarm]
    end

    subgraph Dashboard["Live Responsive Dashboard"]
        UI[Single-Page Web UI\nHigh-Contrast Alert Banners]
        CHART[Live Level & Rate Chart]
        MAP[Google Maps / Leaflet Shelters]
        VOICE[Push-to-Talk Voice Q&A]
    end

    %% Edge to Backend
    ESP -->|POST /api/readings| API
    ESP -->|POST /api/frames| API
    API -->|GET /api/nodes/{id}/command| ESP

    %% Backend to AI Agents
    API --> VISION
    VISION -->|gauge_cm, debris, person_present| VAL
    RULE --> RISK
    RISK -->|Escalation Only| RULE
    RULE --> COMP
    RESP -->|Nearest Shelters| COMP

    %% Offline Paths
    API -.->|After 3 failures| GEMMA
    ESP -.->|If disconnected > 60s & level >= RED| FAILSAFE
    FAILSAFE --> BUZZ
    FAILSAFE --> LED

    %% Dashboard Feed
    DB -->|Server-Sent Events /api/stream| UI
    UI --> CHART
    UI --> MAP
    UI --> VOICE
    VOICE -->|POST /api/ask| API
```

## Core Architectural Guarantees
1. **Safety Floor Principle:** The mathematical rule engine determines the foundational alert level. Gemini AI may only escalate risk (e.g. factoring heavy upstream rainfall detected via Google Search), never silently demote below the rule floor.
2. **Privacy by Design:** If the Gauge Vision agent detects human presence (`person_present: true`), the image frame is purged immediately from memory and never persisted.
3. **Sensor Fault Immunity:** Ultrasonic readings outside $2-400\text{ cm}$, jumps $>15\text{ cm}$, or optical gauge discrepancies $>3\text{ cm}$ are marked as `SENSOR FAULT`. The system holds the last valid level and never triggers false alarms from erratic sensor noise.
4. **Autonomous Local Failsafe:** If Wi-Fi fails and the backend is unreachable for $>60\text{ seconds}$, the ESP32-CAM references its locally stored NVS threshold. If water reaches RED, the onboard buzzer and high-power flash LED trigger an immediate acoustic and optical emergency alarm.
