"""Where things live on disk. Override with environment variables in tests."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    weights_dir: Path
    offline: bool  # never download weights

    @property
    def library_dir(self) -> Path:
        return self.data_dir / "library"

    @property
    def analysis_dir(self) -> Path:
        return self.data_dir / "analysis"

    @property
    def database(self) -> Path:
        return self.data_dir / "rosace.db"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            data_dir=Path(os.environ.get("ROSACE_DATA", PROJECT_ROOT / "data")),
            weights_dir=Path(os.environ.get("ROSACE_WEIGHTS", PROJECT_ROOT / "weights")),
            offline=os.environ.get("ROSACE_OFFLINE") == "1",
        )

    def ensure_dirs(self) -> None:
        """Create the folders, and take over the library of the app's earlier name."""
        for path in (self.library_dir, self.analysis_dir, self.weights_dir):
            path.mkdir(parents=True, exist_ok=True)
        earlier = self.data_dir / "guitar_ai.db"
        if earlier.exists() and not self.database.exists():
            earlier.rename(self.database)
