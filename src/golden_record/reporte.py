"""Convierte el informe de un lote en un reporte Markdown legible"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

NOMBRES_ETAPA = {
    "1_solo_deterministas": "Solo reglas deterministas",
    "2a_splink_sin_restriccion": "Deterministas + Splink, sin restricción cannot-link",
    "2_deterministas_mas_splink": "Deterministas + Splink + restricción cannot-link",
    "3_con_revision_manual": "Con revisión manual de la cola",
}


def _tabla(filas: list[dict]) -> str:
    return pd.DataFrame(filas).to_markdown(index=False) if filas else "_(sin datos)_"


def escribir_markdown(inf: dict, ruta: Path) -> None:
    etapas = [{"etapa": NOMBRES_ETAPA[k], "precisión": m["precision"], "recall": m["recall"],
               "F1": m["f1"], "falsos +": m["falsos_positivos"], "falsos −": m["falsos_negativos"],
               "personas resueltas 100%": m["personas_resueltas_perfectamente"]}
              for k, m in inf["metricas"].items()]
    final = inf["metricas"]["3_con_revision_manual"]
    g = inf["exactitud_golden"]
    cola = inf["cola_revision"]
    texto = f"""# Métricas — lote {inf['lote_id']}

Registros acumulados: **{inf['silver']['registros']:,}** · personas reales: **{final['personas']:,}** ·
clusters: **{final['clusters']:,}** · pares reales a enlazar: **{final['pares_reales']:,}**

## Precisión y recall por etapa (pares de registros)

{_tabla(etapas)}

## Barrido del umbral de auto-match de Splink (con restricción, sin revisión manual)

{_tabla(inf['barrido_umbral'])}

## Recall por tipo de error inyectado

Un par cuenta para un tipo de error si alguno de sus dos registros lo tiene.

{_tabla(inf['recall_por_error'])}

## Falsos positivos: ¿a quién fusionó por error?

{_tabla(inf['falsos_positivos_por_relacion'])}

## Cola de revisión manual

Pares pendientes: **{cola['pares_pendientes']:,}** · por motivo: {cola['por_motivo']} · decisiones: {cola.get('decisiones', 'sin resolver')} ·
escalados a corrección de cédula (el revisor dijo "misma persona" pero las cédulas ancla difieren): **{cola.get('escalados_correccion_cedula', 0)}**

## Exactitud del golden record

{_tabla([g])}

## Movimientos del golden record en este lote

{_tabla([inf['golden']])}
"""
    ruta.write_text(texto, encoding="utf-8")