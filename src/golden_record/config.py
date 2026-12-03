"""Configuración central del proyecto."""
from __future__ import annotations

from pathlib import Path

RUTA_BASE = Path(__file__).resolve().parents[2]
DATA_DIR = RUTA_BASE / "data"

SEMILLA = 42   # misma semilla = mismos datos y mismos resultados en cada ejecución