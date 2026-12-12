"""Golden record: supervivencia de atributos, IDs estables entre lotes y SCD Tipo 2

1. Supervivencia (por cluster)
   - Identidad (cédula, nombres, fecha, sexo): voto por frecuencia; desempata la prioridad
     de la fuente (Registro Civil primero). El voto absorbe los registros con nombres
     invertidos o fechas mal digitadas, que suelen ser minoría.
   - Contacto (cantón, dirección, teléfono): el dato más reciente no nulo.
2. golden_id estable
   - Cada cluster nuevo hereda el golden_id que ya tenían sus registros en el lote anterior.
   - Fusión: si un cluster junta registros de varios golden_id, se queda el que aporta más
     registros; los demás se cierran con estado FUSIONADO y apuntan al sobreviviente.
   - División: si un golden_id anterior queda repartido, lo conserva el cluster que se lleva
     más registros; el resto recibe golden_id nuevo.
3. SCD Tipo 2 en gold.dim_ciudadano
   - Atributos tipo 2 (versionan): cédula, nombres, apellidos, fecha, sexo, cantón,
     dirección, teléfono. Su hash decide si hay versión nueva.
   - Atributos tipo 1 (se sobrescriben en la versión vigente): n_registros, fuentes, confianza
"""
from __future__ import annotations

from datetime import date, timedelta

import duckdb
import pandas as pd

from . import config as cfg

FIN_VIGENCIA = date(9999, 12, 31)

SQL_SUPERVIVENCIA = """
CREATE OR REPLACE TEMP TABLE stg_golden AS
WITH r AS (
    SELECT c.cluster_id, s.*, p.prioridad
    FROM silver.registros s
    JOIN clusters_df c USING (record_id)
    JOIN prioridad_df p USING (fuente)
),
ced AS (
    SELECT cluster_id, cedula FROM (
        SELECT cluster_id, cedula, count(*) AS n, min(prioridad) AS pr
        FROM r WHERE cedula_valida GROUP BY ALL)
    QUALIFY row_number() OVER (PARTITION BY cluster_id ORDER BY n DESC, pr, cedula) = 1
),
frec_token AS (
    -- frecuencia de cada token en todo el padrón: un typo crea tokens rarísimos
    SELECT t, count(*) AS f FROM (SELECT unnest(nombre_tokens) AS t FROM silver.registros)
    GROUP BY t
),
variantes AS (
    SELECT cluster_id, nombre_ordenado, count(*) AS n, bool_or(fuente = 'RC') AS de_rc,
           max(len(nombre_tokens)) AS n_tokens, min(prioridad) AS pr,
           any_value(nombre_tokens) AS tokens
    FROM r WHERE nombre_ordenado IS NOT NULL GROUP BY cluster_id, nombre_ordenado
),
variantes_frec AS (
    SELECT v.cluster_id, v.nombre_ordenado, min(f.f) AS frec_token_mas_raro
    FROM (SELECT cluster_id, nombre_ordenado, unnest(tokens) AS t FROM variantes) v
    JOIN frec_token f USING (t)
    GROUP BY ALL
),
nom_var AS (
    -- Se vota sobre el nombre con tokens ordenados: un registro con nombres y apellidos
    -- invertidos vota por la misma variante. Desempatan: Registro Civil, la variante más
    -- completa (perder un segundo nombre es más común que inventarlo) y la variante sin
    -- tokens raros (probable typo).
    SELECT cluster_id, nombre_ordenado
    FROM variantes JOIN variantes_frec USING (cluster_id, nombre_ordenado)
    QUALIFY row_number() OVER (PARTITION BY cluster_id
                               ORDER BY n DESC, de_rc DESC, n_tokens DESC,
                                        frec_token_mas_raro DESC, pr, nombre_ordenado) = 1
),
nom AS (
    -- dentro de la variante ganadora, el orden nombres/apellidos lo pone la mejor fuente
    SELECT cluster_id, rep.nombres AS nombres, rep.apellidos AS apellidos FROM (
        SELECT r.cluster_id,
               arg_min({'nombres': r.nombres, 'apellidos': r.apellidos},
                       r.prioridad * 1e6 + hash(r.record_id) % 1000000) AS rep
        FROM r JOIN nom_var USING (cluster_id, nombre_ordenado)
        GROUP BY r.cluster_id)
),
fec AS (
    SELECT cluster_id, fecha_nacimiento FROM (
        SELECT cluster_id, fecha_nacimiento, count(*) AS n, min(prioridad) AS pr
        FROM r WHERE fecha_nacimiento IS NOT NULL GROUP BY ALL)
    QUALIFY row_number() OVER (PARTITION BY cluster_id ORDER BY n DESC, pr, fecha_nacimiento) = 1
),
sex AS (
    SELECT cluster_id, sexo FROM (
        SELECT cluster_id, sexo, count(*) AS n, min(prioridad) AS pr
        FROM r WHERE sexo IS NOT NULL GROUP BY ALL)
    QUALIFY row_number() OVER (PARTITION BY cluster_id ORDER BY n DESC, pr, sexo) = 1
),
contacto AS (
    SELECT cluster_id,
           arg_max(canton, fecha_registro)    FILTER (WHERE canton IS NOT NULL)    AS canton,
           arg_max(direccion, fecha_registro) FILTER (WHERE direccion IS NOT NULL) AS direccion,
           arg_max(telefono, fecha_registro)  FILTER (WHERE telefono IS NOT NULL)  AS telefono,
           count(*)                                                              AS n_registros,
           string_agg(DISTINCT fuente, ',' ORDER BY fuente)                      AS fuentes,
           bool_or(fuente = 'RC' AND cedula_valida)                              AS tiene_rc
    FROM r GROUP BY cluster_id
)
SELECT
    k.cluster_id, ced.cedula, nom.nombres, nom.apellidos, fec.fecha_nacimiento, sex.sexo,
    k.canton, k.direccion, k.telefono, k.n_registros, k.fuentes,
    CASE WHEN k.tiene_rc THEN 'ALTA' WHEN ced.cedula IS NOT NULL THEN 'MEDIA' ELSE 'BAJA' END
        AS confianza,
    md5(concat_ws('|', ced.cedula, nom.nombres, nom.apellidos, fec.fecha_nacimiento, sex.sexo,
                  k.canton, k.direccion, k.telefono)) AS hash_diff
FROM contacto k
LEFT JOIN ced USING (cluster_id)
LEFT JOIN nom USING (cluster_id)
LEFT JOIN fec USING (cluster_id)
LEFT JOIN sex USING (cluster_id)
"""

