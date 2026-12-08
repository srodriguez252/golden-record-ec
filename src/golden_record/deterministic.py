"""Reglas deterministas para los casos fáciles.

Solo enlazan cuando la evidencia es inequívoca: misma cédula VÁLIDA (pasa módulo 10) y
además fecha de nacimiento igual o nombre casi idéntico. Una cédula válida igual con
nombre y fecha distintos NO se enlaza aquí: puede ser un error de digitación que cayó en
otra cédula válida, y ese caso lo decide el modelo probabilístico o la revisión manual
"""
from __future__ import annotations

import duckdb

SQL_PARES_DETERMINISTAS = """
CREATE OR REPLACE TABLE silver.pares_deterministas AS
SELECT
    l.record_id AS record_id_l,
    r.record_id AS record_id_r,
    CASE WHEN l.fecha_nacimiento = r.fecha_nacimiento THEN 'D1_cedula_y_fecha'
         ELSE 'D2_cedula_y_nombre' END AS regla
FROM silver.registros l
JOIN silver.registros r
  ON l.cedula = r.cedula
 AND l.record_id < r.record_id
WHERE l.cedula_valida
  AND (l.fecha_nacimiento = r.fecha_nacimiento
       OR jaro_winkler_similarity(l.nombre_ordenado, r.nombre_ordenado) >= 0.92)
"""

def generar_pares(con: duckdb.DuckDBPyConnection) -> dict:
    con.execute(SQL_PARES_DETERMINISTAS)
    return dict(con.execute(
        "SELECT regla, count(*) FROM silver.pares_deterministas GROUP BY regla ORDER BY regla"
    ).fetchall())