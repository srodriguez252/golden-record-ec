"""Configuración central del proyecto."""
from __future__ import annotations

from datetime import date
from pathlib import Path

RUTA_BASE = Path(__file__).resolve().parents[2]
DATA_DIR = RUTA_BASE / "data"
RAW_DIR = DATA_DIR / "raw"            # archivos tal como los entrega cada institución
VERDAD_DIR = DATA_DIR / "verdad"      # verdad conocida: NUNCA la lee el pipeline, solo evaluate
DB_PATH = DATA_DIR / "golden_record.duckdb"   # base DuckDB con los esquemas bronze, silver y gold
MODELOS_DIR = RUTA_BASE / "modelos"  # modelo Splink entrenado (JSON) y gráfico de pesos
REPORTES_DIR = RUTA_BASE / "reportes"  # cola de revisión y casos escalados (CSV)


SEMILLA = 42   # misma semilla = mismos datos y mismos resultados en cada ejecución
N_PERSONAS = 20_000

FECHA_INICIO_REGISTROS = date(2019, 1, 1)
FECHA_CORTE_LOTE_1 = date(2025, 7, 1)   # registros anteriores -> lote 1, posteriores -> lote 2
FECHA_FIN_REGISTROS = date(2025, 12, 31)

# Probabilidades a nivel de persona al generar la población
PROB_HOMONIMO = 0.04          # copia nombre completo de otra persona (distinta cédula)
PROB_HOMONIMO_MISMO_ANIO = 0.35
PROB_GEMELO = 0.01            # mismos apellidos, fecha, dirección; otro nombre
PROB_HERMANO = 0.12           # mismos apellidos y dirección
PROB_MUDANZA_LOTE_2 = 0.06    # registro nuevo en lote 2 con otra dirección/teléfono

# ---------------------------------------------------------------------------
# Fuentes: cobertura por edad, duplicados internos, convenciones y tasas de error
# ---------------------------------------------------------------------------
FUENTES: dict[str, dict] = {
    "RC": {  # Registro Civil: la fuente de mayor calidad
        "nombre": "Registro Civil",
        "cobertura": 0.88, "edad": (0, 120), "prob_duplicado": 0.0,
        "sin_tildes": 0.0, "formato_fecha": "%Y-%m-%d",
        "errores": {"ced_digito": 0.002, "nombre_typo": 0.005, "fecha_dia_mes": 0.002},
    },
    "MSP": {  # Ministerio de Salud: atenciones, nombre en un solo campo, muchas sin cédula
        "nombre": "Ministerio de Salud Pública",
        "cobertura": 0.60, "edad": (0, 120), "prob_duplicado": 0.25,
        "sin_tildes": 1.0, "formato_fecha": "%d/%m/%Y",
        "errores": {"ced_faltante": 0.12, "ced_transposicion": 0.03, "ced_digito": 0.02,
                    "nombre_typo": 0.06, "nombre_incompleto": 0.15, "fecha_dia_mes": 0.04,
                    "fecha_anio": 0.02, "direccion_distinta": 0.30, "telefono_distinto": 0.30},
    },
    "MINEDEC": {
        "nombre": "Ministerio de Educación, Deporte y Cultura",
        "cobertura": 0.85, "edad": (5, 24), "prob_duplicado": 0.0,
        "sin_tildes": 0.3, "formato_fecha": "%d/%m/%Y",
        "errores": {"nombre_typo": 0.04, "nombre_orden": 0.05, "nombre_incompleto": 0.10,
                    "ced_transposicion": 0.02, "ced_sin_cero": 0.10, "fecha_dia_mes": 0.03},
    },
    "IESS": {
        "nombre": "Instituto Ecuatoriano de Seguridad Social",
        "cobertura": 0.70, "edad": (18, 75), "prob_duplicado": 0.0,
        "sin_tildes": 1.0, "formato_fecha": "%Y%m%d",
        "errores": {"ced_transposicion": 0.03, "ced_digito": 0.02, "ced_sin_cero": 0.08,
                    "nombre_typo": 0.03, "nombre_incompleto": 0.05, "direccion_distinta": 0.50},
    },
    "MTDH": {  # Programas sociales: el caso del registro social
        "nombre": "Ministerio de Trabajo y Desarrollo Humano",
        "cobertura": 0.35, "edad": (0, 120), "prob_duplicado": 0.10,
        "sin_tildes": 0.5, "formato_fecha": "%Y-%m-%d",
        "errores": {"nombre_orden": 0.08, "nombre_typo": 0.05, "nombre_incompleto": 0.10,
                    "ced_faltante": 0.04, "ced_transposicion": 0.03, "fecha_anio": 0.03,
                    "fecha_dia_mes": 0.03, "direccion_distinta": 0.40, "telefono_distinto": 0.40},
    },
}


# ---------------------------------------------------------------------------
# Umbrales de decisión sobre la probabilidad de Splink
# ---------------------------------------------------------------------------
UMBRAL_AUTO_MATCH = 0.95    # >= : se enlaza automáticamente
UMBRAL_REVISION = 0.50      # [UMBRAL_REVISION, UMBRAL_AUTO_MATCH) : cola de revisión manual
TASA_ERROR_REVISOR = 0.02   # el revisor simulado se equivoca en el 2 % de los pares


# Prioridad de fuentes para desempatar la supervivencia de atributos de identidad
PRIORIDAD_FUENTE = {"RC": 1, "IESS": 2, "MINEDEC": 3, "MTDH": 4, "MSP": 5}

# Fecha de proceso de cada lote: inicio de vigencia de las versiones SCD Tipo 2
FECHA_PROCESO_LOTE = {1: date(2025, 7, 1), 2: date(2026, 1, 1)}