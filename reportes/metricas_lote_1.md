# Métricas — lote 1

Registros acumulados: **48,439** · personas reales: **18,955** ·
clusters: **18,954** · pares reales a enlazar: **48,781**

## Precisión y recall por etapa (pares de registros)

| etapa                                               |   precisión |   recall |     F1 |   falsos + |   falsos − |   personas resueltas 100% |
|:----------------------------------------------------|------------:|---------:|-------:|-----------:|-----------:|--------------------------:|
| Solo reglas deterministas                           |      1      |   0.8627 | 0.9263 |          0 |       6700 |                    0.852  |
| Deterministas + Splink, sin restricción cannot-link |      0.982  |   0.9994 | 0.9906 |        894 |         31 |                    0.9864 |
| Deterministas + Splink + restricción cannot-link    |      0.9992 |   0.9994 | 0.9993 |         39 |         31 |                    0.998  |
| Con revisión manual de la cola                      |      0.999  |   0.9994 | 0.9992 |         47 |         28 |                    0.9981 |

## Barrido del umbral de auto-match de Splink (con restricción, sin revisión manual)

|   umbral |   precision |   recall |     f1 |   falsos_positivos |   falsos_negativos |
|---------:|------------:|---------:|-------:|-------------------:|-------------------:|
|    0.5   |      0.9988 |   0.9995 | 0.9992 |                 58 |                 23 |
|    0.8   |      0.9988 |   0.9995 | 0.9992 |                 58 |                 23 |
|    0.9   |      0.9992 |   0.9994 | 0.9993 |                 41 |                 28 |
|    0.95  |      0.9992 |   0.9994 | 0.9993 |                 39 |                 31 |
|    0.99  |      0.9993 |   0.9992 | 0.9992 |                 35 |                 39 |
|    0.999 |      0.9993 |   0.9988 | 0.9991 |                 32 |                 60 |

## Recall por tipo de error inyectado

Un par cuenta para un tipo de error si alguno de sus dos registros lo tiene.

| error              |   pares |   recall |
|:-------------------|--------:|---------:|
| fecha_anio         |    1022 |   0.9824 |
| ced_digito         |     918 |   0.9935 |
| ced_transposicion  |    1901 |   0.9953 |
| nombre_typo        |    3341 |   0.9958 |
| ced_faltante       |    4164 |   0.9959 |
| nombre_incompleto  |    7417 |   0.9977 |
| nombre_orden       |    1974 |   0.998  |
| fecha_dia_mes      |     828 |   0.9988 |
| telefono_distinto  |   13934 |   0.9991 |
| direccion_distinta |   19257 |   0.9991 |
| ced_sin_cero       |    1164 |   1      |
| sin_error          |   14371 |   1      |

## Falsos positivos: ¿a quién fusionó por error?

| relacion   |   pares_de_personas_fusionadas |
|:-----------|-------------------------------:|
| gemelos    |                             13 |

## Cola de revisión manual

Pares pendientes: **554** · por motivo: {'conflicto de cédulas ancla': 380, 'probabilidad en franja dudosa': 174} · decisiones: {'DISTINTA': 535, 'MISMA_PERSONA': 19} ·
escalados a corrección de cédula (el revisor dijo "misma persona" pero las cédulas ancla difieren): **4**

## Exactitud del golden record

|   golden_evaluados |   golden_sin_cedula_en_fuentes |   cedula_correcta |   cedula_correcta_si_hay |   nombre_correcto |   fecha_correcta |   registro_completo_correcto |
|-------------------:|-------------------------------:|------------------:|-------------------------:|------------------:|-----------------:|-----------------------------:|
|              18954 |                            154 |            0.9919 |                        1 |            0.9823 |           0.9968 |                       0.9733 |

## Movimientos del golden record en este lote

|   golden_activos |   NUEVO |
|-----------------:|--------:|
|            18954 |   18954 |
