"""Conexión a DuckDB, esquemas de la arquitectura medallion y funciones auxiliares"""
from __future__ import annotations
from pathlib import Path

import duckdb

from . import cedula as ced
from . import config as cfg

ESQUEMAS = ("bronze", "silver", "gold")


def conectar(ruta: Path | None = None) -> duckdb.DuckDBPyConnection:
    ruta = ruta or cfg.DB_PATH   # se lee al llamar, así los tests pueden cambiar cfg.DB_PATH
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ruta))
    con.execute("SET enable_progress_bar = false")
    for esquema in ESQUEMAS:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {esquema}")
    con.create_function("es_cedula_valida", ced.es_valida, ["VARCHAR"], "BOOLEAN")
    # Texto en mayúsculas, sin tildes, solo letras y espacios simples
    con.execute("""
        CREATE OR REPLACE MACRO limpiar_texto(x) AS
            nullif(trim(regexp_replace(
                regexp_replace(upper(strip_accents(coalesce(x, ''))), '[^A-Z ]', ' ', 'g'),
                '\\s+', ' ', 'g')), '')
    """)
    # Direcciones: conserva números y guiones (N24-15, 1271)
    con.execute("""
        CREATE OR REPLACE MACRO limpiar_direccion(x) AS
            nullif(trim(regexp_replace(
                regexp_replace(upper(strip_accents(coalesce(x, ''))), '[^A-Z0-9 -]', ' ', 'g'),
                '\\s+', ' ', 'g')), '')
    """)
    # Partículas de apellidos compuestos (DE LA TORRE, DEL POZO) que no aportan al match
    con.execute("""
        CREATE OR REPLACE MACRO tokens_nombre(x) AS
            list_filter(string_split(coalesce(x, ''), ' '),
                        lambda t: t <> '' AND t NOT IN ('DE', 'DEL', 'LA', 'LAS', 'LOS', 'Y'))
    """)
    return con