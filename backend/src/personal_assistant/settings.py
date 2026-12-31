"""Everything the environment can set. The image and the private env files supply it."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    database_url: str = field(default="", repr=False)
    """A PostgreSQL database for chats and settings. Without it they are in SQLite, in data_dir."""
    environment: str = "development"
    password_hash: str = ""
    """Without one there is no sign-in, and the app serves this computer only."""
    host: str = "127.0.0.1"
    """The address uvicorn listens on. It reads the same variable."""
    allowed_hosts: frozenset[str] = frozenset()
    """Names the app may be opened at besides localhost, such as a reverse proxy's. uvicorn itself
    reads FORWARDED_ALLOW_IPS, the proxies that may say a request came over HTTPS."""
    static_dir: Path | None = None
    lock_file: Path | None = None
    speech_dir: Path | None = None
    listener: str = ""
    """Who listens until the owner chooses in Settings, such as whisper-small."""
    commit: str = "unknown"
    version: str = "dev"
    """The release tag from deploy.sh, else what scripts/version.sh put in the image."""
    model: str = "qwen3.5:4b"
    ollama_url: str = "http://127.0.0.1:11434/v1"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        static_dir = env.get("PA_STATIC_DIR")
        lock_file = env.get("PA_LOCK_FILE")
        speech_dir = env.get("PA_SPEECH_DIR")
        names = (name.strip().lower() for name in env.get("PA_ALLOWED_HOSTS", "").split(","))
        return cls(
            data_dir=Path(env.get("PA_DATA_DIR") or "/data"),
            database_url=env.get("DATABASE_URL", "").strip(),
            environment=env.get("PA_ENVIRONMENT") or "development",
            password_hash=env.get("PA_PASSWORD_HASH", ""),
            host=env.get("UVICORN_HOST") or cls.host,
            allowed_hosts=frozenset(name for name in names if name),
            static_dir=Path(static_dir) if static_dir else None,
            lock_file=Path(lock_file) if lock_file else None,
            speech_dir=Path(speech_dir) if speech_dir else None,
            listener=env.get("PA_LISTENER") or cls.listener,
            commit=env.get("PA_COMMIT") or "unknown",
            version=env.get("PA_RELEASE") or env.get("PA_VERSION") or cls.version,
            model=env.get("PA_MODEL") or cls.model,
            ollama_url=env.get("PA_OLLAMA_URL") or cls.ollama_url,
        )
