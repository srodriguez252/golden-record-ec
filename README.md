# Golden record de ciudadanos: deduplicación y resolución de entidades
 
> Proyecto en construcción. Se publica por partes: cada commit agrega una pieza y un
> documento en `docs/` que explica qué hace y por qué.
 
## El problema
 
Varias instituciones públicas registran a la misma persona con datos distintos: cédulas con
errores de digitación o sin el cero inicial, nombres en otro orden, sin tildes o incompletos,
fechas con día y mes invertidos, direcciones desactualizadas. Sin un registro maestro, una
misma persona cuenta dos veces en un programa social, o no se le encuentra al cruzar bases.
 
El objetivo es construir un **registro maestro único (golden record)** a partir de esas
fuentes, medir su calidad contra una verdad conocida y mantener su historial con
**SCD Tipo 2** e identificadores estables entre cargas.
 
**Stack:** Python · DuckDB · Splink · Faker · SQL · pytest
 
## Hoja de ruta
 
- [x] **Parte 01** — [Cédula ecuatoriana: validación y generación módulo 10](docs/01-cedula-modulo-10.md)
- [x] **Parte 02** — [Datos sintéticos de 5 instituciones con errores controlados](docs/02-datos-sinteticos.md)
- [x] **Parte 03** — [Capas bronze y silver en DuckDB: carga y normalización](docs/03-bronze-silver-duckdb.md)
- [x] **Parte 04** — [Reglas deterministas para los casos fáciles](docs/04-reglas-deterministas.md)
- [x] **Parte 05** — [Modelo probabilístico con Splink (Fellegi-Sunter + EM)](docs/05-splink-probabilistico.md)
- [x] **Parte 06** — [Clustering con restricción cannot-link y cola de revisión](docs/06-clustering-cannot-link-revision.md)
- [x] **Parte 07** — [Golden record: supervivencia, IDs estables y SCD Tipo 2](docs/07-golden-record-scd2.md)
- [x] **Parte 08** — [Evaluación contra la verdad conocida y reportes](docs/08-evaluacion.md)
- [ ] Parte 09 — Resultados finales y conclusiones
 
## Cómo probar lo que hay hasta ahora
 
```bash
python -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m golden_record.run_all      # datos + lote 1 + lote 2, con reportes en reportes/
pytest
```
 