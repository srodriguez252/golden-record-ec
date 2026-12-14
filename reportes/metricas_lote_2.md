# Métricas — lote 2

Registros acumulados: **55,262** · personas reales: **19,802** ·
clusters: **19,807** · pares reales a enlazar: **61,793**

## Precisión y recall por etapa (pares de registros)

| etapa                                               |   precisión |   recall |     F1 |   falsos + |   falsos − |   personas resueltas 100% |
|:----------------------------------------------------|------------:|---------:|-------:|-----------:|-----------:|--------------------------:|
| Solo reglas deterministas                           |      1      |   0.8638 | 0.9269 |          0 |       8415 |                    0.8357 |
| Deterministas + Splink, sin restricción cannot-link |      0.9825 |   0.9992 | 0.9908 |       1097 |         47 |                    0.986  |
| Deterministas + Splink + restricción cannot-link    |      0.9995 |   0.9993 | 0.9994 |         31 |         46 |                    0.9983 |
| Con revisión manual de la cola                      |      0.9996 |   0.9995 | 0.9995 |         27 |         33 |                    0.9987 |

## Barrido del umbral de auto-match de Splink (con restricción, sin revisión manual)

|   umbral |   precision |   recall |     f1 |   falsos_positivos |   falsos_negativos |
|---------:|------------:|---------:|-------:|-------------------:|-------------------:|
|    0.5   |      0.9996 |   0.9995 | 0.9995 |                 27 |                 31 |
|    0.8   |      0.9996 |   0.9994 | 0.9995 |                 27 |                 40 |
|    0.9   |      0.9996 |   0.9993 | 0.9995 |                 23 |                 43 |
|    0.95  |      0.9996 |   0.9992 | 0.9994 |                 23 |                 47 |
|    0.99  |      0.9996 |   0.9991 | 0.9994 |                 23 |                 57 |
|    0.999 |      0.9996 |   0.997  | 0.9983 |                 23 |                186 |

## Recall por tipo de error inyectado

Un par cuenta para un tipo de error si alguno de sus dos registros lo tiene.

| error              |   pares |   recall |
|:-------------------|--------:|---------:|
| fecha_anio         |    1352 |   0.9852 |
| nombre_typo        |    4283 |   0.9949 |
| ced_faltante       |    5284 |   0.996  |
| ced_transposicion  |    2374 |   0.9962 |
| ced_digito         |    1104 |   0.9964 |
| nombre_incompleto  |    9561 |   0.9975 |
| mudanza            |    3283 |   0.9982 |
| nombre_orden       |    2555 |   0.9988 |
| telefono_distinto  |   18646 |   0.999  |
| fecha_dia_mes      |     986 |   0.999  |
| direccion_distinta |   24709 |   0.9991 |
| ced_sin_cero       |    1377 |   1      |
| sin_error          |   17138 |   1      |

## Falsos positivos: ¿a quién fusionó por error?

| relacion   |   pares_de_personas_fusionadas |
|:-----------|-------------------------------:|
| gemelos    |                              7 |

## Cola de revisión manual

Pares pendientes: **122** · por motivo: {'conflicto de cédulas ancla': 85, 'probabilidad en franja dudosa': 37} · decisiones: {'DISTINTA': 106, 'MISMA_PERSONA': 16} ·
escalados a corrección de cédula (el revisor dijo "misma persona" pero las cédulas ancla difieren): **4**

## Exactitud del golden record

|   golden_evaluados |   golden_sin_cedula_en_fuentes |   cedula_correcta |   cedula_correcta_si_hay |   nombre_correcto |   fecha_correcta |   registro_completo_correcto |
|-------------------:|-------------------------------:|------------------:|-------------------------:|------------------:|-----------------:|-----------------------------:|
|              19807 |                             87 |            0.9956 |                        1 |            0.9882 |           0.9981 |                       0.9835 |

## Movimientos del golden record en este lote

|   golden_activos |   ACTUALIZADO |   NUEVO |   DIVIDIDO |
|-----------------:|--------------:|--------:|-----------:|
|            19807 |          3407 |     847 |          6 |
