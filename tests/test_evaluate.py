import pandas as pd
import pytest

from golden_record import db, evaluate
from golden_record.reporte import escribir_markdown

# 3 personas reales: P1 con 3 registros, P2 con 2, P3 con 1  ->  3 + 1 = 4 pares reales
VERDAD = pd.DataFrame({
    "record_id": ["a1", "a2", "a3", "b1", "b2", "c1"],
    "person_id": ["P1", "P1", "P1", "P2", "P2", "P3"],
    "errores": ["", "ced_faltante", "nombre_typo", "", "fecha_anio", ""],
})
PERSONAS = pd.DataFrame({"person_id": ["P1", "P2", "P3"],
                         "tipo": ["normal", "gemelo_de:P1", "normal"]})


def _clusters(grupos: dict[str, str]) -> pd.DataFrame:
    return pd.DataFrame({"record_id": list(grupos), "cluster_id": list(grupos.values())})


def test_resultado_perfecto():
    m = evaluate.metricas_pares(_clusters({"a1": "A", "a2": "A", "a3": "A",
                                           "b1": "B", "b2": "B", "c1": "C"}), VERDAD)
    assert (m["precision"], m["recall"], m["f1"]) == (1.0, 1.0, 1.0)
    assert m["pares_reales"] == 4 and m["personas_resueltas_perfectamente"] == 1.0


def test_un_registro_perdido_baja_el_recall():
    # a3 quedó solo: se pierden los pares a1-a3 y a2-a3
    m = evaluate.metricas_pares(_clusters({"a1": "A", "a2": "A", "a3": "X",
                                           "b1": "B", "b2": "B", "c1": "C"}), VERDAD)
    assert m["precision"] == 1.0
    assert m["recall"] == 0.5 and m["falsos_negativos"] == 2


def test_fusionar_dos_personas_baja_la_precision():
    # P1 y P2 en el mismo grupo: 10 pares predichos, 4 correctos
    m = evaluate.metricas_pares(_clusters({"a1": "A", "a2": "A", "a3": "A",
                                           "b1": "A", "b2": "A", "c1": "C"}), VERDAD)
    assert m["precision"] == 0.4 and m["recall"] == 1.0
    assert m["falsos_positivos"] == 6
    assert m["personas_resueltas_perfectamente"] == round(1 / 3, 4)   # solo P3


@pytest.fixture
def con(tmp_path):
    conexion = db.conectar(tmp_path / "test.duckdb")
    yield conexion
    conexion.close()


def test_recall_por_tipo_de_error(con):
    df = evaluate.recall_por_error(con, _clusters({"a1": "A", "a2": "A", "a3": "X",
                                                   "b1": "B", "b2": "B", "c1": "C"}), VERDAD)
    recall = dict(zip(df.error, df.recall))
    assert recall["nombre_typo"] == 0.0      # a3 tenía el typo y quedó fuera
    assert recall["ced_faltante"] == 0.5     # a1-a2 enlazado, a2-a3 no
    assert recall["fecha_anio"] == 1.0


def test_falsos_positivos_por_relacion_detecta_gemelos(con):
    df = evaluate.falsos_positivos_por_relacion(
        con, _clusters({"a1": "A", "a2": "A", "a3": "A", "b1": "A", "b2": "B", "c1": "C"}),
        VERDAD, PERSONAS)
    assert df.to_dict("records") == [{"relacion": "gemelos", "pares_de_personas_fusionadas": 1}]


def test_reporte_markdown(tmp_path):
    m = evaluate.metricas_pares(_clusters({"a1": "A", "a2": "A", "a3": "A",
                                           "b1": "B", "b2": "B", "c1": "C"}), VERDAD)
    informe = {
        "lote_id": 1, "silver": {"registros": 6},
        "metricas": {"1_solo_deterministas": m, "2a_splink_sin_restriccion": m,
                     "2_deterministas_mas_splink": m, "3_con_revision_manual": m},
        "barrido_umbral": [{"umbral": 0.95, "precision": 1.0}],
        "recall_por_error": [], "falsos_positivos_por_relacion": [],
        "cola_revision": {"pares_pendientes": 0, "por_motivo": {}},
        "exactitud_golden": {"golden_evaluados": 3}, "golden": {"NUEVO": 3},
    }
    escribir_markdown(informe, tmp_path / "m.md")
    texto = (tmp_path / "m.md").read_text(encoding="utf-8")
    assert "# Métricas — lote 1" in texto and "Solo reglas deterministas" in texto