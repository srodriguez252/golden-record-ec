"""Orquesta un lote: bronze -> silver -> reglas deterministas. Cada parte le agrega una etapa

Uso:
    python -m golden_record.pipeline --lote 1
    python -m golden_record.pipeline --lote 2
"""
from __future__ import annotations

import argparse
import time

from . import bronze, db, deterministic, silver


def _paso(texto: str) -> float:
    print(f"\n> {texto}")
    return time.perf_counter()


def ejecutar(lote_id: int) -> dict:
    con = db.conectar()
    informe: dict = {"lote_id": lote_id}

    t = _paso(f"Bronze: cargando lote {lote_id}")
    informe["bronze_registros_lote"] = bronze.cargar_lote(con, lote_id)
    print(f"  {informe['bronze_registros_lote']:,} registros")

    _paso("Silver: normalizando")
    informe["silver"] = {k: int(v) for k, v in silver.construir(con).items()}
    print(f"  {informe['silver']}")

    _paso("Reglas deterministas")
    informe["deterministas"] = deterministic.generar_pares(con)
    print(f"  {informe['deterministas']}")

    con.close()
    print(f"\nLote {lote_id} listo en {time.perf_counter() - t:.1f} s")
    return informe


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline de golden record de ciudadanos")
    parser.add_argument("--lote", type=int, required=True, choices=[1, 2])
    args = parser.parse_args()
    ejecutar(args.lote)


if __name__ == "__main__":
    main()