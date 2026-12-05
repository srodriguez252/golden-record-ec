# Parte 03 — Capas bronze y silver en DuckDB: carga y normalización

## El problema de esta parte

La parte 02 dejó cinco CSV, y cada institución tiene **sus propias columnas y sus propias
manías**: el MSP guarda el nombre en un solo campo, el IESS escribe la fecha `AAAAMMDD` y la
cédula con guion, el MINEDEC pierde el cero inicial, el sexo viene como `M`, `HOMBRE` o
`MASCULINO`, los teléfonos a veces llevan `+593`. Antes de comparar registros entre sí hay
que llevarlos a **un solo esquema y un solo formato**. Si no, el matching compararía
`25/03/1990` contra `19900325` y diría que son fechas distintas.

## Arquitectura medallion

Se usa la arquitectura de capas que es estándar en ingeniería de datos (la misma de
Databricks), aquí sobre **DuckDB**, una base analítica que corre dentro de Python y guarda
todo en un archivo (`data/golden_record.duckdb`):

| Capa | Qué guarda | Regla |
|---|---|---|
| **bronze** | los registros tal como llegaron, con columnas renombradas a un esquema común | no se limpia nada |
| **silver** | los mismos registros estandarizados, listos para comparar | una fila por registro, mismo `record_id` |
| gold | el golden record (parte 07) | una fila por persona |

Separar bronze de silver tiene una ventaja práctica: si mañana se mejora la limpieza, se
reconstruye silver desde bronze sin volver a pedir los archivos a las instituciones.

## `db.py`: la conexión y tres macros de limpieza

`conectar()` abre la base, crea los esquemas `bronze`, `silver` y `gold`, y registra:

- `es_cedula_valida(x)`: la función de Python de la parte 01, llamada **desde SQL**.
- `limpiar_texto(x)`: mayúsculas, sin tildes (`strip_accents`), solo letras y espacios simples.
  `'  José   Peña-Ñúñez '` → `'JOSE PENA NUNEZ'`.
- `limpiar_direccion(x)`: igual, pero conserva números y guiones (`N24-15`).
- `tokens_nombre(x)`: parte el nombre en palabras y descarta partículas (`DE`, `DEL`, `LA`,
  `LOS`…), que no ayudan a distinguir personas: `DE LA TORRE` → `[TORRE]`.

## `bronze.py`: un mapeo de columnas por institución

`MAPEO_COLUMNAS` dice, para cada fuente, qué columna suya corresponde a cada columna común
(`identificacion` del MSP → `cedula_raw`, `celular` del MTDH → `telefono_raw`…). Las
columnas que una fuente no tiene quedan en `NULL`. Todo se lee como texto
(`all_varchar = true`) para no perder nada: si DuckDB leyera la cédula como número, se
comería el cero inicial igual que Excel.

Cada fila guarda además `lote_id`, `archivo_origen` y `fecha_carga` (trazabilidad). La
carga es **idempotente**: antes de insertar un lote se borra lo que hubiera de ese lote, así
que correr dos veces el mismo lote no duplica registros.

## `silver.py`: la normalización, en un solo SQL

| Campo | Problema | Solución |
|---|---|---|
| cédula | guiones, espacios, cero inicial perdido | dejar solo dígitos; si quedan 9, anteponer `0`; marcar `cedula_valida` con módulo 10 |
| nombre (MSP) | `APELLIDOS NOMBRES` en un campo | con 3 o más palabras, las 2 primeras son apellidos; con 2, una y una |
| nombre (todas) | orden invertido, tildes, partículas | `nombre_ordenado`: todas las palabras en orden alfabético |
| fecha | `AAAA-MM-DD`, `DD/MM/AAAA`, `AAAAMMDD` | `coalesce` de tres `try_strptime` |
| sexo | `M/F`, `HOMBRE/MUJER`, `MASCULINO/FEMENINO` | `M` o `F` |
| teléfono | `+593991234567` | `0991234567` |

`nombre_ordenado` merece una explicación: `PEREZ LOPEZ ANA MARIA` y `ANA MARIA PEREZ LOPEZ`
son el mismo nombre con los campos invertidos. Ordenando las palabras alfabéticamente, los
dos quedan `ANA LOPEZ MARIA PEREZ`. Es la herramienta principal contra el error
`nombre_orden` de la parte 02, y también absorbe los errores de la partición del MSP.

Silver **no corrige** errores de digitación (una cédula transpuesta sigue transpuesta) y
**no decide** nada: solo marca. Decidir qué registros son la misma persona es trabajo de
las partes 04 a 06. Por eso guarda también los valores originales (`cedula_raw`,
`nombre_original`), que la cola de revisión mostrará a una persona.

## Resultado

```
python -m golden_record.pipeline --lote 1
> Bronze: cargando lote 1
  48,439 registros
> Silver: normalizando
  {'registros': 48439, 'sin_cedula': 1907, 'cedula_invalida_o_nula': 3075, 'sin_fecha': 0}
```

Tres registros del mismo resultado, ya normalizados:

| fuente | cedula_raw | cedula | nombre_original | nombre_ordenado |
|---|---|---|---|---|
| MINEDEC | `855714127` | `0855714127` | `Vargas Reyes \| Carlos Luis` | `CARLOS LUIS REYES VARGAS` |
| MSP | *(vacía)* | *(nula)* | `VARGAS REYES CARLOS LUIS` | `CARLOS LUIS REYES VARGAS` |
| MSP | `1340911617` | `1340911617` | `VARGAS REYES CARLOS LUIS` | `CARLOS LUIS REYES VARGAS` |

Después de silver, comparando contra la verdad (que el pipeline no lee), la cédula queda
igual a la real en el 99,8 % de los registros del Registro Civil y en el 95–98 % del resto:
lo que falta son cédulas vacías y errores de digitación, que se atacan en las partes
siguientes. Las fechas se leen todas (`sin_fecha: 0`).

## Limitación conocida

Partir el nombre del MSP asume dos apellidos. Si la persona tiene uno solo o el registro
perdió el segundo apellido (`VARGAS CARLOS LUIS`), `CARLOS` termina como apellido. No se
intenta adivinar: `nombre_ordenado` no depende de la partición, y el modelo probabilístico
de la parte 05 compara nombres de varias formas.

## Cómo probarlo

```bash
pip install -e ".[dev]"
python -m golden_record.generate          # si aún no tienes data/
python -m golden_record.pipeline --lote 1
python -m golden_record.pipeline --lote 2
pytest
```

`tests/test_etl.py` prueba cada regla de normalización con registros escritos a mano y
una carga completa sobre una población pequeña (incluida la idempotencia).

**Siguiente parte:** las reglas deterministas, que enlazan los casos fáciles: misma cédula
válida y misma fecha o mismo nombre.