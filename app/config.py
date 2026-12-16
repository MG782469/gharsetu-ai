"""Settings from environment. Secrets are read here and never logged."""
from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    DATABASE_URL: str = ""
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    SUPABASE_BUCKET: str = "gharsetu-docs"
    GEMINI_API_KEY: str = ""
    GEMINI_API_KEY_2: str = ""
    GEMINI_API_KEY_3: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBED_MODEL: str = "gemini-embedding-001"
    GNANI_MODE: str = "mock"
    GNANI_API_KEY: str = ""
    GNANI_STT_PROFILE: str = "hindi"
    GNANI_TIMBRE_MODEL: str = "timbre-v2.5"
    GNANI_TIMBRE_VOICE: str = "Nalini"
    WHATSAPP_MODE: str = "off"
    WHATSAPP_GRAPH_VERSION: str = "v21.0"
    WHATSAPP_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""
    DEMO_PUBLIC: bool = False
    WORKER_TOKEN: str = ""
    PUBLIC_BASE_URL: str = ""
    RATE_LIMIT_PER_MIN: int = 40  # a family tapping through the yes/no questions sends ~15 in a minute
    PHONE_SALT: str = "gharsetu-demo"
    PASSPORT_SIGNING_KEY: str = ""  # optional base64 Ed25519 seed; else derived from PHONE_SALT
    CASE_DB_PATH: str = "gharsetu.sqlite3"

    @classmethod
    def from_env(cls) -> "Settings":
        kwargs = {}
        for name, f in cls.__dataclass_fields__.items():
            raw = os.getenv(name)
            if raw is None:
                continue
            raw = raw.strip()
            if f.type in ("bool", bool):
                kwargs[name] = raw.lower() in ("1", "true", "yes")
            elif f.type in ("int", int):
                kwargs[name] = int(raw)
            else:
                kwargs[name] = raw
        return cls(**kwargs)

    @property
    def storage_backend(self) -> str:
        return "pg" if self.DATABASE_URL else "sqlite"

    @property
    def gemini_keys(self) -> list[str]:
        return [k for k in (self.GEMINI_API_KEY, self.GEMINI_API_KEY_2, self.GEMINI_API_KEY_3) if k]
