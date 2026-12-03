# Parte 01 — La cédula ecuatoriana: validación y generación módulo 10

## Por qué empezar por aquí

La cédula es el campo más importante para saber si dos registros son de la misma persona.
Pero en los registros reales viene con errores: dígitos cambiados, dígitos transpuestos, sin
el cero inicial o directamente vacía. Antes de comparar cédulas hay que poder responder una
pregunta simple: **¿esta cédula es válida?** Una cédula que no pasa la validación está mal
digitada con seguridad; una que pasa *probablemente* está bien.

Esta parte también sirve para el generador de datos (parte 02): para inventar personas
creíbles necesitamos cédulas que pasen la validación, y luego les metemos errores a propósito.

## Estructura de la cédula (persona natural)

| Posición | Significado | Valores |
|---|---|---|
| 1–2 | Provincia donde se inscribió | 01 a 24, o 30 (ecuatorianos en el exterior) |
| 3 | Tipo | 0 a 5 para personas naturales (6 es sector público, 9 personas jurídicas) |
| 4–9 | Secuencial | cualquiera |
| 10 | Dígito verificador | se calcula con los 9 primeros |

## El algoritmo módulo 10, paso a paso

Se multiplica cada uno de los 9 primeros dígitos por los coeficientes `2 1 2 1 2 1 2 1 2`.
Si un producto pasa de 9, se le resta 9. Se suman los resultados y el verificador es lo que
le falta a esa suma para llegar a la siguiente decena.

Ejemplo con `171003406_`:

| Dígito | 1 | 7 | 1 | 0 | 0 | 3 | 4 | 0 | 6 |
|---|---|---|---|---|---|---|---|---|---|
| Coeficiente | 2 | 1 | 2 | 1 | 2 | 1 | 2 | 1 | 2 |
| Producto | 2 | 7 | 2 | 0 | 0 | 3 | 8 | 0 | 12 -> **3** |

Suma = 25. La siguiente decena es 30, así que el verificador es **5** y la cédula completa es
`1710034065`. En código: `(10 - suma % 10) % 10` (el `% 10` final cubre el caso en que la
suma ya es múltiplo de 10 y el verificador es 0).

## Qué errores detecta y cuáles no

Los tests de esta parte dejan documentadas dos propiedades que vamos a usar más adelante:

- **Detecta todo cambio de un solo dígito** (después de la provincia). Si alguien digitó un
  7 en lugar de un 1, la cédula deja de ser válida.
- **No detecta todas las transposiciones.** Intercambiar dos dígitos vecinos pasa la
  validación en cerca del 1,7 % de los casos (por ejemplo, `09` ↔ `90`). Es decir: una
  cédula válida no garantiza que sea *la cédula de esa persona*.

Esta segunda propiedad es la razón de dos decisiones posteriores: en las reglas deterministas
(parte 04) una cédula igual no basta por sí sola, y en el modelo probabilístico (parte 05) se
compara la cédula con **distancia de edición**, para reconocer «a un dígito o a una
transposición de distancia» como evidencia de que es la misma persona.

## Archivos de esta parte

| Archivo | Qué hace |
|---|---|
| `src/golden_record/cedula.py` | `digito_verificador()`, `es_valida()` y `generar()` |
| `src/golden_record/config.py` | rutas y la semilla aleatoria (reproducibilidad) |
| `tests/test_cedula.py` | cédulas válidas e inválidas, el ejemplo de arriba y las dos propiedades |
| `pyproject.toml` | hace del proyecto un paquete instalable (`pip install -e .`) y configura pytest |

## Cómo probarlo

```bash
python -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

```python
>>> from golden_record.cedula import es_valida, digito_verificador
>>> digito_verificador("171003406")
5
>>> es_valida("1710034065"), es_valida("1710034066")
(True, False)
```

**Siguiente parte:** con cédulas válidas ya podemos inventar una población y los registros
que cinco instituciones tendrían de ella, con errores controlados.
