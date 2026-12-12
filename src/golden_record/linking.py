"""Une reglas deterministas, Splink y decisiones de revisión en un grafo y lo agrupa

Aristas:
  DETERMINISTA  -> reglas de silver.pares_deterministas
  SPLINK_AUTO   -> match_probability >= UMBRAL_AUTO_MATCH
  REVISION      -> pares que un revisor marcó como MISMA_PERSONA (persisten entre lotes)
Los pares que un revisor marcó como DISTINTA se eliminan del grafo.

Clustering: componentes conexas (union-find) con una restricción cannot-link.
La transitividad es el punto débil de las componentes conexas: un registro sin cédula que se
parece a dos gemelos (mismos apellidos, fecha y dirección) los une a ambos. Para evitarlo,
cada registro puede tener una "cédula ancla" (válida y del Registro Civil, o repetida en 2+
registros) y nunca se unen dos componentes con anclas distintas. Esas aristas bloqueadas van
a la cola de revisión. La restricción también aplica a las decisiones humanas: si un
revisor afirma que dos cédulas ancla distintas son la misma persona, el caso no se fusiona
sino que se escala a corrección de cédula (en un registro real eso lo resuelve el Registro
Civil, no el equipo de datos). Así un error humano no puede fusionar a dos gemelos
"""
from __future__ import annotations

import duckdb
import pandas as pd

from . import config as cfg

SQL_DECISIONES = """
CREATE TABLE IF NOT EXISTS gold.decisiones_revision (
    record_id_l VARCHAR, record_id_r VARCHAR,
    decision VARCHAR CHECK (decision IN ('MISMA_PERSONA', 'DISTINTA')),
    revisor VARCHAR, lote_id INTEGER, fecha_decision TIMESTAMP,
    PRIMARY KEY (record_id_l, record_id_r))
"""


class UnionFind:
    """Union-find con conjuntos de cédulas ancla por componente."""

    def __init__(self, elementos, anclas: dict[str, str | None]):
        self.padre = {e: e for e in elementos}
        self.anclas = {e: ({anclas[e]} if anclas.get(e) else set()) for e in elementos}

    def buscar(self, x):
        raiz = x
        while self.padre[raiz] != raiz:
            raiz = self.padre[raiz]
        while self.padre[x] != raiz:  # compresión de caminos
            self.padre[x], x = raiz, self.padre[x]
        return raiz

    def hay_conflicto(self, a, b) -> bool:
        aa, ab = self.anclas[self.buscar(a)], self.anclas[self.buscar(b)]
        return bool(aa) and bool(ab) and aa != ab

    def unir(self, a, b) -> None:
        ra, rb = self.buscar(a), self.buscar(b)
        if ra == rb:
            return
        # la raíz es el record_id menor: el id de cluster es determinista
        if rb < ra:
            ra, rb = rb, ra
        self.padre[rb] = ra
        self.anclas[ra] |= self.anclas.pop(rb)


