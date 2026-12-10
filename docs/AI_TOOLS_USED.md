# AI Tools Used in FloodSentinel

In accordance with competition rules, this document tracks all AI systems, models, and assistants utilized in the design, development, and runtime operations of FloodSentinel.

| Date | Tool / Model | Vendor / Provider | Purpose / Role |
| :--- | :--- | :--- | :--- |
| 2026-12-06 | Antigravity AI Assistant | Google DeepMind | Architecture co-design, code generation, hardware tutor, test authoring |
| 2026-12-06 | Google AI Studio | Google | Prompt prototyping, schema definition for structured JSON outputs |
| 2026-12-06 | Gemini 2.5 Flash (`MODEL_FAST`) | Google | Visual gauge reading, structured vision inference, prompt polishing |
| 2026-12-06 | Grounding with Google Search | Google / Gemini API | Fetching real-time precipitation forecasts and Department of Meteorology alerts |
| 2026-12-06 | Grounding with Google Maps | Google / Gemini API | Fetching proximate relief centers, hospitals, and high-ground coordinates |
| 2026-12-06 | Gemini 2.5 Flash TTS (`MODEL_TTS`) | Google | Spoken trilingual emergency audio generation (Sinhala, Tamil, English) |
| 2026-12-06 | Gemma 2 / 4 E4B (`OLLAMA_GEMMA`) | Google / Ollama | Local edge inference fallback for vision gauge reading when offline |

## Dual-hazard extension

| Tool | Role |
| --- | --- |
| OpenAI Codex | Audited the Antigravity-built ZIP, built the Windows and Android apps, extended the backend, and ran automated and emulator checks. |
| Gemini API from Google AI Studio | Optional structured gauge reading and officer-reviewed English, Sinhala and Tamil drafts. |
| Vertex AI | Optional credentialed Gemini provider for the same advisory tasks. |
| Gemini Live API | Optional spoken drill briefing from the selected simulated sensor snapshot. |
| Google Agent Development Kit | Optional structured drafting agent for officer review. |
| Gemma through Ollama | Optional local fallback for structured drafting and gauge analysis. |

The Google model integrations need project credentials or a local model server. Dispatch decisions in the dual-hazard extension come from calibrated rules and the officer workflow. The gauge-analysis input is a labeled synthetic image generated from demo telemetry.

### Principles of Responsible AI Applied
1. **Human Safety Floor**: Deterministic mathematical rules establish the floor alert level. Gemini AI may only escalate or provide contextual guidance, never silently demote risk.
2. **Privacy by Design**: Edge vision pipeline inspects for human presence. If `person_present: true`, the image buffer is purged immediately and never persisted.
3. **No Fabricated Telemetry**: Simulated or synthetic scenarios are strictly watermarked as `SIMULATED` across dashboard telemetry, logs, and evaluation metrics.
