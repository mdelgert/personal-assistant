"""Everything the environment can set. The image and the private env files supply it."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    environment: str = "development"
    password_hash: str = ""
    static_dir: Path | None = None
    commit: str = "unknown"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        static_dir = env.get("PA_STATIC_DIR")
        return cls(
            data_dir=Path(env.get("PA_DATA_DIR") or "/data"),
            environment=env.get("PA_ENVIRONMENT") or "development",
            password_hash=env.get("PA_PASSWORD_HASH", ""),
            static_dir=Path(static_dir) if static_dir else None,
            commit=env.get("PA_COMMIT") or "unknown",
        )
