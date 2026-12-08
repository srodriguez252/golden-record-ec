import pandas as pd
import pytest

from golden_record import bronze, db, deterministic, silver

CED_A = "1710034065"   # válida
CED_B = "0926687856"   # válida
CED_MALA = "1710034066"  # verificador incorrecto


@pytest.fixture
def con(tmp_path):
    conexion = db.conectar(tmp_path / "test.duckdb")
    yield conexion
    conexion.close()


def _pares(con, filas: list[dict]) -> dict[tuple[str, str], str]:
    """Carga filas en bronze, construye silver, aplica las reglas y devuelve {(l, r): regla}."""
    bronze.crear_tabla(con)
    df = pd.DataFrame([{"lote_id": 1, "fuente": "TEST", "record_id": f"T-{i}", **f}
                       for i, f in enumerate(filas)])
    con.register("entrada", df)
    columnas = ", ".join(df.columns)
    con.execute(f"INSERT INTO bronze.registros ({columnas}) SELECT {columnas} FROM entrada")
    silver.construir(con)
    deterministic.generar_pares(con)
    return {(l, r): regla for l, r, regla in con.execute(
        "SELECT record_id_l, record_id_r, regla FROM silver.pares_deterministas").fetchall()}


def _persona(cedula, nombres="ANA MARIA", apellidos="PEREZ LOPEZ", fecha="1990-03-25"):
    return {"cedula_raw": cedula, "nombres_raw": nombres, "apellidos_raw": apellidos,
            "fecha_nac_raw": fecha}


def test_d1_misma_cedula_valida_y_misma_fecha(con):
    pares = _pares(con, [_persona(CED_A), _persona(CED_A, nombres="ANA")])
    assert pares == {("T-0", "T-1"): "D1_cedula_y_fecha"}


def test_d2_misma_cedula_valida_y_nombre_casi_igual(con):
    # día y mes invertidos, y un typo en el apellido: la fecha no coincide, el nombre si
    pares = _pares(con, [_persona(CED_A, fecha="1990-03-12"),
                         _persona(CED_A, apellidos="PERES LOPEZ", fecha="1990-12-03")])
    assert pares == {("T-0", "T-1"): "D2_cedula_y_nombre"}


def test_nombres_y_apellidos_invertidos_se_enlazan_por_nombre_ordenado(con):
    pares = _pares(con, [_persona(CED_A, fecha="1990-03-25"),
                         _persona(CED_A, nombres="PEREZ LOPEZ", apellidos="ANA MARIA",
                                  fecha="1991-03-25")])
    assert pares == {("T-0", "T-1"): "D2_cedula_y_nombre"}


def test_cedula_invalida_igual_no_enlaza(con):
    assert _pares(con, [_persona(CED_MALA), _persona(CED_MALA)]) == {}


def test_misma_cedula_con_otro_nombre_y_otra_fecha_no_enlaza(con):
    # podría ser un error de digitación que cayó en la cédula de otra persona
    pares = _pares(con, [_persona(CED_A),
                         _persona(CED_A, nombres="LUIS", apellidos="ZAMBRANO VERA",
                                  fecha="1975-01-02")])
    assert pares == {}


def test_cedula_vacia_o_distinta_no_enlaza_aunque_todo_lo_demas_coincida(con):
    assert _pares(con, [_persona(CED_A), _persona(None), _persona(CED_B)]) == {}


def test_cada_par_aparece_una_sola_vez(con):
    pares = _pares(con, [_persona(CED_A), _persona(CED_A), _persona(CED_A)])
    assert set(pares) == {("T-0", "T-1"), ("T-0", "T-2"), ("T-1", "T-2")}