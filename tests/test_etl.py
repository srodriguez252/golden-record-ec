import pandas as pd
import pytest

from golden_record import bronze, db, generate, silver
from golden_record import config as cfg


@pytest.fixture
def con(tmp_path):
    conexion = db.conectar(tmp_path / "test.duckdb")
    yield conexion
    conexion.close()


def _bronze(con, filas: list[dict]) -> None:
    """Inserta filas a mano en bronze; las columnas que faltan quedan NULL"""
    bronze.crear_tabla(con)
    df = pd.DataFrame([{"lote_id": 1, "fuente": "TEST", "record_id": f"T-{i}", **f}
                       for i, f in enumerate(filas)])
    con.register("entrada", df)
    columnas = ", ".join(df.columns)
    con.execute(f"INSERT INTO bronze.registros ({columnas}) SELECT {columnas} FROM entrada")


def _silver(con, filas: list[dict]) -> pd.DataFrame:
    _bronze(con, filas)
    silver.construir(con)
    return con.execute("SELECT * FROM silver.registros ORDER BY record_id").df()


def test_limpiar_texto_quita_tildes_signos_y_espacios(con):
    r = con.execute("SELECT limpiar_texto('  José   Peña-Ñúñez '), limpiar_texto('')").fetchone()
    assert r == ("JOSE PENA NUNEZ", None)


def test_cedula_quita_guion_y_recupera_cero_inicial(con):
    df = _silver(con, [{"cedula_raw": "171003406-5"}, {"cedula_raw": "926687856"},
                       {"cedula_raw": "1710034066"}, {"cedula_raw": None}])
    assert df.cedula.tolist()[:3] == ["1710034065", "0926687856", "1710034066"]
    assert pd.isna(df.cedula[3])
    assert df.cedula_valida.tolist() == [True, True, False, False]


def test_nombre_en_un_solo_campo_se_parte_en_apellidos_y_nombres(con):
    df = _silver(con, [{"nombre_completo_raw": "VARGAS REYES CARLOS LUIS"},
                       {"nombre_completo_raw": "DE LA TORRE MORA ANA"}])
    assert (df.apellidos[0], df.nombres[0]) == ("VARGAS REYES", "CARLOS LUIS")
    # las partículas DE LA se eliminan antes de partir
    assert (df.apellidos[1], df.nombres[1]) == ("TORRE MORA", "ANA")


def test_nombre_ordenado_no_depende_del_orden_de_los_campos(con):
    df = _silver(con, [
        {"nombres_raw": "Ana María", "apellidos_raw": "Pérez López"},
        {"nombres_raw": "PEREZ LOPEZ", "apellidos_raw": "ANA MARIA"},   # campos invertidos
    ])
    assert df.nombre_ordenado[0] == df.nombre_ordenado[1] == "ANA LOPEZ MARIA PEREZ"


def test_tres_formatos_de_fecha(con):
    df = _silver(con, [{"fecha_nac_raw": "1990-03-25"}, {"fecha_nac_raw": "25/03/1990"},
                       {"fecha_nac_raw": "19900325"}, {"fecha_nac_raw": "no es fecha"}])
    assert df.fecha_nacimiento[:3].astype(str).tolist() == ["1990-03-25"] * 3
    assert pd.isna(df.fecha_nacimiento[3])


@pytest.mark.parametrize("crudo, esperado", [
    ("M", "M"), ("F", "F"), ("HOMBRE", "M"), ("MUJER", "F"),
    ("MASCULINO", "M"), ("FEMENINO", "F"),
])
def test_sexo_con_cuatro_codificaciones(con, crudo, esperado):
    assert _silver(con, [{"sexo_raw": crudo}]).sexo[0] == esperado


def test_telefono_con_codigo_de_pais(con):
    df = _silver(con, [{"telefono_raw": "+593991234567"}, {"telefono_raw": "0991234567"},
                       {"telefono_raw": "123"}])
    assert df.telefono[:2].tolist() == ["0991234567"] * 2
    assert pd.isna(df.telefono[2])


def test_bronze_carga_las_cinco_fuentes_y_es_idempotente(con, tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(cfg, "VERDAD_DIR", tmp_path / "verdad")
    generate.main(n_personas=300, semilla=3)

    n = bronze.cargar_lote(con, 1)
    assert n == bronze.cargar_lote(con, 1)   # recargar el lote no duplica
    fuentes = {f for (f,) in con.execute("SELECT DISTINCT fuente FROM bronze.registros").fetchall()}
    assert fuentes == set(cfg.FUENTES)

    resumen = silver.construir(con)
    assert resumen["registros"] == n and resumen["sin_fecha"] == 0