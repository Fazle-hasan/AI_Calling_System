# Changelog

All notable changes to this project are tracked here. Format follows [Keep a Changelog](https://keepachangelog.com).

## [Unreleased]

## [0.4.0] — 2026-04-30

### Added
- `AGENTS.md` at project root — universal AI-onboarding guide.
- `.cursor/rules/` with 6 modular rules (project overview, backend Python, frontend Next.js, voice pipeline, costs, knowledge base, secrets).
- `CONTRIBUTING.md` for human contributors.
- `.editorconfig` for cross-editor consistency.
- `CHANGELOG.md` (this file).

### Changed
- `README.md` reorganized as a canonical entry point with clear paths to deeper docs.

### Fixed
- KB doc bug: `PLIVO_PHONE_NUMBER` corrected to `PLIVO_FROM_NUMBER` (matches actual env var).
- KB doc bug: `NEXT_PUBLIC_API_BASE` corrected to `NEXT_PUBLIC_API_URL`.
- KB doc bug: Deepgram TTS voice corrected from `aura-2-asteria-en` to `aura-2-amalthea-en` (matches code).
- KB doc bug: Deepgram STT/TTS env-var configurability flagged as TODO; values are currently hardcoded in `pipeline.py`.

## [0.3.0] — 2026-04-29

### Added
- `knowledge_base/` folder with 9 topic markdown files + 6 provider deep-dives + `cost_breakdown.xlsx` workbook + `build_cost_excel.py` generator.
- Cost workbook contains 9 sheets explaining per-second → per-year cost from first principles.

## [0.2.0] — 2026-04-28

### Added
- Gemini integration:
  - Live STT fallback (`GeminiMultimodalLiveSTTService`) when Deepgram is unset.
  - Batch STT helpers (`gemini_stt.transcribe_bytes` / `transcribe_file`).
  - `/transcribe` endpoint for testing.
  - Audio-aware qualifier (`qualifier.qualify_call_from_audio`).
- Loguru-based structured logging (`app.log`, `error.log`, `calls.jsonl`) with rotation.
- Logs viewer page in frontend (`/logs`).
- Logs API (`/logs`, `/logs/{name}`, `/logs/by-call/{id}`).
- `.env.example` reorganized into Tier 0–3 with explicit required/optional markers.

### Changed
- Default Gemini model: `gemini-2.0-flash` → `gemini-2.5-flash-lite` (2.0-flash deprecates June 1, 2026).
- SDK migration: `google-generativeai` → `google-genai`.
- Settings made tolerant: all third-party keys default to `""`; `validate_keys()` logs missing integrations.
- Supabase client made lazy: returns 503 cleanly if unconfigured.

## [0.1.0] — 2026-04-27

### Added
- FastAPI backend with REST endpoints for candidates, calls, leads, analytics.
- Pipecat-based voice pipeline (Plivo transport, Deepgram STT, Smallest.ai/Aura TTS, Gemini LLM).
- Custom `SmallestTTSService` (Smallest.ai integration).
- Custom `PlivoTransport` (μ-law 8kHz ↔ Pipecat frames).
- Post-call lead qualifier with structured-JSON output (Gemini).
- Next.js 14 dashboard: candidates, calls, leads, upload, dashboard with charts.
- Voice A/B toggle (Smallest.ai vs Aura).
- Supabase schema: candidates, calls, transcripts, lead_qualifications, call_batches.
- `docker-compose.yml` for one-command up.
- `docs/architecture.drawio` — multi-layer scalable architecture diagram.
- `SETUP.md` — step-by-step quick start.

### Architecture decisions
- Pipecat in separate venv (`requirements-voice.txt`) to dodge protobuf conflict with `google-genai`.
- Lazy-import pipecat in `pipeline.py` so REST API boots without it.
- Provider fallback chains: Deepgram → Gemini Live (STT), Smallest.ai → Aura (TTS).
