"""Validación y generación de cédulas ecuatorianas (persona natural)

Estructura (10 dígitos):
  - d1-d2: código de provincia de inscripción (01-24, o 30 para ecuatorianos en el exterior)
  - d3:    0-5 para personas naturales (6 = sector público, 9 = jurídicas)
  - d4-d9: secuencial
  - d10:   dígito verificador, algoritmo módulo 10 con coeficientes 2,1,2,1,2,1,2,1,2
"""
from __future__ import annotations

import random

COEFICIENTES = (2, 1, 2, 1, 2, 1, 2, 1, 2)
PROVINCIAS_VALIDAS = set(range(1, 25)) | {30}


def digito_verificador(base9: str) -> int:
    """Calcula el dígito verificador módulo 10 para los primeros 9 dígitos"""
    if len(base9) != 9 or not base9.isdigit():
        raise ValueError(f"Se esperan 9 dígitos, llegó {base9!r}")
    suma = 0
    for digito, coef in zip(base9, COEFICIENTES):
        producto = int(digito) * coef
        suma += producto - 9 if producto > 9 else producto
    return (10 - suma % 10) % 10


def es_valida(cedula: str | None) -> bool:
    """True si la cédula cumple formato, provincia, tercer dígito y verificador"""
    if cedula is None or len(cedula) != 10 or not cedula.isdigit():
        return False
    if int(cedula[:2]) not in PROVINCIAS_VALIDAS:
        return False
    if int(cedula[2]) > 5:
        return False
    return digito_verificador(cedula[:9]) == int(cedula[9])


def generar(rng: random.Random, codigo_provincia: int) -> str:
    """Genera una cédula válida para la provincia indicada"""
    base = f"{codigo_provincia:02d}{rng.randint(0, 5)}{rng.randint(0, 999_999):06d}"
    return base + str(digito_verificador(base))
