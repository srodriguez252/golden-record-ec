import json

import pandas as pd
import pytest

from golden_record import bronze, db, generate, probabilistic, silver
from golden_record import config as cfg


def test_configuracion_tiene_las_siete_comparaciones():
    s = probabilistic.configuracion().get_settings("duckdb").as_dict()
    nombres = [c["output_column_name"] for c in s["comparisons"]]
    assert nombres == ["cedula", "nombre", "fecha_nacimiento", "sexo", "canton", "direccion",
                       "telefono"]
    # el bloqueo no depende solo de la cédula: así se encuentran registros sin cédula
    reglas = " ".join(r["blocking_rule"] for r in s["blocking_rules_to_generate_predictions"])
    assert "cedula" in reglas and "fecha_nacimiento" in reglas and "nombre_ordenado" in reglas


@pytest.fixture(scope="module")
def entrenado(tmp_path_factory):
    """Genera 1500 personas, corre bronze -> silver -> Splink en una base temporal."""
    tmp = tmp_path_factory.mktemp("splink")
    mp = pytest.MonkeyPatch()
    mp.setattr(cfg, "RAW_DIR", tmp / "raw")
    mp.setattr(cfg, "VERDAD_DIR", tmp / "verdad")
    generate.main(n_personas=1500, semilla=5)
    con = db.conectar(tmp / "test.duckdb")
    bronze.cargar_lote(con, 1)
    silver.construir(con)
    resumen = probabilistic.entrenar_y_predecir(con, 1, tmp / "modelos")
    verdad = pd.read_parquet(tmp / "verdad" / "registros.parquet")
    yield con, resumen, verdad, tmp / "modelos"
    con.close()
    mp.undo()


def test_predicciones_con_probabilidad_entre_0_y_1(entrenado):
    con, resumen, _, _ = entrenado
    n, minimo, maximo = con.execute("""
        SELECT count(*), min(match_probability), max(match_probability)
        FROM silver.predicciones_splink""").fetchall()[0]
    assert n == resumen["pares_evaluados"] > 0
    assert 0 <= minimo <= maximo <= 1
    assert 0 < resumen["lambda"] < 1


def test_guarda_el_modelo_y_aprende_pesos_con_sentido(entrenado):
    _, _, _, modelos = entrenado
    modelo = json.loads((modelos / "modelo_lote_1.json").read_text(encoding="utf-8"))
    niveles = {c["output_column_name"]: c["comparison_levels"] for c in modelo["comparisons"]}

    def m_sobre_u(comparacion, posicion):
        nivel = niveles[comparacion][posicion]
        return nivel["m_probability"] / nivel["u_probability"]

    # posición 1 = coincidencia exacta, última = "todo lo demás"
    assert m_sobre_u("cedula", 1) > 1000        # cédula igual: evidencia muy fuerte a favor
    assert m_sobre_u("fecha_nacimiento", -1) < 0.01  # fecha distinta: fuerte en contra


def test_encuentra_pares_sin_cedula_con_alta_precision(entrenado):
    con, _, verdad, _ = entrenado
    con.register("verdad", verdad)
    total, correctos, sin_cedula = con.execute("""
        SELECT count(*),
               count(*) FILTER (WHERE vl.person_id = vr.person_id),
               count(*) FILTER (WHERE vl.person_id = vr.person_id
                                AND (l.cedula IS NULL OR r.cedula IS NULL))
        FROM silver.predicciones_splink p
        JOIN silver.registros l ON l.record_id = p.record_id_l
        JOIN silver.registros r ON r.record_id = p.record_id_r
        JOIN verdad vl ON vl.record_id = p.record_id_l
        JOIN verdad vr ON vr.record_id = p.record_id_r
        WHERE p.match_probability >= 0.95""").fetchall()[0]
    assert correctos / total > 0.97
    assert sin_cedula > 0   # lo que las reglas deterministas no pueden hacer