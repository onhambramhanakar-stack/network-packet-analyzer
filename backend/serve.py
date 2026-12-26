from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def env_flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off"}


def main() -> None:
    # Normalize imports so this launcher works from the repo root or backend/.
    os.chdir(PROJECT_ROOT)
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))

    uvicorn.run(
        "backend.app:app",
        host=os.getenv("PACKET_ANALYSER_HOST", "127.0.0.1"),
        port=int(os.getenv("PACKET_ANALYSER_PORT", "8000")),
        reload=env_flag("PACKET_ANALYSER_RELOAD", True),
    )


if __name__ == "__main__":
    main()
