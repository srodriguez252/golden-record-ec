"""Capa bronze: carga los CSV de cada institución a un esquema común, sin limpiar nada.

Cada institución usa sus propios nombres de columna; aquí solo se renombran
La carga es idempotente por lote: si el lote ya existe, se reemplaza
"""
from __future__ import annotations

from pathlib import Path

import duckdb

from . import config as cfg

# columna de la fuente -> columna común. Las que una fuente no tiene quedan NULL.
MAPEO_COLUMNAS: dict[str, dict[str, str]] = {
    "RC": {"id_registro": "record_id", "cedula": "cedula_raw", "nombres": "nombres_raw",
           "apellidos": "apellidos_raw", "fecha_nacimiento": "fecha_nac_raw", "sexo": "sexo_raw",
           "canton": "canton_raw", "direccion": "direccion_raw", "fecha_registro": "fecha_registro"},
    "MSP": {"id_atencion": "record_id", "identificacion": "cedula_raw",
            "paciente": "nombre_completo_raw", "fec_nac": "fecha_nac_raw", "sexo": "sexo_raw",
            "canton_residencia": "canton_raw", "direccion_domicilio": "direccion_raw",
            "telefono": "telefono_raw", "fecha_atencion": "fecha_registro"},
    "MINEDEC": {"cod_estudiante": "record_id", "cedula_estudiante": "cedula_raw",
                "nombres": "nombres_raw", "apellidos": "apellidos_raw", "fecha_nac": "fecha_nac_raw",
                "genero": "sexo_raw", "canton": "canton_raw", "fecha_matricula": "fecha_registro"},
    "IESS": {"id_afiliacion": "record_id", "cedula_afiliado": "cedula_raw",
             "nombres": "nombres_raw", "apellidos": "apellidos_raw",
             "fecha_nacimiento": "fecha_nac_raw", "sexo": "sexo_raw", "canton": "canton_raw",
             "direccion": "direccion_raw", "telefono": "telefono_raw",
             "fecha_afiliacion": "fecha_registro"},
    "MTDH": {"id_beneficiario": "record_id", "num_identificacion": "cedula_raw",
             "nombres": "nombres_raw", "apellidos": "apellidos_raw",
             "fecha_nacimiento": "fecha_nac_raw", "sexo": "sexo_raw", "canton": "canton_raw",
             "direccion": "direccion_raw", "celular": "telefono_raw",
             "fecha_registro": "fecha_registro"},
}

COLUMNAS_COMUNES = ["record_id", "cedula_raw", "nombres_raw", "apellidos_raw",
                    "nombre_completo_raw", "fecha_nac_raw", "sexo_raw", "canton_raw",
                    "direccion_raw", "telefono_raw", "fecha_registro"]


def crear_tabla(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS bronze.registros (
            lote_id INTEGER, fuente VARCHAR, record_id VARCHAR, cedula_raw VARCHAR,
            nombres_raw VARCHAR, apellidos_raw VARCHAR, nombre_completo_raw VARCHAR,
            fecha_nac_raw VARCHAR, sexo_raw VARCHAR, canton_raw VARCHAR, direccion_raw VARCHAR,
            telefono_raw VARCHAR, fecha_registro DATE, archivo_origen VARCHAR,
            fecha_carga TIMESTAMP)
    """)


def cargar_lote(con: duckdb.DuckDBPyConnection, lote_id: int, raw_dir: Path | None = None) -> int:
    crear_tabla(con)
    con.execute("DELETE FROM bronze.registros WHERE lote_id = ?", [lote_id])
    carpeta = (raw_dir or cfg.RAW_DIR) / f"lote_{lote_id}"
    for fuente, mapeo in MAPEO_COLUMNAS.items():
        archivo = carpeta / f"{fuente}.csv"
        inverso = {comun: origen for origen, comun in mapeo.items()}
        select = ", ".join(
            f'"{inverso[c]}"' if c in inverso else "NULL" for c in COLUMNAS_COMUNES)
        con.execute(f"""
            INSERT INTO bronze.registros
            SELECT {lote_id}, '{fuente}', {select}, '{archivo.name}', current_timestamp
            FROM read_csv('{archivo.as_posix()}', all_varchar = true, header = true)
        """)
    return con.execute("SELECT count(*) FROM bronze.registros WHERE lote_id = ?",
                       [lote_id]).fetchall()[0][0]