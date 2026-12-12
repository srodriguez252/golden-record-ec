from datetime import date

import pandas as pd
import pytest

from golden_record import bronze, db, golden, pipeline, silver
from golden_record import config as cfg
from golden_record import generate
from golden_record.golden import asignar_golden_ids


# ---------------------------------------------------------------- IDs estables
def test_golden_id_estable_nuevo_y_fusion():
    previo = pd.DataFrame({"record_id": ["r1", "r2", "r3", "r4", "r5"],
                           "golden_id": ["GR-1", "GR-1", "GR-2", "GR-3", "GR-3"]})
    # r1-r2 siguen juntos (GR-1); GR-2 (r3) y GR-3 (r4, r5) caen en el mismo cluster
    # y se fusionan; r6 es un registro nuevo
    nuevos = pd.DataFrame({"record_id": ["r1", "r2", "r3", "r4", "r5", "r6"],
                           "cluster_id": ["c1", "c1", "c2", "c2", "c2", "c3"]})
    asignado, eventos, sig = asignar_golden_ids(nuevos, previo, 10)
    assert asignado["c1"] == "GR-1"
    assert asignado["c2"] == "GR-3"                  # aporta más registros
    assert asignado["c3"] == "GR-0000010" and sig == 11
    tipos = {(e["golden_id"], e["evento"]) for e in eventos}
    assert ("GR-2", "FUSIONADO") in tipos and ("GR-0000010", "NUEVO") in tipos


def test_golden_id_division():
    # en el lote anterior r1, r2 y r3 eran una persona; ahora r3 se separa
    previo = pd.DataFrame({"record_id": ["r1", "r2", "r3"], "golden_id": ["GR-1"] * 3})
    nuevos = pd.DataFrame({"record_id": ["r1", "r2", "r3"], "cluster_id": ["c1", "c1", "c2"]})
    asignado, eventos, _ = asignar_golden_ids(nuevos, previo, 5)
    assert asignado == {"c1": "GR-1", "c2": "GR-0000005"}   # el grupo mayor conserva el id
    assert eventos == [{"golden_id": "GR-0000005", "evento": "DIVIDIDO",
                        "detalle": "separado de ['GR-1']"}]


# ---------------------------------------------------------------- supervivencia
@pytest.fixture
def con(tmp_path):
    conexion = db.conectar(tmp_path / "test.duckdb")
    yield conexion
    conexion.close()


def _golden(con, filas: list[dict]) -> pd.Series:
    """Carga filas de una sola persona, las agrupa en un cluster y devuelve su golden."""
    bronze.crear_tabla(con)
    df = pd.DataFrame([{"lote_id": 1, "record_id": f"T-{i}", **f} for i, f in enumerate(filas)])
    df["fecha_registro"] = pd.to_datetime(df["fecha_registro"]).dt.date
    con.register("entrada", df)
    columnas = ", ".join(df.columns)
    con.execute(f"INSERT INTO bronze.registros ({columnas}) SELECT {columnas} FROM entrada")
    silver.construir(con)
    clusters = pd.DataFrame({"record_id": df.record_id, "cluster_id": "T-0"})
    golden.actualizar(con, clusters, 1, date(2025, 7, 1))
    return con.execute("SELECT * FROM gold.dim_ciudadano WHERE es_actual").df().iloc[0]


def test_supervivencia_vota_identidad_y_toma_el_contacto_mas_reciente(con):
    g = _golden(con, [
        {"fuente": "RC", "cedula_raw": "1710034065", "nombres_raw": "Ana María",
         "apellidos_raw": "Pérez López", "fecha_nac_raw": "1990-03-12",
         "telefono_raw": "0991111111", "fecha_registro": "2020-01-01"},
        # nombres y apellidos invertidos: vota por la misma variante
        {"fuente": "MTDH", "cedula_raw": "1710034065", "nombres_raw": "PEREZ LOPEZ",
         "apellidos_raw": "ANA MARIA", "fecha_nac_raw": "1990-03-12",
         "telefono_raw": "0992222222", "fecha_registro": "2024-06-01"},
        # sin cédula, día y mes invertidos: pierde la votación de la fecha
        {"fuente": "MSP", "nombre_completo_raw": "PEREZ LOPEZ ANA MARIA",
         "fecha_nac_raw": "12/03/1990", "fecha_registro": "2022-01-01"},
    ])
    assert g.cedula == "1710034065"
    assert (g.nombres, g.apellidos) == ("ANA MARIA", "PEREZ LOPEZ")   # orden del Registro Civil
    assert str(g.fecha_nacimiento)[:10] == "1990-03-12"
    assert g.telefono == "0992222222"                                 # el más reciente
    assert g.confianza == "ALTA" and g.n_registros == 3
    assert g.fuentes == "MSP,MTDH,RC"


def test_sin_cedula_valida_la_confianza_es_baja(con):
    g = _golden(con, [{"fuente": "MSP", "nombre_completo_raw": "VERA LUIS",
                       "fecha_nac_raw": "01/02/2000", "fecha_registro": "2023-01-01"}])
    assert g.cedula is None and g.confianza == "BAJA"


# ---------------------------------------------------------------- SCD Tipo 2 de punta a punta
@pytest.fixture(scope="module")
def dos_lotes(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("scd2")
    mp = pytest.MonkeyPatch()
    for nombre, ruta in [("RAW_DIR", tmp / "raw"), ("VERDAD_DIR", tmp / "verdad"),
                         ("DB_PATH", tmp / "test.duckdb"), ("MODELOS_DIR", tmp / "modelos"),
                         ("REPORTES_DIR", tmp / "reportes")]:
        mp.setattr(cfg, nombre, ruta)
    generate.main(n_personas=1500, semilla=11)
    lote1 = pipeline.ejecutar(1)
    ids_lote_1 = db.conectar().execute(
        "SELECT record_id, golden_id FROM gold.xref_registro_golden").df()
    lote2 = pipeline.ejecutar(2)
    con = db.conectar()
    yield con, lote1, lote2, ids_lote_1
    con.close()
    mp.undo()


def test_una_sola_version_vigente_por_golden_id(dos_lotes):
    con, *_ = dos_lotes
    assert con.execute("""SELECT count(*) FROM (SELECT golden_id FROM gold.dim_ciudadano
                          WHERE es_actual GROUP BY 1 HAVING count(*) > 1)""").fetchall()[0][0] == 0


def test_versiones_cerradas_terminan_el_dia_antes_del_lote_2(dos_lotes):
    con, _, lote2, _ = dos_lotes
    cerradas = con.execute("""SELECT DISTINCT fecha_fin FROM gold.dim_ciudadano
                              WHERE NOT es_actual""").fetchall()
    assert lote2["golden"].get("ACTUALIZADO", 0) > 0   # hubo mudanzas en el lote 2
    assert cerradas == [(date(2025, 12, 31),)]


def test_los_ids_del_lote_1_se_conservan_en_el_lote_2(dos_lotes):
    con, _, _, ids_lote_1 = dos_lotes
    ahora = con.execute("SELECT record_id, golden_id FROM gold.xref_registro_golden").df()
    m = ids_lote_1.merge(ahora, on="record_id", suffixes=("_1", "_2"))
    assert (m.golden_id_1 == m.golden_id_2).mean() > 0.99   # solo cambian fusiones y divisiones