"""Record linkage probabilístico con Splink (modelo Fellegi-Sunter) sobre DuckDB

Cada comparación tiene niveles pensados para los errores reales de los registros públicos:
  - cédula: igual / a un cambio de distancia (transposición o un dígito) / distinta
  - nombre: comparado sobre los tokens ORDENADOS, así el orden nombres-apellidos no importa;
    los niveles de intersección de tokens toleran un segundo nombre o apellido faltante
  - fecha: igual / día-mes invertidos / mismo día-mes con un año de diferencia / distinta
  - cantón con ajuste por frecuencia de término (coincidir en "QUITO" pesa menos que en "MERA")
"""
from __future__ import annotations

import logging
from pathlib import Path

import duckdb
import splink.comparison_level_library as cll
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on

from . import config as cfg

logging.getLogger("splink").setLevel(logging.WARNING)

COLUMNAS_MODELO = ["record_id", "cedula", "nombre_ordenado", "nombre_tokens", "primer_nombre",
                   "primer_apellido", "fecha_nacimiento", "anio_nac", "mes_nac", "dia_nac",
                   "sexo", "canton", "direccion", "telefono"]


def configuracion() -> SettingsCreator:
    cedula = cl.CustomComparison(
        output_column_name="cedula",
        comparison_levels=[
            cll.NullLevel("cedula"),
            cll.ExactMatchLevel("cedula"),
            cll.DamerauLevenshteinLevel("cedula", 1),
            cll.ElseLevel(),
        ],
    )
    nombre = cl.CustomComparison(
        output_column_name="nombre",
        comparison_levels=[
            cll.NullLevel("nombre_ordenado"),
            cll.ExactMatchLevel("nombre_ordenado"),
            cll.JaroWinklerLevel("nombre_ordenado", 0.95),
            cll.ArrayIntersectLevel("nombre_tokens", 3),
            cll.JaroWinklerLevel("nombre_ordenado", 0.88),
            cll.ArrayIntersectLevel("nombre_tokens", 2),
            cll.ElseLevel(),
        ],
    )
    fecha = cl.CustomComparison(
        output_column_name="fecha_nacimiento",
        comparison_levels=[
            cll.NullLevel("fecha_nacimiento"),
            cll.ExactMatchLevel("fecha_nacimiento"),
            cll.CustomLevel(
                "dia_nac_l = mes_nac_r AND mes_nac_l = dia_nac_r AND anio_nac_l = anio_nac_r",
                "dia y mes invertidos"),
            cll.CustomLevel(
                "dia_nac_l = dia_nac_r AND mes_nac_l = mes_nac_r "
                "AND abs(anio_nac_l - anio_nac_r) = 1",
                "un anio de diferencia"),
            cll.ElseLevel(),
        ],
    )
    return SettingsCreator(
        link_type="dedupe_only",
        unique_id_column_name="record_id",
        comparisons=[
            cedula,
            nombre,
            fecha,
            cl.ExactMatch("sexo"),
            cl.ExactMatch("canton").configure(term_frequency_adjustments=True),
            cl.JaroWinklerAtThresholds("direccion", [0.92]),
            cl.ExactMatch("telefono"),
        ],
        blocking_rules_to_generate_predictions=[
            block_on("cedula"),
            block_on("fecha_nacimiento"),
            block_on("nombre_ordenado"),
            block_on("primer_apellido", "anio_nac"),
            block_on("primer_apellido", "primer_nombre"),
        ],
        retain_intermediate_calculation_columns=False,
    )


def entrenar_y_predecir(con: duckdb.DuckDBPyConnection, lote_id: int,
                        dir_modelos: Path = cfg.MODELOS_DIR) -> dict:
    con.execute(f"""
        CREATE OR REPLACE TABLE main.entrada_splink AS
        SELECT {', '.join(COLUMNAS_MODELO)} FROM silver.registros
    """)
    api = DuckDBAPI(connection=con)
    # Splink 5 necesita la tabla en el esquema por defecto para leer sus columnas
    entrada = api.register("entrada_splink", table_name="entrada")
    linker = Linker(entrada, configuracion(), log_level="WARNING")

    t = linker.training
    t.estimate_probability_two_random_records_match(
        [block_on("cedula", "fecha_nacimiento")], recall=0.85)
    t.estimate_u_using_random_sampling(max_pairs=5e6, seed=cfg.SEMILLA)
    # Dos sesiones EM: cada una fija un campo con el blocking y estima los demás
    t.estimate_parameters_using_expectation_maximisation(
        block_on("fecha_nacimiento"), record_sample_proportion=1.0)
    t.estimate_parameters_using_expectation_maximisation(
        block_on("cedula"), record_sample_proportion=1.0)

    predicciones = linker.inference.predict(threshold_match_probability=0.01)
    con.execute(f"""
        CREATE OR REPLACE TABLE silver.predicciones_splink AS
        SELECT record_id_l, record_id_r, match_weight, match_probability,
               gamma_cedula, gamma_nombre, gamma_fecha_nacimiento, gamma_sexo,
               gamma_canton, gamma_direccion, gamma_telefono
        FROM {predicciones.physical_name}
    """)

    dir_modelos.mkdir(parents=True, exist_ok=True)
    linker.misc.save_model_to_json(str(dir_modelos / f"modelo_lote_{lote_id}.json"),
                                   overwrite=True)
    try:
        linker.visualisations.match_weights_chart().save(
            str(dir_modelos / f"pesos_lote_{lote_id}.html"))
    except Exception as exc:  # el gráfico es opcional
        print(f"  (no se pudo guardar el gráfico de pesos: {exc})")

    return {
        "pares_evaluados": con.execute(
            "SELECT count(*) FROM silver.predicciones_splink").fetchall()[0][0],
        "lambda": linker._settings_obj._probability_two_random_records_match,
    }