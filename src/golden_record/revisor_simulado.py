"""Simula a un revisor humano que resuelve la cola de revisión

En producción esta tabla la llenaría una persona desde una interfaz (o una hoja que se
vuelve a cargar). Aquí se usa la verdad conocida para medir cuánto mejora el resultado
cuando la cola se trabaja, con una tasa de error humano configurable.
Es el ÚNICO lugar del pipeline que lee data/verdad (además de la evaluación de la parte 08)
"""
from __future__ import annotations

import random

import duckdb
import pandas as pd

from . import config as cfg


def resolver_cola(con: duckdb.DuckDBPyConnection, cola: pd.DataFrame, lote_id: int,
                  tasa_error_humano: float = cfg.TASA_ERROR_REVISOR) -> dict:
    if cola.empty:
        return {"MISMA_PERSONA": 0, "DISTINTA": 0}
    verdad = pd.read_parquet(cfg.VERDAD_DIR / "registros.parquet",
                             columns=["record_id", "person_id"])
    persona = dict(zip(verdad.record_id, verdad.person_id))
    rng = random.Random(cfg.SEMILLA + lote_id)
    decisiones = []
    for l, r in zip(cola.record_id_l, cola.record_id_r):
        misma = persona[l] == persona[r]
        if rng.random() < tasa_error_humano:
            misma = not misma
        decisiones.append((l, r, "MISMA_PERSONA" if misma else "DISTINTA"))
    df = pd.DataFrame(decisiones, columns=["record_id_l", "record_id_r", "decision"])
    con.register("decisiones_df", df)
    con.execute(f"""
        INSERT OR REPLACE INTO gold.decisiones_revision
        SELECT record_id_l, record_id_r, decision, 'revisor_simulado', {lote_id},
               current_timestamp
        FROM decisiones_df
    """)
    con.execute(f"UPDATE gold.cola_revision SET estado = 'RESUELTO' WHERE lote_id = {lote_id}")
    con.unregister("decisiones_df")
    return df.decision.value_counts().to_dict()