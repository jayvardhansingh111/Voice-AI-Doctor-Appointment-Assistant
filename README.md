# Voice AI Doctor Appointment Assistant

Talk to "Clara", the clinic's voice receptionist, to **check doctor availability, book, and cancel appointments**.
Everything the assistant does goes through Python functions and SQLite; the dashboard updates the moment a booking or cancellation happens.

```
Browser mic ──PCM16/WebSocket──▶ FastAPI /ws/voice
                                   │  Pipecat pipeline
                                   ▼
        VAD → STT (ElevenLabs | faster-whisper) → LLM (Ollama, Qwen2.5)
                                                     │ function calling
                                                     ▼
                              tools.py → services → SQLite (appointments.db)
                                                     │ result back to the LLM
        Browser speaker ◀──PCM16/WebSocket── TTS (ElevenLabs | Piper) ◀┘

SQLite change ──▶ EventHub ──/ws/events──▶ React dashboard (instant refresh + toast)
```

## Project layout

```
backend/
  main.py                 FastAPI app: REST + /ws/voice + /ws/events
  voice_agent.py          Pipecat pipeline, STT/TTS provider switch, transcript relay
  ai_model.py             Ollama LLM service, system prompt, health probe
  tools.py                check_doctor_availability / book_appointment / cancel_appointment (+ LLM tool schemas)
  doctor_service.py       Doctor search, slots, dashboard stats
  appointment_service.py  Transactional book / cancel / list
  database.py             Schema, transactions, mock doctors + slots
  models.py               Pydantic API models        validators.py  phone / date / time parsing
  config.py               Environment settings       events.py      Live dashboard event hub
  tests/test_core.py      19 tests (stdlib unittest)
frontend/
  src/pages, components, hooks, services, assets      public/pcm-capture.js (AudioWorklet)
```

## 1. Install Ollama and the model (free, local)

| OS | Install |
|---|---|
| Windows / macOS | Download the installer from https://ollama.com/download |
| Linux | `curl -fsSL https://ollama.com/install.sh \| sh` |

```bash
ollama pull qwen2.5:3b      # ~2 GB, good instruction + tool-calling support for its size
ollama list                 # confirm it is listed
```
Ollama runs as a background service on `http://localhost:11434`. If it is not running: `ollama serve`.

> **Reliability tip:** 3B models are fast but occasionally fumble tool calls. If you have 8 GB+ RAM/VRAM, set
> `OLLAMA_MODEL=qwen2.5:7b` (after `ollama pull qwen2.5:7b`). The backend also enforces the safety rules itself (see below), so a weak model can't skip them.

## 2. Backend (Python 3.11+)

```bash
cd backend
python -m venv .venv
# Activate the same environment in every terminal (PowerShell):
# ..\.venv\Scripts\Activate.ps1       # if the environment is in the project root
# .\.venv\Scripts\Activate.ps1         # if created in backend/
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
```

Always start Uvicorn, Piper, and run tests from that activated environment so the
backend can import the installed speech providers.

### Choose your voice stack

**A. ElevenLabs** (best quality; needs an API key): put `ELEVENLABS_API_KEY=...` in `backend/.env`. Done: `auto` picks it up.

**B. Fully open source / free** (leave the key empty):
- *STT:* faster-whisper runs inside the backend (model downloads on first call; `WHISPER_MODEL=small` by default, use `base` on slow CPUs).
- *TTS:* Piper runs as a local server. `piper-tts` and Flask are included in `requirements.txt`. Download a voice once, then start the server in a **second terminal** using the same Python environment as the backend:
  ```bash
  python -m piper.download_voices --download-dir voices en_US-lessac-medium
  python -m piper.http_server -m en_US-lessac-medium --data-dir voices --download-dir voices
  # serves synthesis requests on http://localhost:5000/synthesize
  ```
  (Flags can differ between Piper releases; see the Piper docs if this errors.)

You can mix them, e.g. `STT_PROVIDER=whisper` with `TTS_PROVIDER=elevenlabs`. The dashboard header shows which providers are active.

### Run

```bash
python -m uvicorn main:app --reload --port 8000
```
The SQLite database, 6 mock doctors, 14 days of slots and 4 demo appointments are created automatically on first start.
Health check: http://localhost:8000/api/health · API docs: http://localhost:8000/docs

## 3. Frontend (Node 18+)

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```
Use Chrome, Edge or Firefox on `localhost` (microphone access requires localhost or HTTPS). Vite proxies `/api` and `/ws` to port 8000, so the React bundle contains **no API keys and no backend secrets**.

## 4. Try it

Click **Start call**, allow the microphone, then say things like:
- "Which doctors do you have?" / "I need a cardiologist."
- "Book Dr. Sharma on Friday at ten." Clara asks for your number, reads it back digit by digit, and books only after you say yes.
- "Cancel my appointment." Demo number `9876543210` has an upcoming booking.

Watch the booking appear in **Appointments** with a toast. You can also cancel from the table. Doctors and open slots update live.

## Safety and validation

- **Phone confirmation is enforced in code, not only in the prompt.** `tools.py` refuses to book or cancel until the number has been read back *and* the caller has spoken again; a model that sets `phone_confirmed=true` too early is blocked.
- **No double booking:** bookings run in `BEGIN IMMEDIATE` transactions, and a partial unique index (`appointments(slot_id)` for live appointments) makes duplicates impossible at the database level. A test fires 8 simultaneous bookings at one slot: exactly one wins.
- Phone numbers: 10-15 digits, optional `+`, spoken digits ("nine eight seven...") are converted. Slots are re-validated (exists, free, in the future, no clash for the same number) before saving.
- Cancelling over voice only works on the caller's own appointments. Past appointments can't be cancelled.
- API keys live only in `backend/.env`. No login/OTP/caller-ID, as specified.
- Errors surface as: dashboard banner + retry, call-panel messages (mic blocked, backend offline, Ollama missing/model not pulled), and spoken explanations from Clara.

## Tests

```bash
cd backend
python -m unittest discover -s tests -v      # pytest also works
```
Covers validators, search, booking/cancel, race conditions, the phone gate, and the full tool flows.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Header says "Ollama is not running" | Start Ollama (`ollama serve`) |
| "Model qwen2.5:3b not installed" | `ollama pull qwen2.5:3b` |
| Call stuck on *Connecting* | First call downloads the Whisper model, so wait, or set `WHISPER_MODEL=base`. Check the backend log. |
| "Piper TTS" error / no voice | Start the Piper server (step 2B) or set an ElevenLabs key |
| Mic blocked | Allow the mic in the browser address bar; use `localhost` or HTTPS |
| Assistant talks over itself | Use headphones; the browser's echo cancellation is on but laptop speakers can still leak |
| Pipecat `ImportError` / argument errors | Install dependencies with `python -m pip install -r requirements.txt` in the backend's active virtual environment, then restart the backend. The pipeline supports both legacy and current Pipecat context APIs; provider-specific argument errors may still require matching the Pipecat version to the provider. |

## Verification status (please read)

Built and verified in an offline sandbox: the **database, services, tools, validators and race-condition handling** (19 passing tests), the **React app** (compiles; components render with sample data) and the **audio downsampler** (48 kHz and 44.1 kHz to 16 kHz).
**Not executed here:** the live Pipecat pipeline, Ollama, ElevenLabs/Whisper/Piper, FastAPI and Tailwind (no network to install them). `voice_agent.py` includes compatibility for the legacy and current Pipecat context APIs; provider-specific constructor arguments can still vary by installed version.
