"""Ejecuta el proyecto completo desde cero: datos sintéticos, lote 1 y lote 2

Uso:
    python -m golden_record.run_all
"""
from __future__ import annotations

import time

from . import config as cfg
from . import generate, pipeline


def main() -> None:
    t = time.perf_counter()
    # base limpia: la cola, las decisiones y el historial SCD2 se acumulan entre lotes
    for ruta in (cfg.DB_PATH, cfg.DB_PATH.with_name(cfg.DB_PATH.name + ".wal")):
        ruta.unlink(missing_ok=True)
    generate.main()
    for lote in (1, 2):
        pipeline.ejecutar(lote, simular_revision=True)
    print(f"\nProyecto completo en {time.perf_counter() - t:.0f} s. "
          f"Reportes en {cfg.REPORTES_DIR}")


if __name__ == "__main__":
    main()