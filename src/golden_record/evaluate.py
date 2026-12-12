"""Evaluación contra la verdad conocida (data/verdad)

Métricas por pares (estándar en entity resolution): un par de registros es positivo si
pertenecen a la misma persona real.
  precisión = pares enlazados correctamente / pares enlazados
  recall    = pares enlazados correctamente / pares que debían enlazarse
Además: personas resueltas perfectamente, recall por tipo de error inyectado, falsos
positivos por relación (homónimos, gemelos, hermanos) y exactitud del golden record
"""
from __future__ import annotations

import duckdb
import pandas as pd

from . import config as cfg


def _pares(n: pd.Series) -> int:
    return int((n * (n - 1) // 2).sum())


def metricas_pares(clusters: pd.DataFrame, verdad: pd.DataFrame) -> dict:
    m = clusters.merge(verdad[["record_id", "person_id"]], on="record_id")
    tp = _pares(m.groupby(["cluster_id", "person_id"]).size())
    predichos = _pares(m.groupby("cluster_id").size())
    reales = _pares(m.groupby("person_id").size())
    precision = tp / predichos if predichos else 1.0
    recall = tp / reales if reales else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    # persona resuelta perfectamente: todos sus registros en un cluster que solo es suyo
    por_persona = m.groupby("person_id").cluster_id.nunique()
    pureza_cluster = m.groupby("cluster_id").person_id.nunique()
    puros = set(pureza_cluster[pureza_cluster == 1].index)
    clus_unico = m[m.person_id.isin(por_persona[por_persona == 1].index)]
    perfectas = clus_unico.groupby("person_id").cluster_id.first().isin(puros).sum()
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
            "pares_reales": reales, "pares_predichos": predichos, "verdaderos_positivos": tp,
            "falsos_positivos": predichos - tp, "falsos_negativos": reales - tp,
            "personas": int(m.person_id.nunique()), "clusters": int(m.cluster_id.nunique()),
            "personas_resueltas_perfectamente": round(perfectas / m.person_id.nunique(), 4)}


def recall_por_error(con: duckdb.DuckDBPyConnection, clusters: pd.DataFrame,
                     verdad: pd.DataFrame) -> pd.DataFrame:
    con.register("cl_eval", clusters)
    con.register("verdad_eval", verdad)
    df = con.execute("""
        WITH pares AS (
            SELECT a.record_id AS l, b.record_id AS r,
                   list_distinct(list_concat(string_split(a.errores, ';'),
                                             string_split(b.errores, ';'))) AS errores
            FROM verdad_eval a JOIN verdad_eval b
              ON a.person_id = b.person_id AND a.record_id < b.record_id
        ),
        marcados AS (
            SELECT unnest(CASE WHEN len(list_filter(errores, lambda e: e <> '')) = 0
                               THEN ['sin_error'] ELSE list_filter(errores, lambda e: e <> '')
                          END) AS error,
                   (cl.cluster_id = cr.cluster_id) AS enlazado
            FROM pares p
            JOIN cl_eval cl ON cl.record_id = p.l
            JOIN cl_eval cr ON cr.record_id = p.r
        )
        SELECT error, count(*) AS pares, round(avg(enlazado::INT), 4) AS recall
        FROM marcados GROUP BY error ORDER BY recall
    """).df()
    con.unregister("cl_eval")
    con.unregister("verdad_eval")
    return df


def falsos_positivos_por_relacion(con: duckdb.DuckDBPyConnection, clusters: pd.DataFrame,
                                  verdad: pd.DataFrame, personas: pd.DataFrame) -> pd.DataFrame:
    con.register("cl_eval", clusters)
    con.register("verdad_eval", verdad[["record_id", "person_id"]])
    con.register("personas_eval", personas[["person_id", "tipo"]])
    df = con.execute("""
        WITH r AS (SELECT c.*, v.person_id FROM cl_eval c JOIN verdad_eval v USING (record_id)),
        fp AS (
            SELECT DISTINCT a.person_id AS pa, b.person_id AS pb
            FROM r a JOIN r b ON a.cluster_id = b.cluster_id AND a.person_id < b.person_id
        )
        SELECT CASE
                 WHEN ea.tipo = 'gemelo_de:' || pb OR eb.tipo = 'gemelo_de:' || pa THEN 'gemelos'
                 WHEN ea.tipo = 'homonimo_de:' || pb OR eb.tipo = 'homonimo_de:' || pa THEN 'homónimos'
                 WHEN ea.tipo = 'hermano_de:' || pb OR eb.tipo = 'hermano_de:' || pa THEN 'hermanos'
                 ELSE 'sin relación directa' END AS relacion,
               count(*) AS pares_de_personas_fusionadas
        FROM fp
        JOIN personas_eval ea ON ea.person_id = fp.pa
        JOIN personas_eval eb ON eb.person_id = fp.pb
        GROUP BY ALL ORDER BY 2 DESC
    """).df()
    for t in ("cl_eval", "verdad_eval", "personas_eval"):
        con.unregister(t)
    return df


def exactitud_golden(con: duckdb.DuckDBPyConnection, verdad: pd.DataFrame,
                     personas: pd.DataFrame) -> dict:
    """Compara cada golden vigente con la persona mayoritaria de su cluster."""
    con.register("verdad_eval", verdad[["record_id", "person_id"]])
    con.register("personas_eval", personas[["person_id", "cedula", "nombre1", "nombre2",
                                            "apellido1", "apellido2", "fecha_nacimiento"]])
    fila = con.execute("""
        WITH mayoritaria AS (
            SELECT golden_id, arg_max(person_id, n) AS person_id
            FROM (SELECT x.golden_id, v.person_id, count(*) AS n
                  FROM gold.xref_registro_golden x JOIN verdad_eval v USING (record_id)
                  GROUP BY ALL)
            GROUP BY golden_id
        ),
        comp AS (
            SELECT d.golden_id,
                   d.cedula = p.cedula AS ok_cedula,
                   array_to_string(list_sort(tokens_nombre(limpiar_texto(
                       concat_ws(' ', d.apellidos, d.nombres)))), ' ')
                   = array_to_string(list_sort(tokens_nombre(limpiar_texto(
                       concat_ws(' ', p.apellido1, p.apellido2, p.nombre1, p.nombre2)))), ' ')
                       AS ok_nombre,
                   d.fecha_nacimiento = p.fecha_nacimiento AS ok_fecha
            FROM gold.dim_ciudadano d
            JOIN mayoritaria m USING (golden_id)
            JOIN personas_eval p USING (person_id)
            WHERE d.es_actual AND d.estado = 'ACTIVO'
        )
        SELECT count(*) AS golden_evaluados,
               count(*) FILTER (WHERE ok_cedula IS NULL) AS golden_sin_cedula_en_fuentes,
               round(avg(coalesce(ok_cedula, false)::INT), 4) AS cedula_correcta,
               round(avg(ok_cedula::INT), 4) AS cedula_correcta_si_hay,
               round(avg(ok_nombre::INT), 4) AS nombre_correcto,
               round(avg(ok_fecha::INT), 4) AS fecha_correcta,
               round(avg((coalesce(ok_cedula, false) AND ok_nombre AND ok_fecha)::INT), 4)
                   AS registro_completo_correcto
        FROM comp
    """).df().iloc[0].to_dict()
    con.unregister("verdad_eval")
    con.unregister("personas_eval")
    return {k: (int(v) if k.startswith("golden_") else float(v)) for k, v in fila.items()}


def cargar_verdad(lote_id: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    verdad = pd.read_parquet(cfg.VERDAD_DIR / "registros.parquet")
    personas = pd.read_parquet(cfg.VERDAD_DIR / "personas.parquet")
    return verdad[verdad.lote_id <= lote_id].copy(), personas