# Parte 05 — Modelo probabilístico con Splink (Fellegi-Sunter + EM)

## El problema que dejó la parte 04

Las reglas deterministas tienen 100 % de precisión pero solo encuentran el 86 % de los
pares: todo registro **sin cédula** o con la **cédula mal digitada** queda fuera. Para esos
casos no sirve una regla de sí o no. Hay que sumar evidencia parcial: "la cédula difiere
en un dígito, el nombre es casi igual, la fecha tiene día y mes invertidos, el teléfono
coincide". Eso es lo que hace el modelo **Fellegi-Sunter**, y **Splink** es la librería
que lo implementa sobre DuckDB (o Spark).

## Fellegi-Sunter en cuatro ideas

1. **Niveles de comparación.** Cada campo se compara en niveles: cédula igual, a un cambio
   de distancia o distinta; nombre igual, muy parecido, comparten 3 palabras…
2. **Dos probabilidades por nivel.**
   - **m** = P(este nivel | los dos registros son la misma persona).
   - **u** = P(este nivel | son personas distintas).
3. **Peso = log₂(m / u).** Si la fecha coincide, m ≈ 0,96 (casi siempre coincide en la
   misma persona) y u ≈ 0,0001 (casi nunca en personas distintas): peso **+13,2**. Si la
   fecha es distinta, el peso es **−11,7**. Los pesos de todos los campos se suman.
4. **Probabilidad final.** La suma de pesos, más un punto de partida λ (la probabilidad de
   que dos registros al azar sean la misma persona), se convierte en `match_probability`.

## Entrenamiento sin etiquetas

Lo más interesante: **el modelo no necesita saber la respuesta**. No lee `data/verdad`.

| Parámetro | Cómo se estima |
|---|---|
| λ | con una regla casi segura (misma cédula y misma fecha) y suponiendo que captura el 85 % de los pares: λ ≈ 4 × 10⁻⁵ |
| u | muestreando 5 millones de pares al azar: casi todos son personas distintas |
| m | con **EM** (*expectation-maximisation*), en dos sesiones |

EM alterna dos pasos: con los parámetros actuales calcula qué pares parecen la misma
persona, y con esos pares recalcula los m. Se hacen **dos sesiones** porque el campo usado
para bloquear no se puede estimar en esa sesión: la primera bloquea por fecha (y estima
cédula, nombre…), la segunda bloquea por cédula (y estima fecha).

## Las comparaciones, diseñadas para los errores de la parte 02

| Campo | Niveles | Error que atiende |
|---|---|---|
| cédula | igual · Damerau-Levenshtein ≤ 1 · distinta | transposición o un dígito cambiado |
| nombre | igual · JW ≥ 0,95 · 3 palabras en común · JW ≥ 0,88 · 2 palabras · distinto | typos, segundo nombre faltante, orden invertido (usa `nombre_ordenado`) |
| fecha | igual · día y mes invertidos · mismo día y mes con ±1 año · distinta | `fecha_dia_mes`, `fecha_anio` |
| sexo, teléfono | igual · distinto | |
| cantón | igual (ajustado por frecuencia) · distinto | coincidir en QUITO pesa menos que en MERA |
| dirección | igual · JW ≥ 0,92 · distinta | |

Damerau-Levenshtein cuenta una **transposición** como un solo cambio. Con Levenshtein
simple, `1710034065` vs `1710304065` estaría a distancia 2.

## Bloqueo: no comparar todo con todo

48 439 registros darían 1 173 millones de pares. El **bloqueo** solo compara pares que
coinciden en algo: misma cédula, o misma fecha, o mismo nombre ordenado, o mismo primer
apellido y año, o mismo primer apellido y primer nombre. Basta que cumpla **una** regla.
Así se evalúan unos 50 000 pares y un registro sin cédula todavía puede encontrarse por la
fecha o el nombre.

## Lo que aprendió el modelo (lote 1)

| Nivel | m | u | Peso |
|---|---:|---:|---:|
| cédula igual | 0,93 | 4 × 10⁻⁵ | +14,5 |
| cédula a un cambio | 0,05 | 3 × 10⁻⁶ | +14,1 |
| nombre igual | 0,79 | 5 × 10⁻⁵ | +14,1 |
| nombre: 2 palabras en común | 0,02 | 0,016 | +0,4 |
| fecha igual | 0,96 | 1 × 10⁻⁴ | +13,2 |
| fecha con día y mes invertidos | 0,016 | 2 × 10⁻⁵ | +9,9 |
| fecha distinta | 0,0003 | ≈ 1 | −11,7 |
| **cantón distinto** | **≈ 0** | 0,97 | **−25,6** |

Dos lecturas:

- **Cédula a un cambio pesa casi lo mismo que cédula igual.** Es raro que dos personas
  distintas tengan cédulas a un dígito de distancia, así que el modelo aprendió solo que un
  error de digitación sigue siendo evidencia fuerte. Ninguna regla lo habría capturado.
- **El peso de cantón distinto es un artefacto.** En el lote 1 nadie se muda, así que EM
  concluye que la misma persona nunca cambia de cantón (m ≈ 0). En producción se fijaría un
  m mínimo para ese nivel. Este es un buen ejemplo de por qué hay que **mirar los pesos**
  y no solo la métrica final; queda en `modelos/pesos_lote_1.html`.

Al entrenar aparecen dos avisos: `Level All other comparisons on comparison sexo / canton
not observed`. Significan lo mismo: en esa sesión de EM ningún par candidato tenía sexo o
cantón distinto, así que ese m no se actualiza. No es un error.

## Resultado

```
> Splink: entrenamiento EM y predicción
  {'pares_evaluados': 49840, 'lambda': 4.08e-05}
```

Cada par queda en `silver.predicciones_splink` con su `match_probability` y el nivel de
cada comparación (`gamma_*`). Midiendo contra la verdad, pares de reglas más pares de
Splink con probabilidad ≥ 0,95:

| | Precisión | Recall de pares |
|---|---:|---:|
| Solo reglas (parte 04) | 1,0000 | 0,8614 |
| Reglas + Splink ≥ 0,95 | 0,9918 | **0,9986** |

Splink recupera **4 114 pares sin cédula y 2 438 con cédulas distintas** que las reglas no
podían ver. El precio son 402 pares falsos, y aquí está el hallazgo que motiva la parte 06:

| Relación de los pares falsos | Pares |
|---|---:|
| **gemelos** | 358 |
| hermanos | 37 |
| homónimos | 7 |

No son los homónimos los que confunden al modelo, son los **gemelos**: mismos apellidos,
misma fecha, misma dirección, y un registro del MSP sin cédula que se parece a los dos.
Subir el umbral no lo arregla (con 0,99 todavía quedan 289). La solución es estructural y
llega en la parte 06.

Hay además 194 pares entre 0,50 y 0,95: la franja dudosa que irá a revisión manual.

## Cómo probarlo

```bash
pip install -e ".[dev]"
python -m golden_record.pipeline --lote 1
pytest
```

El lote tarda unos 20 segundos. `tests/test_probabilistic.py` entrena el modelo con 1 500
personas y verifica que guarda el modelo, que aprendió pesos con sentido (cédula igual a
favor, fecha distinta en contra) y que encuentra pares sin cédula con más de 97 % de
precisión.

**Siguiente parte:** convertir los pares en grupos de personas con union-find, la
restricción *cannot-link* contra los gemelos y la cola de revisión manual.
