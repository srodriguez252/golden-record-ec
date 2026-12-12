"""Orquesta un lote: bronze -> silver -> reglas deterministas -> Splink -> clusters
-> cola de revisión -> golden record SCD Tipo 2 -> evaluación contra la verdad

Uso:
    python -m golden_record.pipeline --lote 1 --simular-revision
    python -m golden_record.pipeline --lote 2 --simular-revision
"""
from __future__ import annotations

import argparse
import json
import time

from . import bronze, config as cfg, db, deterministic, evaluate, golden, linking
from . import probabilistic, revisor_simulado, silver
from .reporte import escribir_markdown

UMBRALES_BARRIDO = [0.50, 0.80, 0.90, 0.95, 0.99, 0.999]


def _paso(texto: str) -> float:
    print(f"\n> {texto}")
    return time.perf_counter()


def ejecutar(lote_id: int, simular_revision: bool = False) -> dict:
    con = db.conectar()
    informe: dict = {"lote_id": lote_id}

    t = _paso(f"Bronze: cargando lote {lote_id}")
    informe["bronze_registros_lote"] = bronze.cargar_lote(con, lote_id)
    print(f"  {informe['bronze_registros_lote']:,} registros")

    _paso("Silver: normalizando")
    informe["silver"] = {k: int(v) for k, v in silver.construir(con).items()}
    print(f"  {informe['silver']}")

    _paso("Reglas deterministas")
    informe["deterministas"] = deterministic.generar_pares(con)
    print(f"  {informe['deterministas']}")

    _paso("Splink: entrenamiento EM y predicción")
    informe["splink"] = probabilistic.entrenar_y_predecir(con, lote_id, cfg.MODELOS_DIR)
    print(f"  {informe['splink']}")

    _paso("Clustering con restricción cannot-link y cola de revisión")
    # dos variantes solo para medir cuánto aporta cada etapa en la evaluación
    solo_det, _ = linking.clusters(con, incluir_splink=False, incluir_revision=False)
    sin_restriccion, _ = linking.clusters(con, usar_restriccion=False, incluir_revision=False)
    auto, bloqueadas = linking.clusters(con)
    cola = linking.construir_cola_revision(con, lote_id, auto, bloqueadas)
    cfg.REPORTES_DIR.mkdir(parents=True, exist_ok=True)
    cola.to_csv(cfg.REPORTES_DIR / f"cola_revision_lote_{lote_id}.csv", index=False)
    informe["clusters_auto"] = auto.cluster_id.nunique()
    informe["cola_revision"] = {"pares_pendientes": len(cola),
                                "por_motivo": cola.motivo.value_counts().to_dict()}
    print(f"  {informe['clusters_auto']:,} grupos; {len(cola):,} pares a revisión manual "
          f"{informe['cola_revision']['por_motivo']}")

    if simular_revision:
        _paso(f"Revisión manual (simulada con {cfg.TASA_ERROR_REVISOR:.0%} de error humano)")
        informe["cola_revision"]["decisiones"] = revisor_simulado.resolver_cola(con, cola, lote_id)
        print(f"  {informe['cola_revision']['decisiones']}")

    final, bloqueadas_final = linking.clusters(con)
    escalados = bloqueadas_final[bloqueadas_final.metodo == "REVISION"]
    escalados.to_csv(cfg.REPORTES_DIR / f"escalados_correccion_cedula_lote_{lote_id}.csv",
                     index=False)
    informe["clusters_final"] = final.cluster_id.nunique()
    informe["cola_revision"]["escalados_correccion_cedula"] = len(escalados)
    print(f"  {informe['clusters_final']:,} grupos finales; "
          f"{len(escalados)} casos escalados a corrección de cédula")

    _paso("Golden record: supervivencia, IDs estables y SCD Tipo 2")
    informe["golden"] = golden.actualizar(con, final, lote_id, cfg.FECHA_PROCESO_LOTE[lote_id])
    print(f"  {informe['golden']}")

    _paso("Evaluación contra la verdad conocida")
    verdad, personas = evaluate.cargar_verdad(lote_id)
    informe["metricas"] = {
        "1_solo_deterministas": evaluate.metricas_pares(solo_det, verdad),
        "2a_splink_sin_restriccion": evaluate.metricas_pares(sin_restriccion, verdad),
        "2_deterministas_mas_splink": evaluate.metricas_pares(auto, verdad),
        "3_con_revision_manual": evaluate.metricas_pares(final, verdad),
    }
    barrido = []
    for u in UMBRALES_BARRIDO:
        m = evaluate.metricas_pares(
            linking.clusters(con, umbral_auto=u, incluir_revision=False)[0], verdad)
        barrido.append({"umbral": u, **{k: m[k] for k in ("precision", "recall", "f1",
                                                          "falsos_positivos", "falsos_negativos")}})
    informe["barrido_umbral"] = barrido
    informe["recall_por_error"] = evaluate.recall_por_error(con, final, verdad).to_dict("records")
    informe["falsos_positivos_por_relacion"] = evaluate.falsos_positivos_por_relacion(
        con, final, verdad, personas).to_dict("records")
    informe["exactitud_golden"] = evaluate.exactitud_golden(con, verdad, personas)
    for etapa, m in informe["metricas"].items():
        print(f"  {etapa:<30} P={m['precision']:.4f} R={m['recall']:.4f} F1={m['f1']:.4f}")
    print(f"  golden: {informe['exactitud_golden']}")

    (cfg.REPORTES_DIR / f"metricas_lote_{lote_id}.json").write_text(
        json.dumps(informe, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    escribir_markdown(informe, cfg.REPORTES_DIR / f"metricas_lote_{lote_id}.md")
    con.close()
    print(f"\nLote {lote_id} listo en {time.perf_counter() - t:.0f} s. "
          f"Reportes en {cfg.REPORTES_DIR}")
    return informe


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline de golden record de ciudadanos")
    parser.add_argument("--lote", type=int, required=True, choices=[1, 2])
    parser.add_argument("--simular-revision", action="store_true",
                        help="resuelve la cola de revisión con un revisor simulado")
    args = parser.parse_args()
    ejecutar(args.lote, args.simular_revision)


if __name__ == "__main__":
    main()