import pandas as pd
import pytest

from golden_record import cedula as ced
from golden_record import config as cfg
from golden_record.generate import COLUMNAS_FUENTE, GeneradorPoblacion, GeneradorRegistros


@pytest.fixture(scope="module")
def datos():
    personas = GeneradorPoblacion(semilla=7).generar(1500)
    registros = GeneradorRegistros(personas, semilla=7).generar()
    verdad = pd.DataFrame([r["verdad"] for r in registros])
    return personas, registros, verdad


def test_personas_con_cedula_valida_y_unica(datos):
    personas, _, _ = datos
    assert personas.cedula.map(ced.es_valida).all()
    assert personas.cedula.is_unique


def test_hay_casos_dificiles_en_la_poblacion(datos):
    personas, _, _ = datos
    tipos = set(personas.tipo.str.split(":").str[0])
    assert {"homonimo_de", "hermano_de"} <= tipos


def test_cada_fuente_usa_sus_propias_columnas(datos):
    _, registros, _ = datos
    for r in registros:
        assert list(r["fila"]) == COLUMNAS_FUENTE[r["fuente"]]


def test_la_verdad_registra_persona_y_errores(datos):
    _, _, verdad = datos
    assert verdad.record_id.is_unique
    assert verdad.person_id.notna().all()
    errores = {e for s in verdad.errores for e in s.split(";") if e}
    conocidos = {e for f in cfg.FUENTES.values() for e in f["errores"]} | {"mudanza"}
    assert errores and errores <= conocidos


def test_cedula_sin_cero_inicial_queda_con_9_digitos(datos):
    _, registros, verdad = datos
    ids = set(verdad.loc[verdad.errores.str.contains("ced_sin_cero"), "record_id"])
    for r in registros:
        if r["verdad"]["record_id"] in ids:
            cedula = next(v for k, v in r["fila"].items() if "cedula" in k or k == "identificacion")
            assert len(cedula.replace("-", "")) == 9