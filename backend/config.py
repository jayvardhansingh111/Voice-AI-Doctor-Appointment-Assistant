"""Central configuration. Everything comes from environment variables / backend/.env.

API keys live only here (server side) and are never sent to the React app.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # python-dotenv is optional at import time so the core logic stays testable
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # pragma: no cover
    pass

BASE_DIR = Path(__file__).resolve().parent


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    # Database
    db_path: str = os.getenv("DB_PATH", str(BASE_DIR / "appointments.db"))
    slot_horizon_days: int = _int("SLOT_HORIZON_DAYS", 14)

    # LLM (Ollama, OpenAI-compatible endpoint)
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

    # Voice providers: "auto" = ElevenLabs if a key exists, otherwise open source
    elevenlabs_api_key: str = os.getenv("ELEVENLABS_API_KEY", "").strip()
    elevenlabs_voice_id: str = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
    elevenlabs_tts_model: str = os.getenv("ELEVENLABS_TTS_MODEL", "eleven_turbo_v2_5")
    stt_provider: str = os.getenv("STT_PROVIDER", "auto").lower()
    tts_provider: str = os.getenv("TTS_PROVIDER", "auto").lower()
    whisper_model: str = os.getenv("WHISPER_MODEL", "small")
    piper_base_url: str = os.getenv("PIPER_BASE_URL", "http://localhost:5000")

    # Audio formats shared with the browser client
    input_sample_rate: int = 16000   # browser -> server (PCM16 mono)
    output_sample_rate: int = 24000  # server -> browser (PCM16 mono)

    # Web
    cors_origins: tuple = tuple(
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
    )

    @property
    def resolved_stt(self) -> str:
        if self.stt_provider == "auto":
            return "elevenlabs" if self.elevenlabs_api_key else "whisper"
        return self.stt_provider

    @property
    def resolved_tts(self) -> str:
        if self.tts_provider == "auto":
            return "elevenlabs" if self.elevenlabs_api_key else "piper"
        return self.tts_provider


settings = Settings()