DDL = """
CREATE SEQUENCE IF NOT EXISTS gold.seq_golden_sk START 1;
CREATE TABLE IF NOT EXISTS gold.dim_ciudadano (
    golden_sk BIGINT PRIMARY KEY DEFAULT nextval('gold.seq_golden_sk'),
    golden_id VARCHAR NOT NULL,
    cedula VARCHAR, nombres VARCHAR, apellidos VARCHAR, fecha_nacimiento DATE, sexo VARCHAR,
    canton VARCHAR, direccion VARCHAR, telefono VARCHAR,
    n_registros INTEGER, fuentes VARCHAR, confianza VARCHAR,
    hash_diff VARCHAR,
    estado VARCHAR,            -- ACTIVO | FUSIONADO
    fusionado_en VARCHAR,      -- golden_id sobreviviente cuando estado = FUSIONADO
    lote_id INTEGER,
    fecha_inicio DATE, fecha_fin DATE, es_actual BOOLEAN);
CREATE TABLE IF NOT EXISTS gold.xref_registro_golden (
    record_id VARCHAR PRIMARY KEY, golden_id VARCHAR, lote_id INTEGER);
CREATE TABLE IF NOT EXISTS gold.xref_historial (
    lote_id INTEGER, record_id VARCHAR, golden_id VARCHAR);
CREATE TABLE IF NOT EXISTS gold.eventos_golden (
    lote_id INTEGER, golden_id VARCHAR, evento VARCHAR, detalle VARCHAR);
"""


