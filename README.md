# SlopeFlow LK

**Flood and landslide early warning for Sri Lanka**

<img src="apps/windows/src/renderer/assets/slopeflow-logo.png" alt="SlopeFlow LK project logo" width="250">

## Project links

- [Open the hosted Operations console](https://pamindu.alwaysdata.net/host/#top)
- [Download the Android APK](https://github.com/CodeJediX/slopeflow-lk/releases/download/v2.4.0/SlopeFlow-LK-2.4-online.apk)
- [Watch the competition demo on YouTube](https://youtu.be/6vNbwFZYDPE)
- [Download the competition demo MP4](https://github.com/CodeJediX/slopeflow-lk/releases/download/v2.4.0/SlopeFlow-LK-Competition-Demo-With-Preloader.mp4) (2:59.57, English narration and split-screen Android footage)
- [View the architecture diagram](docs/slopeflow-lk-architecture.png)
- [Read the pilot guide](docs/dual-hazard-pilot.md)

SlopeFlow LK connects flood and slope telemetry to an officer console and a town-based citizen inbox. The hosted project is a competition demo. It uses simulated readings and clearly labeled test warnings.

## What you can demonstrate

- Explore the 3D Sri Lanka sensor map and inspect rainfall-related flood readings and slope telemetry.
- Apply a moderate drill reading, watch the agent workflow, then review one broadcast in English, Sinhala, and Tamil.
- Issue a custom warning or an evacuation drill to a selected town. Live evacuation mode requires an approved officer sign-in and an official order reference.
- Apply **Way above threshold** to a simulated flood sensor. Registered phones in that town can sound a critical alarm. **Stop alarm** silences it from the inbox or notification.
- Generate a hazard report and check the integrations configured for the demo.

## System architecture

```mermaid
flowchart LR
    Sensor["Flood and slope telemetry"] --> API["FastAPI"]
    Drill["Officer drill controls"] --> API
    API --> Rules["Deterministic hazard rules"]
    Rules -->|"Moderate"| Review["Officer review"]
    Review -->|"Draft"| ADK["Google ADK"]
    ADK --> Gemma["Gemma on Netlify"]
    Review --> MT["Sinhala and Tamil translation"]
    Rules -->|"Critical"| Queue["Town alert queue"]
    Review -->|"Approved broadcast"| Queue
    API -->|"Custom or evacuation"| Queue
    Queue --> SQLite[("SQLite")]
    SQLite --> Phone["Android town inbox"]
    Phone --> Alarm["Critical alarm and Stop control"]
```

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend and storage | Python, FastAPI, SQLite, alwaysdata |
| Officer console | HTML, CSS, JavaScript, Electron, Google OAuth |
| Mapping and reports | MapLibre 3D, terrain tiles, Google Maps, Google Charts |
| Advisory and translation | Google ADK, Gemma 3 270M on Netlify, MyMemory demo translations |
| Citizen app | Native Java, Android SDK, notification channels, background drill polling |
| Sensor prototype | ESP32-CAM, ultrasonic flood gauge; simulated dual-hazard pilot telemetry |

## Try the hosted demo

1. Open the Operations console and sign in with Google.
2. Install the APK and register the phone to the same district and town as the sensor.
3. Use **Enable background drill delivery** in the app to receive drill alerts while it is in the background.
4. Apply a moderate or critical test reading. A moderate reading opens officer review. A critical one queues a town alert automatically.

## Local development

```sh
python -m pip install -r requirements-pilot.txt
python -m uvicorn backend.app.pilot:app --host 127.0.0.1 --port 8000
python -m unittest discover -s tests
```

The local console is at `http://127.0.0.1:8000/host/`. See the [pilot guide](docs/dual-hazard-pilot.md) for simulator nodes, API contracts, integration settings, and Android and Windows build commands. Deployment credentials belong in the hosting environment.

