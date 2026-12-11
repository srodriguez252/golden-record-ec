import pandas as pd
import pytest

from golden_record import config as cfg
from golden_record import db, linking, revisor_simulado
from golden_record.linking import agrupar

CED_1, CED_2 = "1710034065", "1713175071"   # dos cédulas válidas distintas


def _aristas(pares, metodo="SPLINK_AUTO"):
    return pd.DataFrame([(a, b, metodo, 0.99) for a, b in pares],
                        columns=["record_id_l", "record_id_r", "metodo", "score"])


def _grupos(clusters):
    return dict(zip(clusters.record_id, clusters.cluster_id))


# ---------------------------------------------------------------- union-find
def test_union_find_une_por_transitividad_con_id_determinista():
    clusters, bloqueadas = agrupar(["C", "A", "B", "D"], _aristas([("B", "C"), ("A", "B")]))
    g = _grupos(clusters)
    assert g["A"] == g["B"] == g["C"] == "A"   # el id del grupo es el record_id menor
    assert g["D"] == "D" and bloqueadas.empty


def test_cannot_link_evita_unir_gemelos_por_transitividad():
    # A y C son gemelos con cédulas distintas; B (sin cédula) se parece a los dos
    clusters, bloqueadas = agrupar(["A", "B", "C"], _aristas([("A", "B"), ("B", "C")]),
                                   {"A": CED_1, "B": None, "C": CED_2})
    g = _grupos(clusters)
    assert g["A"] == g["B"] != g["C"]
    assert bloqueadas[["record_id_l", "record_id_r"]].values.tolist() == [["B", "C"]]


def test_sin_anclas_no_hay_restriccion():
    clusters, _ = agrupar(["A", "B", "C"], _aristas([("A", "B"), ("B", "C")]))
    assert clusters.cluster_id.nunique() == 1


def test_decision_humana_no_rompe_la_restriccion_se_escala():
    clusters, bloqueadas = agrupar(["A", "C"], _aristas([("A", "C")], "REVISION"),
                                   {"A": CED_1, "C": CED_2})
    assert clusters.cluster_id.nunique() == 2
    assert bloqueadas.metodo.tolist() == ["REVISION"]


def test_las_reglas_deterministas_se_aplican_antes_que_splink():
    # B-C es determinista y A-B es Splink: aunque Splink venga primero en la tabla,
    # B se queda con C (misma cédula ancla) y la arista de Splink es la bloqueada
    aristas = pd.concat([_aristas([("A", "B")]), _aristas([("B", "C")], "DETERMINISTA")])
    clusters, bloqueadas = agrupar(["A", "B", "C"], aristas,
                                   {"A": CED_1, "B": CED_2, "C": CED_2})
    g = _grupos(clusters)
    assert g["B"] == g["C"] != g["A"]
    assert bloqueadas.metodo.tolist() == ["SPLINK_AUTO"]


# ---------------------------------------------------------------- aristas y decisiones
@pytest.fixture
def con(tmp_path):
    conexion = db.conectar(tmp_path / "test.duckdb")
    conexion.execute("""CREATE TABLE silver.pares_deterministas AS
                        SELECT 'R1' AS record_id_l, 'R2' AS record_id_r, 'D1' AS regla""")
    conexion.execute("""CREATE TABLE silver.predicciones_splink AS
                        SELECT * FROM (VALUES ('R2', 'R3', 0.99), ('R3', 'R4', 0.70))
                        AS t(record_id_l, record_id_r, match_probability)""")
    yield conexion
    conexion.close()


def _pares(df):
    return {(l, r): m for l, r, m in zip(df.record_id_l, df.record_id_r, df.metodo)}


def test_aristas_respetan_el_umbral_de_splink(con):
    assert _pares(linking.construir_aristas(con)) == {
        ("R1", "R2"): "DETERMINISTA", ("R2", "R3"): "SPLINK_AUTO"}   # 0,70 no entra
    assert ("R3", "R4") in _pares(linking.construir_aristas(con, umbral_auto=0.5))


def test_decisiones_humanas_agregan_y_quitan_aristas(con):
    linking.construir_aristas(con)   # crea gold.decisiones_revision
    con.execute("""INSERT INTO gold.decisiones_revision VALUES
        ('R2', 'R3', 'DISTINTA', 'ana', 1, now()),
        ('R3', 'R4', 'MISMA_PERSONA', 'ana', 1, now())""")
    assert _pares(linking.construir_aristas(con)) == {
        ("R1", "R2"): "DETERMINISTA", ("R3", "R4"): "REVISION"}


def test_revisor_simulado_sin_error_decide_segun_la_verdad(con, tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "VERDAD_DIR", tmp_path)
    pd.DataFrame({"record_id": ["R1", "R2", "R3", "R4"],
                  "person_id": ["P1", "P1", "P2", "P3"]}).to_parquet(tmp_path / "registros.parquet")
    linking.construir_aristas(con)
    con.execute("CREATE TABLE gold.cola_revision AS SELECT 1 AS lote_id, 'PENDIENTE' AS estado")
    cola = pd.DataFrame({"record_id_l": ["R1", "R3"], "record_id_r": ["R2", "R4"]})
    resumen = revisor_simulado.resolver_cola(con, cola, 1, tasa_error_humano=0)
    assert resumen == {"MISMA_PERSONA": 1, "DISTINTA": 1}
    assert con.execute("SELECT estado FROM gold.cola_revision").fetchall() == [("RESUELTO",)]