def asignar_golden_ids(clusters: pd.DataFrame, xref_previo: pd.DataFrame,
                       siguiente_numero: int) -> tuple[dict, list[dict], int]:
    """Devuelve {cluster_id: golden_id}, eventos y el próximo número libre."""
    m = clusters.merge(xref_previo, on="record_id", how="left")
    votos = (m.dropna(subset=["golden_id"])
              .groupby(["cluster_id", "golden_id"]).size().reset_index(name="n")
              .sort_values(["n", "golden_id"], ascending=[False, True]))
    asignado: dict[str, str] = {}
    usados: set[str] = set()
    for c, g in zip(votos.cluster_id, votos.golden_id):   # greedy por mayor solapamiento
        if c not in asignado and g not in usados:
            asignado[c] = g
            usados.add(g)

    # golden_id anteriores presentes en cada cluster (se calcula una vez, no por cluster)
    previos_por_cluster = m.dropna(subset=["golden_id"]).groupby("cluster_id")["golden_id"].agg(set)
    eventos: list[dict] = []
    for c in clusters.cluster_id.unique():
        if c in asignado:
            continue
        asignado[c] = f"GR-{siguiente_numero:07d}"
        siguiente_numero += 1
        previos = previos_por_cluster.get(c, set())
        eventos.append({"golden_id": asignado[c],
                        "evento": "DIVIDIDO" if previos else "NUEVO",
                        "detalle": f"separado de {sorted(previos)}" if previos else None})

    # golden_id anteriores que ya no sobreviven: se fusionaron en otro
    for g in sorted(set(xref_previo.golden_id) - usados):
        destino = m.loc[m.golden_id == g, "cluster_id"].map(asignado).mode()
        eventos.append({"golden_id": g, "evento": "FUSIONADO",
                        "detalle": destino.iloc[0] if len(destino) else None})
    return asignado, eventos, siguiente_numero


