# Golden record de ciudadanos: deduplicación y resolución de entidades

Cinco instituciones públicas de Ecuador registran a la misma persona con datos distintos:
cédulas con errores de digitación o sin el cero inicial, nombres en otro orden, sin tildes o
incompletos, fechas con día y mes invertidos, direcciones desactualizadas. Sin un registro
maestro, una misma persona cuenta dos veces en un programa social, o no se le encuentra al
cruzar bases.

Este proyecto construye un **registro maestro único (golden record)** a partir de esas
fuentes, mide su calidad contra una verdad conocida y mantiene su historial con
**SCD Tipo 2** e identificadores estables entre cargas.

**Stack:** Python · DuckDB · Splink 5 (Fellegi-Sunter + EM) · Faker · SQL · pandas · pytest

## Resultados

20 000 personas sintéticas, 55 262 registros de 5 instituciones, procesados en 2 lotes.
Métricas por pares de registros sobre el lote 2 (acumulado):

| Etapa | Precisión | Recall | F1 | Personas resueltas al 100 % |
|---|---:|---:|---:|---:|
| Solo reglas deterministas | 1,0000 | 0,8638 | 0,9269 | 83,6 % |
| + Splink, sin restricción | 0,9825 | 0,9992 | 0,9908 | 98,6 % |
| + restricción *cannot-link* por cédula ancla | 0,9995 | 0,9993 | 0,9994 | 99,8 % |
| + revisión manual de la cola (122 pares) | **0,9996** | **0,9995** | **0,9995** | **99,9 %** |

Golden record vigente: cédula correcta en el **100 %** de los casos en que alguna fuente la
tenía, fecha de nacimiento **99,8 %**, nombre **98,8 %**. Reportes completos en
[`reportes/metricas_lote_1.md`](reportes/metricas_lote_1.md) y
[`reportes/metricas_lote_2.md`](reportes/metricas_lote_2.md).

### Hallazgos

1. **Las reglas deterministas no se equivocan, pero se quedan cortas.** Cédula válida más
   fecha o nombre da precisión perfecta, pero pierde el 14 % de los pares: todo registro
   sin cédula o con la cédula mal digitada.
2. **El enemigo son los gemelos, no los homónimos.** Sin restricción, 118 de los 121
   grupos que mezclaban personas en el lote 1 eran gemelos: una atención del MSP sin cédula
   se parece a los dos y la transitividad los fusiona. La restricción *cannot-link* bajó
   los pares falsos del lote 2 de 1 097 a 31 sin perder recall.
3. **Con la restricción, el umbral casi no importa.** Entre 0,50 y 0,999 la precisión no
   se mueve; subir el umbral solo cuesta recall. Los problemas se resolvieron con
   estructura, no con umbrales.
4. **La revisión humana también se equivoca.** Con 2 % de error simulado, el revisor marcó
   10 pares de gemelos como la misma persona en el lote 1. La restricción también aplica a
   sus decisiones: los que chocan con dos cédulas ancla se escalan a corrección de cédula
   en vez de fusionarse.
5. **El historial detecta sus propios errores.** Las 6 divisiones del lote 2 fueron gemelos
   que el lote 1 había fusionado y que se separaron al llegar evidencia nueva, con el
   evento registrado en vez de perder el historial.

## Arquitectura

```mermaid
flowchart LR
    subgraph Fuentes["CSV por institución (columnas propias)"]
      RC[Registro Civil] --- MSP[MSP] --- MINEDEC[MINEDEC] --- IESS[IESS] --- MTDH[MTDH]
    end
    Fuentes --> B[(bronze.registros<br/>esquema común, sin limpiar)]
    B --> S[(silver.registros<br/>cédula, nombres, fechas, teléfono normalizados)]
    S --> D[Reglas deterministas<br/>cédula válida + fecha o nombre]
    S --> SP[Splink: EM + predicción<br/>bloqueo por cédula, fecha, nombre]
    D --> G{Union-find<br/>restricción cannot-link}
    SP -->|p ≥ 0,95| G
    SP -->|0,50 ≤ p < 0,95| Q[Cola de revisión]
    G -->|aristas bloqueadas| Q
    Q -->|decisiones persistentes| G
    G --> GR[(gold.dim_ciudadano<br/>SCD Tipo 2)]
    GR --> E[gold.eventos_golden<br/>NUEVO · ACTUALIZADO · FUSIONADO · DIVIDIDO]
    GR --> EV[Evaluación contra la verdad<br/>reportes/]
```

## Cómo funciona

