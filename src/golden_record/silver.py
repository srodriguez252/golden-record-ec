"""Capa silver: estandarización de todos los registros de bronze

Lo que resuelve aquí la normalización (antes de cualquier matching):
  - cédula: quita guiones y espacios, recupera el cero inicial perdido, marca validez módulo 10
  - nombres: mayúsculas, sin tildes, sin partículas (DE, DEL, LA...), y una versión con los
    tokens ordenados alfabéticamente que no depende del orden nombres/apellidos
  - nombre en un solo campo (MSP, convención APELLIDOS NOMBRES): se parte en apellidos y nombres
  - fechas en tres formatos distintos, sexo con cuatro codificaciones, teléfonos con +593
"""
from __future__ import annotations

import duckdb

SQL_SILVER = """
CREATE OR REPLACE TABLE silver.registros AS
WITH limpio AS (
    SELECT
        lote_id, fuente, record_id, fecha_registro,
        regexp_replace(coalesce(cedula_raw, ''), '[^0-9]', '', 'g')          AS ced_digitos,
        tokens_nombre(limpiar_texto(nombres_raw))                             AS tk_nombres_campo,
        tokens_nombre(limpiar_texto(apellidos_raw))                           AS tk_apellidos_campo,
        tokens_nombre(limpiar_texto(nombre_completo_raw))                     AS tk_completo,
        coalesce(
            try_strptime(fecha_nac_raw, '%Y-%m-%d'),
            try_strptime(fecha_nac_raw, '%d/%m/%Y'),
            try_strptime(fecha_nac_raw, '%Y%m%d'))::DATE                      AS fecha_nacimiento,
        CASE upper(left(trim(sexo_raw), 1))
            WHEN 'M' THEN CASE WHEN upper(trim(sexo_raw)) = 'MUJER' THEN 'F' ELSE 'M' END
            WHEN 'H' THEN 'M'
            WHEN 'F' THEN 'F'
        END                                                                    AS sexo,
        limpiar_texto(canton_raw)                                              AS canton,
        limpiar_direccion(direccion_raw)                                       AS direccion,
        regexp_replace(coalesce(telefono_raw, ''), '[^0-9]', '', 'g')         AS tel_digitos,
        -- valores originales para la cola de revisión y la supervivencia
        cedula_raw, coalesce(nombre_completo_raw,
                             concat_ws(' | ', apellidos_raw, nombres_raw))    AS nombre_original,
        nombres_raw, apellidos_raw, nombre_completo_raw, direccion_raw
    FROM bronze.registros
),
partido AS (
    SELECT *,
        -- MSP: APELLIDOS NOMBRES en un solo campo. Con 4+ tokens: 2 apellidos + nombres;
        -- con 3 tokens asumimos 2 apellidos + 1 nombre; con 2, uno y uno.
        CASE WHEN len(tk_completo) > 0 THEN
            CASE WHEN len(tk_completo) >= 3 THEN tk_completo[1:2] ELSE tk_completo[1:1] END
        ELSE tk_apellidos_campo END AS tk_apellidos,
        CASE WHEN len(tk_completo) > 0 THEN
            CASE WHEN len(tk_completo) >= 3 THEN tk_completo[3:] ELSE tk_completo[2:] END
        ELSE tk_nombres_campo END   AS tk_nombres
    FROM limpio
)
SELECT
    record_id, lote_id, fuente, fecha_registro,
    CASE len(ced_digitos)
        WHEN 10 THEN ced_digitos
        WHEN 9 THEN '0' || ced_digitos   -- cero inicial perdido (Excel)
    END                                                         AS cedula,
    coalesce(es_cedula_valida(CASE len(ced_digitos) WHEN 10 THEN ced_digitos
                                   WHEN 9 THEN '0' || ced_digitos END), false) AS cedula_valida,
    nullif(array_to_string(tk_nombres, ' '), '')                AS nombres,
    nullif(array_to_string(tk_apellidos, ' '), '')              AS apellidos,
    tk_nombres[1]                                               AS primer_nombre,
    tk_apellidos[1]                                             AS primer_apellido,
    list_sort(list_concat(tk_apellidos, tk_nombres))            AS nombre_tokens,
    nullif(array_to_string(list_sort(list_concat(tk_apellidos, tk_nombres)), ' '), '')
                                                                AS nombre_ordenado,
    fecha_nacimiento,
    year(fecha_nacimiento)                                      AS anio_nac,
    month(fecha_nacimiento)                                     AS mes_nac,
    day(fecha_nacimiento)                                       AS dia_nac,
    sexo, canton, direccion,
    CASE
        WHEN len(tel_digitos) = 12 AND starts_with(tel_digitos, '593') THEN '0' || tel_digitos[4:]
        WHEN len(tel_digitos) = 10 THEN tel_digitos
    END                                                         AS telefono,
    cedula_raw, nombre_original, nombres_raw, apellidos_raw, direccion_raw
FROM partido
"""


def construir(con: duckdb.DuckDBPyConnection) -> dict:
    con.execute(SQL_SILVER)
    return con.execute("""
        SELECT count(*) AS registros,
               count(*) FILTER (WHERE cedula IS NULL)          AS sin_cedula,
               count(*) FILTER (WHERE NOT cedula_valida)       AS cedula_invalida_o_nula,
               count(*) FILTER (WHERE fecha_nacimiento IS NULL) AS sin_fecha
        FROM silver.registros
    """).df().iloc[0].to_dict()