def actualizar(con: duckdb.DuckDBPyConnection, clusters: pd.DataFrame, lote_id: int,
               fecha_proceso: date) -> dict:
    con.execute(DDL)
    con.register("clusters_df", clusters)
    con.register("prioridad_df", pd.DataFrame(
        list(cfg.PRIORIDAD_FUENTE.items()), columns=["fuente", "prioridad"]))
    con.execute(SQL_SUPERVIVENCIA)

    xref_previo = con.execute("SELECT record_id, golden_id FROM gold.xref_registro_golden").df()
    max_num = con.execute(
        "SELECT coalesce(max(CAST(substr(golden_id, 4) AS INTEGER)), 0) "
        "FROM gold.dim_ciudadano").fetchall()[0][0]
    asignado, eventos, _ = asignar_golden_ids(clusters, xref_previo, max_num + 1)

    con.register("asignacion_df", pd.DataFrame(
        list(asignado.items()), columns=["cluster_id", "golden_id"]))
    con.execute("""
        CREATE OR REPLACE TEMP TABLE stg AS
        SELECT a.golden_id, s.* EXCLUDE (cluster_id)
        FROM stg_golden s JOIN asignacion_df a USING (cluster_id)
    """)
    fin_anterior = fecha_proceso - timedelta(days=1)

    # Cambios tipo 2 detectados ANTES de tocar la dimensión (para los eventos)
    actualizados = [r[0] for r in con.execute("""
        SELECT s.golden_id FROM stg s JOIN gold.dim_ciudadano d
          ON d.golden_id = s.golden_id AND d.es_actual AND d.estado = 'ACTIVO'
        WHERE d.hash_diff <> s.hash_diff
    """).fetchall()]

    # 1) Tipo 1: metadatos en la versión vigente sin cambios de atributos
    con.execute("""
        UPDATE gold.dim_ciudadano d
        SET n_registros = s.n_registros, fuentes = s.fuentes, confianza = s.confianza
        FROM stg s
        WHERE d.golden_id = s.golden_id AND d.es_actual AND d.hash_diff = s.hash_diff
    """)
    # 2) Tipo 2: cerrar versiones con atributos cambiados
    con.execute("""
        UPDATE gold.dim_ciudadano d SET fecha_fin = ?, es_actual = false
        FROM stg s
        WHERE d.golden_id = s.golden_id AND d.es_actual AND d.hash_diff <> s.hash_diff
    """, [fin_anterior])
    # 3) Insertar versiones nuevas (golden_id nuevos o cambiados)
    con.execute("""
        INSERT INTO gold.dim_ciudadano (golden_id, cedula, nombres, apellidos,
            fecha_nacimiento, sexo, canton, direccion, telefono, n_registros, fuentes,
            confianza, hash_diff, estado, fusionado_en, lote_id, fecha_inicio, fecha_fin,
            es_actual)
        SELECT s.golden_id, s.cedula, s.nombres, s.apellidos, s.fecha_nacimiento, s.sexo,
               s.canton, s.direccion, s.telefono, s.n_registros, s.fuentes, s.confianza,
               s.hash_diff, 'ACTIVO', NULL, ?, ?, ?, true
        FROM stg s
        WHERE NOT EXISTS (SELECT 1 FROM gold.dim_ciudadano d
                          WHERE d.golden_id = s.golden_id AND d.es_actual)
    """, [lote_id, fecha_proceso, FIN_VIGENCIA])
    # 4) Fusionados: cerrar y dejar una versión final que apunta al sobreviviente
    fusionados = pd.DataFrame([e for e in eventos if e["evento"] == "FUSIONADO"],
                              columns=["golden_id", "evento", "detalle"])
    if not fusionados.empty:
        con.register("fusionados_df", fusionados)
        con.execute("""
            CREATE OR REPLACE TEMP TABLE cierre AS
            SELECT d.* FROM gold.dim_ciudadano d JOIN fusionados_df f USING (golden_id)
            WHERE d.es_actual AND d.estado = 'ACTIVO'
        """)
        con.execute("""
            UPDATE gold.dim_ciudadano d SET fecha_fin = ?, es_actual = false
            FROM cierre c WHERE d.golden_sk = c.golden_sk
        """, [fin_anterior])
        con.execute("""
            INSERT INTO gold.dim_ciudadano (golden_id, cedula, nombres, apellidos,
                fecha_nacimiento, sexo, canton, direccion, telefono, n_registros, fuentes,
                confianza, hash_diff, estado, fusionado_en, lote_id, fecha_inicio, fecha_fin,
                es_actual)
            SELECT c.golden_id, c.cedula, c.nombres, c.apellidos, c.fecha_nacimiento, c.sexo,
                   c.canton, c.direccion, c.telefono, 0, c.fuentes, c.confianza, c.hash_diff,
                   'FUSIONADO', f.detalle, ?, ?, ?, true
            FROM cierre c JOIN fusionados_df f USING (golden_id)
        """, [lote_id, fecha_proceso, FIN_VIGENCIA])
        con.unregister("fusionados_df")

    # 5) Referencia cruzada registro -> golden_id (vigente + historial)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE xref_nuevo AS
        SELECT c.record_id, a.golden_id FROM clusters_df c JOIN asignacion_df a USING (cluster_id)
    """)
    con.execute("DELETE FROM gold.xref_registro_golden")
    con.execute(f"INSERT INTO gold.xref_registro_golden SELECT record_id, golden_id, {lote_id} "
                "FROM xref_nuevo")
    con.execute("DELETE FROM gold.xref_historial WHERE lote_id = ?", [lote_id])
    con.execute(f"INSERT INTO gold.xref_historial SELECT {lote_id}, record_id, golden_id "
                "FROM xref_nuevo")

    eventos += [{"golden_id": g, "evento": "ACTUALIZADO", "detalle": None} for g in actualizados]
    con.register("eventos_df", pd.DataFrame(eventos, columns=["golden_id", "evento", "detalle"]))
    con.execute("DELETE FROM gold.eventos_golden WHERE lote_id = ?", [lote_id])
    con.execute(f"INSERT INTO gold.eventos_golden SELECT {lote_id}, golden_id, evento, detalle "
                "FROM eventos_df")
    for t in ("clusters_df", "prioridad_df", "asignacion_df", "eventos_df"):
        con.unregister(t)

    resumen = pd.DataFrame(eventos, columns=["golden_id", "evento", "detalle"])
    return {"golden_activos": con.execute(
                "SELECT count(*) FROM gold.dim_ciudadano WHERE es_actual AND estado = 'ACTIVO'"
            ).fetchall()[0][0],
            **resumen.evento.value_counts().to_dict()}