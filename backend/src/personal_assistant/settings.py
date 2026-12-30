"""Everything the environment can set. The image and the private env files supply it."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from personal_assistant.cloud import Cloud


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    environment: str = "development"
    password_hash: str = ""
    """Without one there is no sign-in, and the app serves this computer only."""
    host: str = "127.0.0.1"
    """The address uvicorn listens on. It reads the same variable."""
    static_dir: Path | None = None
    lock_file: Path | None = None
    speech_dir: Path | None = None
    listener: str = "parakeet"
    """Or a Whisper model that scripts/get-speech-models.sh downloaded, such as whisper-small."""
    commit: str = "unknown"
    model: str = "qwen3.5:4b"
    ollama_url: str = "http://127.0.0.1:11434/v1"
    cloud: Cloud | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        static_dir = env.get("PA_STATIC_DIR")
        lock_file = env.get("PA_LOCK_FILE")
        speech_dir = env.get("PA_SPEECH_DIR")
        cloud = [env.get(f"PA_CLOUD_{name}", "") for name in ("URL", "MODEL", "KEY")]
        return cls(
            data_dir=Path(env.get("PA_DATA_DIR") or "/data"),
            environment=env.get("PA_ENVIRONMENT") or "development",
            password_hash=env.get("PA_PASSWORD_HASH", ""),
            host=env.get("UVICORN_HOST") or cls.host,
            static_dir=Path(static_dir) if static_dir else None,
            lock_file=Path(lock_file) if lock_file else None,
            speech_dir=Path(speech_dir) if speech_dir else None,
            listener=env.get("PA_LISTENER") or cls.listener,
            commit=env.get("PA_COMMIT") or "unknown",
            model=env.get("PA_MODEL") or cls.model,
            ollama_url=env.get("PA_OLLAMA_URL") or cls.ollama_url,
            cloud=Cloud(*cloud) if any(cloud) else None,
        )
