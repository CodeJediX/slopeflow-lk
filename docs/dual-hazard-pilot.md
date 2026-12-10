# SlopeFlow LK dual-hazard pilot

The Windows console monitors flood and landslide sensors, reviews moderate readings, and sends town warnings. Android residents register their name, district and town. The backend records the recipient set when the alert is created, and the app checks its current registration before showing a notification.

For a public HTTPS drill with the database stored on the host, see the [alwaysdata deployment guide](hosting-alwaysdata.md).

```mermaid
flowchart LR
  Devices["Instrument or simulator"] --> API["FastAPI telemetry"]
  API --> Rules["Per-sensor risk rules"]
  Rules -->|Moderate| Host["Windows officer console"]
  Rules -->|Critical| Queue["Town dispatch records"]
  Host -->|Officer sends| Queue
  Host -->|Advisory only| AI["Gemini or local Gemma"]
  Queue --> Inbox["Matching Android inbox"]
  Queue --> Push["FCM notification"]
  Push --> Inbox
```

## Run the drill

1. Install Python 3.11+ and run `python -m pip install -r requirements-pilot.txt` at the project root.
2. Run `run.bat` for an emulator or `run.bat --lan` for a phone on your private Wi-Fi. If Windows resolves a different Python, set `FLOODSENTINEL_PYTHON` to your Python 3.11+ executable before starting the batch file.
3. Open `build/windows/SlopeFlowLKSetup.exe` and launch the installed host. It opens with the hosted backend selected. For a local drill, set **Backend origin** to `http://127.0.0.1:8000` and use `floodsentinel-demo`. The local browser view at `http://127.0.0.1:8000/host/` uses the same controls.
4. Install `apps/android/app/build/outputs/apk/debug/app-debug.apk`. An Android emulator uses `http://10.0.2.2:8000` automatically. On a physical phone, open **Backend connection** and enter the PC's private network address with port 8000, such as `http://192.168.1.50:8000`. Keep the PC and phone on the same private network.
5. Enter a test name and select **Gampaha → Miriswatta**, or register in one of the other covered towns. Allow notifications and select **Enable background drill delivery** to receive a local test notification when the app is minimized. The app shows an ongoing drill indicator while listening. Android limits the lifetime of this background service.
6. Select a sensor in the Windows console. Open a moderate case, find it in **Town broadcast**, verify the recipient count, and send. A critical case dispatches automatically. Drill alerts are visibly labeled **TEST** and have no real-world action.

| Sensor | Simulation | Expected result |
| --- | --- | --- |
| Miriswatta Canal | Dry, Normal | Telemetry update only |
| Miriswatta Canal | Slightly above threshold | Officer review and manual broadcast |
| Miriswatta Canal | Way above threshold | Automatic critical drill |
| Peradeniya Slope | No slide | Telemetry update only |
| Peradeniya Slope | Moderate slide | Officer review and manual broadcast |
| Peradeniya Slope | Major landslide | Automatic critical drill |
| Samasara Slope, Aranayake | No slide, moderate slide, major landslide | Telemetry only, officer review, or automatic critical drill for Aranayake |