| Etapa | Qué hace | Módulo | Detalle |
|---|---|---|---|
| Datos sintéticos | 20 000 personas en 5 instituciones, cada una con sus columnas, formatos y 12 tipos de error controlados; la verdad queda aparte | `generate.py`, `faker_ec.py` | [cédula](docs/01-cedula-modulo-10.md) · [datos](docs/02-datos-sinteticos.md) |
| Bronze y silver | lleva los 5 esquemas a uno común y normaliza cédula, nombres, fechas, sexo y teléfono en SQL | `bronze.py`, `silver.py` | [doc](docs/03-bronze-silver-duckdb.md) |
| Reglas deterministas | enlaza los casos inequívocos: cédula válida y además fecha o nombre | `deterministic.py` | [doc](docs/04-reglas-deterministas.md) |
| Modelo probabilístico | Splink (Fellegi-Sunter) entrenado con EM sin etiquetas, con niveles para cada tipo de error | `probabilistic.py` | [doc](docs/05-splink-probabilistico.md) |
| Clustering y revisión | union-find con restricción *cannot-link* por cédula ancla; los casos dudosos van a una cola de revisión | `linking.py` | [doc](docs/06-clustering-cannot-link-revision.md) |
| Golden record | supervivencia por votación, `golden_id` estable entre lotes e historial SCD Tipo 2 | `golden.py` | [doc](docs/07-golden-record-scd2.md) |
| Evaluación | precisión y recall por etapa, por tipo de error y por relación, contra la verdad conocida | `evaluate.py` | [doc](docs/08-evaluacion.md) |

Las conclusiones completas están en [docs/09-resultados-conclusiones.md](docs/09-resultados-conclusiones.md).

## Cómo ejecutarlo

```bash
python -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m golden_record.run_all      # datos + lote 1 + lote 2, alrededor de 1 minuto
pytest                               # 64 tests
```

Los parámetros (personas, tasas de error por fuente, umbrales, prioridad de fuentes) están
en `src/golden_record/config.py`. Consultas útiles sobre `data/golden_record.duckdb`:

```sql
-- historial de una persona que se mudó en el lote 2
SELECT golden_id, cedula, canton, direccion, fecha_inicio, fecha_fin, es_actual
FROM gold.dim_ciudadano WHERE golden_id = 'GR-0001686' ORDER BY golden_sk;

-- qué registros de qué instituciones forman un golden record
SELECT x.golden_id, s.fuente, s.cedula_raw, s.nombre_original
FROM gold.xref_registro_golden x JOIN silver.registros s USING (record_id)
WHERE x.golden_id = 'GR-0001686';
```

## Estructura

```
src/golden_record/
  cedula.py            validación y generación módulo 10
  faker_ec.py          proveedor Faker con datos de Ecuador
  generate.py          población, errores, archivos por institución y verdad
  config.py            parámetros, tasas de error, umbrales
  db.py                conexión DuckDB, esquemas, macros SQL y UDF
  bronze.py            carga a un esquema común
  silver.py            normalización en SQL
  deterministic.py     reglas deterministas
  probabilistic.py     modelo Splink
  linking.py           union-find con cannot-link y cola de revisión
  revisor_simulado.py  revisor humano simulado (2 % de error)
  golden.py            supervivencia, IDs estables, SCD Tipo 2
  evaluate.py          métricas contra la verdad conocida
  reporte.py           reporte Markdown
  pipeline.py          orquestación por lote
  run_all.py           ejecución completa desde cero
tests/                 64 tests (pytest)
docs/                  explicación detallada de cada etapa
reportes/              métricas, colas de revisión y casos escalados de cada lote
```

## Limitaciones y siguientes pasos

- **Gemelos sin ancla:** quedan 7 pares de gemelos fusionados en el lote 2, en los que uno
  de los dos no tiene cédula ancla. Un nivel de comparación para «mismos apellidos, distinto
  primer nombre» los atacaría.
- **Escala:** Splink corre igual sobre Spark. El siguiente paso es portarlo a Databricks con
  tablas Delta y `MERGE INTO` para el SCD Tipo 2.
- **Interfaz de revisión:** hoy la cola es un CSV; una app en Streamlit cerraría el ciclo.
- **Frecuencia de apellidos:** un ajuste por frecuencia haría que coincidir en «ZAMBRANO»
  pese menos que en «GUANOLUISA».
- **Peso de «cantón distinto»:** en el lote 1 nadie se muda y EM aprende −25,6; en
  producción se fijaría un m mínimo para ese nivel.

Todos los datos son sintéticos. Los nombres de las instituciones son los vigentes a
diciembre de 2026.