def agrupar(record_ids: list[str], aristas: pd.DataFrame,
            anclas: dict[str, str | None] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (clusters, aristas bloqueadas por conflicto de cédula ancla)."""
    uf = UnionFind(record_ids, anclas or {})
    bloqueadas = []
    # primero lo más seguro: deterministas, decisiones humanas y luego Splink por score
    orden = {"DETERMINISTA": 0, "REVISION": 1, "SPLINK_AUTO": 2}
    aristas = aristas.assign(_o=aristas["metodo"].map(orden)).sort_values(
        ["_o", "score", "record_id_l", "record_id_r"], ascending=[True, False, True, True])
    for l, r, metodo in zip(aristas.record_id_l, aristas.record_id_r, aristas.metodo):
        if uf.hay_conflicto(l, r):
            bloqueadas.append((l, r, metodo))
            continue
        uf.unir(l, r)
    clusters = pd.DataFrame({"record_id": record_ids,
                             "cluster_id": [uf.buscar(x) for x in record_ids]})
    return clusters, pd.DataFrame(bloqueadas, columns=["record_id_l", "record_id_r", "metodo"])


def construir_aristas(con: duckdb.DuckDBPyConnection,
                      umbral_auto: float = cfg.UMBRAL_AUTO_MATCH,
                      incluir_splink: bool = True,
                      incluir_revision: bool = True) -> pd.DataFrame:
    con.execute(SQL_DECISIONES)
    return con.execute(f"""
        WITH base AS (
            SELECT record_id_l, record_id_r, 'DETERMINISTA' AS metodo, 1 AS orden,
                   1.0 AS score
            FROM silver.pares_deterministas
            UNION ALL
            SELECT record_id_l, record_id_r, 'SPLINK_AUTO', 2, match_probability
            FROM silver.predicciones_splink
            WHERE {str(incluir_splink).lower()} AND match_probability >= {umbral_auto}
            UNION ALL
            SELECT record_id_l, record_id_r, 'REVISION', 3, 1.0
            FROM gold.decisiones_revision
            WHERE {str(incluir_revision).lower()} AND decision = 'MISMA_PERSONA'
        )
        SELECT b.record_id_l, b.record_id_r, arg_min(b.metodo, b.orden) AS metodo,
               max(b.score) AS score
        FROM base b
        ANTI JOIN gold.decisiones_revision d
          ON d.record_id_l = b.record_id_l AND d.record_id_r = b.record_id_r
          AND d.decision = 'DISTINTA' AND {str(incluir_revision).lower()}
        GROUP BY ALL
    """).df()


SQL_ANCLAS = """
SELECT record_id,
       CASE WHEN cedula_valida
             AND (fuente = 'RC' OR count(*) OVER (PARTITION BY cedula) >= 2)
            THEN cedula END AS ancla
FROM silver.registros
ORDER BY record_id
"""


def clusters(con: duckdb.DuckDBPyConnection, usar_restriccion: bool = True,
             **kwargs) -> tuple[pd.DataFrame, pd.DataFrame]:
    filas = con.execute(SQL_ANCLAS).fetchall()
    ids = [r[0] for r in filas]
    anclas = {r[0]: r[1] for r in filas} if usar_restriccion else {}
    return agrupar(ids, construir_aristas(con, **kwargs), anclas)


def construir_cola_revision(con: duckdb.DuckDBPyConnection, lote_id: int,
                            clusters_auto: pd.DataFrame,
                            bloqueadas: pd.DataFrame) -> pd.DataFrame:
    """Pares dudosos no decididos: franja de probabilidad intermedia o aristas bloqueadas
    por conflicto de cédulas ancla (típico de gemelos y homónimos)."""
    con.register("clusters_auto", clusters_auto)
    con.register("bloqueadas_df", bloqueadas[["record_id_l", "record_id_r"]])
    cola = con.execute(f"""
        SELECT
            {lote_id} AS lote_id, p.record_id_l, p.record_id_r,
            round(p.match_probability, 4) AS match_probability,
            round(p.match_weight, 2) AS match_weight,
            l.fuente AS fuente_l, r.fuente AS fuente_r,
            l.cedula_raw AS cedula_l, r.cedula_raw AS cedula_r,
            l.nombre_original AS nombre_l, r.nombre_original AS nombre_r,
            l.fecha_nacimiento AS fecha_nac_l, r.fecha_nacimiento AS fecha_nac_r,
            l.canton AS canton_l, r.canton AS canton_r,
            concat_ws(', ',
                CASE p.gamma_cedula WHEN 2 THEN 'cédula igual' WHEN 1 THEN 'cédula a 1 cambio'
                     WHEN 0 THEN 'cédula distinta' ELSE 'cédula faltante' END,
                CASE WHEN p.gamma_nombre >= 4 THEN 'nombre igual o casi'
                     WHEN p.gamma_nombre >= 2 THEN 'nombre parecido'
                     WHEN p.gamma_nombre = 1 THEN 'comparten 2 tokens'
                     WHEN p.gamma_nombre = 0 THEN 'nombre distinto' ELSE 'nombre faltante' END,
                CASE p.gamma_fecha_nacimiento WHEN 3 THEN 'fecha igual'
                     WHEN 2 THEN 'día/mes invertidos' WHEN 1 THEN 'un año de diferencia'
                     ELSE 'fecha distinta' END
            ) AS evidencia,
            CASE WHEN b.record_id_l IS NOT NULL THEN 'conflicto de cédulas ancla'
                 ELSE 'probabilidad en franja dudosa' END AS motivo,
            'PENDIENTE' AS estado
        FROM silver.predicciones_splink p
        JOIN silver.registros l ON l.record_id = p.record_id_l
        JOIN silver.registros r ON r.record_id = p.record_id_r
        JOIN clusters_auto cl ON cl.record_id = p.record_id_l
        JOIN clusters_auto cr ON cr.record_id = p.record_id_r
        LEFT JOIN bloqueadas_df b
          ON b.record_id_l = p.record_id_l AND b.record_id_r = p.record_id_r
        WHERE ((p.match_probability >= {cfg.UMBRAL_REVISION}
                AND p.match_probability < {cfg.UMBRAL_AUTO_MATCH})
               OR b.record_id_l IS NOT NULL)
          AND cl.cluster_id <> cr.cluster_id
          AND NOT EXISTS (SELECT 1 FROM gold.decisiones_revision d
                          WHERE d.record_id_l = p.record_id_l AND d.record_id_r = p.record_id_r)
        ORDER BY p.match_probability DESC, p.record_id_l, p.record_id_r
    """).df()
    con.register("cola_df", cola)
    con.execute("CREATE TABLE IF NOT EXISTS gold.cola_revision AS SELECT * FROM cola_df LIMIT 0")
    con.execute("DELETE FROM gold.cola_revision WHERE lote_id = ?", [lote_id])
    con.execute("INSERT INTO gold.cola_revision SELECT * FROM cola_df")
    con.unregister("cola_df")
    con.unregister("clusters_auto")
    con.unregister("bloqueadas_df")
    return cola