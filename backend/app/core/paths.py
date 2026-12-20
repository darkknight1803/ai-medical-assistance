"""Central filesystem paths for local persistence."""

import os
from pathlib import Path


def get_db_path() -> Path:
    """SQLite DB path; AI_MEDICAL_DATA_DIR lets Docker mount a persistent volume."""
    data_dir = os.getenv("AI_MEDICAL_DATA_DIR", "").strip()
    if data_dir:
        path = Path(data_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path / "local_analyses.sqlite3"
    return Path(__file__).resolve().parents[2] / "local_analyses.sqlite3"
