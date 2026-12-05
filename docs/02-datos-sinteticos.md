# Parte 02 — Datos sintéticos de 5 instituciones con errores controlados

## Por qué datos sintéticos

Para medir si un proceso de deduplicación funciona hace falta saber **la respuesta
correcta**: qué registros son realmente de la misma persona. Con datos reales eso no se sabe
(si se supiera, no habría problema que resolver), y además son datos personales que no se
pueden publicar. Con datos sintéticos inventamos una población, sabemos quién es quién, y
luego simulamos cómo la registraría cada institución, **con errores puestos a propósito**.

Esa respuesta correcta queda guardada aparte (`data/verdad/`) y el pipeline **nunca** la
lee. Solo la usa la evaluación (parte 08) para calcular precisión y recall.

## Faker no tiene Ecuador: un proveedor propio

Faker trae locales para España, México, Colombia, Chile, Argentina y Venezuela, pero no
`es_EC`. Por eso `faker_ec.py` define un `ProveedorEcuador` que se agrega a Faker:

- **Apellidos y nombres frecuentes en Ecuador** (Zambrano, Cedeño, Quishpe, Guamán, De La
  Torre…), elegidos con una distribución **Zipf**: los primeros de la lista salen mucho más
  que los últimos, como en la realidad. Gracias a eso aparecen **homónimos** de forma natural.
- **Provincias con su código de cédula** y un peso según su población (Guayas y Pichincha
  dominan), con sus cantones.
- **Direcciones** con la nomenclatura de Quito (`Av. 10 de Agosto N24-15 y Colón`) y celulares `09XXXXXXXX`.

## La población: los casos difíciles están a propósito

`GeneradorPoblacion` crea 20 000 personas con cédula válida y única (parte 01). Además de los
homónimos que salen solos, fuerza tres tipos de parecido que en la vida real confunden:

| Caso | Proporción | Qué comparte con otra persona |
|---|---|---|
| Homónimo | 4 % | nombre completo idéntico (35 % también el año de nacimiento) |
| Gemelo | 1 % | apellidos, fecha de nacimiento y dirección; solo cambia el nombre |
| Hermano | 12 % | apellidos y dirección |

El campo `tipo` de cada persona guarda la relación (`gemelo_de:P0000123`), para poder
analizar después **a quién se fusionó por error**.

## Las cinco instituciones

Se usan los nombres vigentes a diciembre de 2026, después de la reorganización del Ejecutivo:

- **MINEDEC**: el Ministerio de Educación absorbió a Cultura, Deporte y la Senescyt y pasó a
  llamarse Ministerio de Educación, Deporte y Cultura (Decreto Ejecutivo 100, agosto de 2025).
- **MTDH**: el MIES se convirtió primero en Ministerio de Desarrollo Humano y luego fue
  absorbido por el Ministerio de Trabajo y Desarrollo Humano (Decreto Ejecutivo 427, junio de
  2026).

Para simplificar, todos los registros llevan el nombre actual de su institución, aunque se
hayan creado antes de la fusión. En un sistema real, el cambio de nombre de una fuente es
otro problema de datos: el mismo origen aparece con dos códigos en el historial.

Cada una tiene su cobertura, sus columnas, sus convenciones y su tasa de error, todo en
`config.FUENTES`:

| Fuente | Cubre | Convenciones | Errores típicos |
|---|---|---|---|
| Registro Civil (RC) | 88 %, todas las edades | fecha `AAAA-MM-DD`, con tildes | casi ninguno (0,2–0,5 %) |
| MSP | 60 %, todas las edades, 25 % con 2 atenciones | nombre en **un solo campo** `APELLIDOS NOMBRES`, sin tildes, fecha `DD/MM/AAAA` | 12 % sin cédula, nombres incompletos, fechas, dirección |
| MINEDEC | 85 % de 5 a 24 años | `DD/MM/AAAA` | cero inicial perdido, nombres invertidos |
| IESS | 70 % de 18 a 75 años | sin tildes, fecha `AAAAMMDD`, cédula con guion | transposiciones, dirección distinta |
| MTDH | 35 %, todas las edades | mezcla con y sin tildes | nombres invertidos, fechas, contacto |

## Catálogo de errores

| Error | Cómo se simula |
|---|---|
| `ced_transposicion` | intercambia dos dígitos vecinos |
| `ced_digito` | cambia un dígito |
| `ced_sin_cero` | quita el cero inicial (lo que hace Excel con `0912345678`) |
| `ced_faltante` | cédula vacía |
| `nombre_typo` | sustituye, borra, duplica o intercambia una letra (`Zambrano` → `Zanbrano`) |
| `nombre_incompleto` | falta el segundo nombre o el segundo apellido |
| `nombre_orden` | nombres y apellidos en el campo equivocado |
| `fecha_dia_mes` | día y mes invertidos (solo si el día ≤ 12) |
| `fecha_anio` | año ± 1 |
| `direccion_distinta`, `telefono_distinto` | dato de contacto desactualizado |
| `mudanza` | en el lote 2, el MTDH registra una dirección y un teléfono nuevos |

Un detalle de implementación: si un error no aplica (quitar el cero a una cédula de
Pichincha, invertir día y mes del 25 de marzo), se quita de la lista. Así la verdad solo
registra los errores que de verdad se produjeron.

## Dos lotes

Cada registro tiene una fecha de registro entre 2019 y 2025. Los anteriores al 1 de julio de
2025 forman el **lote 1** y los posteriores el **lote 2**. El lote 2 trae personas nuevas,
registros nuevos de personas conocidas y mudanzas. Con eso, en la parte 07, se prueba que el
golden record mantiene sus identificadores y versiona los cambios.

## Resultado

```
Personas: 20,000 | registros: 55,262 (lote 1: 48,439, lote 2: 6,823)
```

```
data/raw/lote_1/RC.csv, MSP.csv, MINEDEC.csv, IESS.csv, MTDH.csv
data/raw/lote_2/...
data/verdad/personas.parquet    una fila por persona real
data/verdad/registros.parquet   record_id -> person_id + errores inyectados
```

Un ejemplo real del MSP: la misma persona con dos atenciones, una sin cédula y con otra
dirección.

```
MSP-0000001,,VARGAS REYES CARLOS LUIS,11/11/2018,HOMBRE,PORTOVIEJO,Calle Bolívar 1271 y Loja,...
MSP-0000002,1340911617,VARGAS REYES CARLOS LUIS,11/11/2018,HOMBRE,PORTOVIEJO,Calle Sucre 1828 y Colón,...
```

## Cómo probarlo

```bash
pip install -e ".[dev]"
python -m golden_record.generate
pytest
```

Los tests generan una población pequeña y verifican que las cédulas sean válidas y únicas,
que existan homónimos y hermanos, que cada fuente use sus propias columnas y que la verdad
registre solo errores del catálogo.

**Siguiente parte:** cargar esos cinco CSV, cada uno con sus columnas, a un esquema común en
DuckDB y normalizarlos.