Each simulated slope has a default baseline, then reports tilt change (degrees), soil moisture (percent), and X/Y/Z accelerometer readings (g) as samples are applied. Historical telemetry is preserved. The Samasara Slope pin uses documented landslide coordinates near Aranayake as the pilot location. [International Consortium on Landslides](https://www.landslides.org/report/aranayaka-landslide/)

Register a second client in Yakkala while applying Miriswatta and Peradeniya cases. The Yakkala inbox should stay empty. Change a client's town and repeat to verify it receives only alerts for the new registration. The **Simulate SIM offline** button is independent of sensor risk. Demo pin coordinates represent simulated sites. The app keeps a deployed town available for registration during a device outage.

## Rebuild

| Build | Command | Output |
| --- | --- | --- |
| Windows Forge installer | `./scripts/build-windows.ps1` | `apps/windows/out/make/squirrel.windows/x64/SlopeFlowLKSetup.exe` |
| Windows offline installer | `./scripts/build-windows.ps1 -OfflineRuntime C:\path\electron-v45.6.1-win32-x64.zip` | `build/windows/SlopeFlowLKSetup.exe` |
| Debug Android APK | `./scripts/build-android.ps1` | `apps/android/app/build/outputs/apk/debug/app-debug.apk` |
| FCM debug APK | `./scripts/build-android.ps1 -Firebase -BackendOrigin https://your-backend.example` | `apps/android/app/build/outputs/apk/debug/app-debug.apk` |
| Signed Android release | `./scripts/build-android.ps1 -Firebase -Release -BackendOrigin https://your-backend.example` | `apps/android/app/build/outputs/apk/release/app-release.apk` |

Windows requires Node/npm for Forge. The offline path uses the pinned official Electron Windows x64 ZIP and the Windows .NET Framework compiler. Android uses the checked-in Gradle 8.10.2 wrapper, Android Gradle Plugin 8.7.3, SDK 35, Build Tools 35.0.1, and JDK 17+ (Android Studio's JBR 21 works). For Android release signing, set `FLOODSENTINEL_ANDROID_KEYSTORE`, `FLOODSENTINEL_ANDROID_STORE_PASSWORD`, `FLOODSENTINEL_ANDROID_KEY_ALIAS`, and `FLOODSENTINEL_ANDROID_KEY_PASSWORD` outside source control.

Run the automated backend tests with `python -B -m unittest discover -s tests -v`. The seven-state test includes same-district and cross-district exclusion, manual and automatic delivery, and protection against stale registration and duplicate telemetry.

## Verified drill results

- All 16 automated tests passed, including the seven-state matrix and a mocked Gemini request/response contract test.
- Applied all seven cases through the installed Windows console. The Android 16 emulator showed both moderate notifications after manual dispatch and both critical notifications automatically while minimized.
- Yakkala received zero alerts during the Miriswatta and Peradeniya runs. After the Android registration switched to Peradeniya, a new Miriswatta critical drill stayed out of its inbox. The Windows SIM marker changed to offline and recovered.
- Live Google model responses, Maps tiles, Firebase cloud delivery, and physical hardware require their own configured tests. The verified Android background path used the local drill connection.

## Google integrations

- **Gemini via AI Studio.** Set `GEMINI_API_KEY` in a local `.env` file or the server environment. In the Windows console, use **Analyze demo gauge** to get a structured waterline observation from a sample camera image. Use **Draft with Google AI** on a moderate warning to get an editable English, Sinhala, and Tamil draft. The model source appears in the interface. No citizen profiles go into these prompts. [AI Studio](https://aistudio.google.com/) · [Gemini API](https://ai.google.dev/gemini-api/docs)
- **Gemma fallback.** Run a local Ollama server with `gemma3:4b`, set `FLOODSENTINEL_OLLAMA_URL`, and optionally select a different vision-capable model with `FLOODSENTINEL_GEMMA_MODEL`. The model responses are advisory. Risk and broadcast decisions continue through the deterministic path. [Gemma](https://ai.google.dev/gemma)
- **Vertex AI.** Set `FLOODSENTINEL_VERTEX_PROJECT` and Application Default Credentials, with `GOOGLE_CLOUD_LOCATION=global` or a location that supports the configured model. The same structured advisory requests then use the Vertex AI endpoint. [Vertex AI setup](https://docs.cloud.google.com/gemini/platform/models/start)
- **Gemini Live.** Install `requirements-google.txt`, set `GEMINI_API_KEY` and `FLOODSENTINEL_LIVE_MODEL=gemini-4-live`, and select **Get spoken drill briefing** in the inspector. The app plays a Gemini Live audio briefing for the selected simulated sensor. The briefing stays in the officer console. [Gemini Live SDK guide](https://aistudio.google.com/docs/live-api/get-started-sdk)
- **Agent Development Kit.** Install `requirements-adk.txt`, configure the ADK Gemini provider with `GOOGLE_API_KEY`, and set `FLOODSENTINEL_DRAFT_ENGINE=adk`. The draft button runs a structured ADK advisory agent with a fresh session and no dispatch tools. [Google ADK](https://google.github.io/adk-docs/)

For **Gemma with ADK**, install `requirements-adk.txt` and set `FLOODSENTINEL_DRAFT_ENGINE=adk`. Set `FLOODSENTINEL_GEMMA_MODEL` to the model served by Ollama or a compatible Gemma server. Use `FLOODSENTINEL_OLLAMA_URL` for Ollama, or `FLOODSENTINEL_GEMMA_API_BASE` with a `/v1` base URL for a server that supports OpenAI-compatible JSON schema responses. Set `FLOODSENTINEL_GEMMA_TOKEN` when the endpoint requires bearer authentication. Keep that token on the backend. On the hosted demo use an HTTPS model endpoint reachable from alwaysdata. A successful advisory displays **Google ADK · Gemma** and remains editable before sending. [Google ADK Gemma guide](https://adk.dev/agents/models/google-gemma/)

On alwaysdata, pass `adk` after the archive checksum when running the release installer (`sh install.sh "$digest" adk`). This installs and imports the ADK runner before switching the active release. Add the draft engine, model name, endpoint and token to the site's server environment and restart the site. In the signed-in demo, generate a draft for a moderate drill warning and verify its **Google ADK · Gemma** source. If inference fails, the existing draft tool shows **Standard template**.

The hosted demo uses Gemma 3 270M Instruct on Netlify. The build under `deploy/netlify-gemma` packages the Linux inference runtime, and the function downloads and verifies the model on a cold start. Configure `GEMMA_ENDPOINT_TOKEN` on the Netlify project and use the same value as `FLOODSENTINEL_GEMMA_TOKEN` in the alwaysdata site environment. The hosted Gemma model accepts text advisory requests. The console displays its Sinhala and Tamil drafts only when the fields contain their expected scripts. A cold request can take longer than later drafts. [Gemma model weights](https://huggingface.co/ggml-org/gemma-3-270m-it-GGUF)

In **Operations → Town broadcast**, select a moderate warning and choose **Draft & translate**. Google ADK and Gemma can draft from the standard warning, and MyMemory supplies editable Sinhala and Tamil translations of the English text for the demo. The workflow shows completed checks, work in progress, and the queue receipt. Review the combined preview, then select **Send 3-language alert** to put one complete message in each registered recipient's town inbox. [MyMemory translation](https://mymemory.translated.net/doc/)

- **Google Maps.** Set `GOOGLE_MAPS_API_KEY`, enable the Maps JavaScript API, and restrict the browser key to the hosted backend origin. Missing keys, load failures, and authorization failures fall back to a bundled schematic map and selectable fleet. The schematic is for sensor selection. [Maps JavaScript setup](https://developers.google.com/maps/documentation/javascript/get-api-key)
- **FCM.** Register Android application ID `lk.floodsentinel.citizen` in Firebase. Put its `google-services.json` in `apps/android/app`, set `FIREBASE_PROJECT_ID` and server Application Default Credentials, install `requirements-google.txt`, and rebuild with `-Firebase`. The server uses device tokens with recipient revisions. Firebase acceptance and phone display are distinct delivery stages. [Firebase setup](https://firebase.google.com/docs/android/setup) · [FCM authorization](https://firebase.google.com/docs/cloud-messaging/send/v1-api)
- **Cloud Run.** The included Dockerfile can serve a temporary demo on Cloud Run. Set a dedicated `FLOODSENTINEL_HOST_KEY` before sharing it. Treat its SQLite file as disposable there. Keep private data and public-warning environments on storage that supports SQLite locking and backups, or migrate the store to a managed database before horizontal scaling. [Cloud Run container contract](https://cloud.google.com/run/docs/container-contract)

## Ingestion contract

Every physical node has a dedicated bearer credential and a configured device ID. Use one stable `event_id` per sample across retries. Heartbeats and valid telemetry update the server's receipt timestamp. A physical node becomes offline after 90 seconds without either update.

| Endpoint | JSON fields |
| --- | --- |
| `POST /api/devices/heartbeat` | `device_id` |
| `POST /api/telemetry/flood` | `device_id`, `event_id`, `water_level_cm`, `threshold_pct`, optional `secondary_sensor_triggered` and HTTPS `camera_snapshot_url` |
| `POST /api/telemetry/landslide` | `device_id`, `event_id`, `axis_x`, `axis_y`, `axis_z`, `tilt_delta_deg`, `soil_moisture_pct` |

`threshold_pct` is 100 × the water level divided by the node's calibrated overflow height. Values over 100 are valid within schema bounds. Measured axes use g, and tilt is a delta from the baseline in degrees. For a future physical pilot, set `FLOODSENTINEL_MODE=live`, use a separate database and long officer/device keys, and supply `FLOODSENTINEL_NODE_FILE` and `FLOODSENTINEL_DEVICE_KEYS`. Provision each node with its hazard, coordinates, district, town, and calibrated rules. For flood nodes, rules include overflow height, moderate and critical percentages, percentage hysteresis, time-to-overflow thresholds, and the allowed percentage discrepancy. Landslide nodes use calibrated moderate and critical tilt and soil-moisture thresholds. Deploy behind HTTPS and validate site thresholds, camera permissions, warning wording and authority workflows before operating as a public service.

## Competition demo

The supplied rules list AI coding assistants as allowed and Antigravity as an optional proof-based bonus. The team reported using Antigravity to build the original prototype. Use the team's actual Antigravity project screenshot as proof and disclose Codex for the Windows, Android and backend extension. No bonus is assumed.

For a three-minute video in the Sustainability and disaster resilience track, start with the alert problem and three covered towns. Show a sample gauge analyzed with Gemini, attach the phone view, then apply one moderate case with an editable warning and one critical case with automatic delivery. Show a different-town inbox staying empty. Close with the deterministic dispatch rules, camera-data boundary, and the next step of calibrated field validation. Record the Google model output from an actual configured run and use only measured claims.
