# Parte 04 — Reglas deterministas para los casos fáciles

## Por qué empezar con reglas

Antes de entrenar un modelo conviene preguntarse cuánto se resuelve con una regla simple y
explicable. En un registro social, la mayoría de los registros de una misma persona traen
**la misma cédula, bien digitada**. Esos casos no necesitan probabilidad: basta una regla.
Además, las reglas sirven de **línea base**: el modelo de la parte 05 tiene que demostrar
que aporta algo por encima de ellas.

## Las dos reglas

Un par de registros se enlaza si tiene la **misma cédula válida** (pasa módulo 10) y además:

| Regla | Condición extra | Qué cubre |
|---|---|---|
| `D1_cedula_y_fecha` | misma fecha de nacimiento | el caso normal |
| `D2_cedula_y_nombre` | nombre casi idéntico: Jaro-Winkler ≥ 0,92 sobre `nombre_ordenado` | fecha con día y mes invertidos o año equivocado |

Todo está en un solo `SELECT` en `deterministic.py`, que genera la tabla
`silver.pares_deterministas` (una fila por par, con la regla que lo enlazó).

### Por qué la cédula sola no basta

Podría parecer suficiente con "misma cédula = misma persona", pero una cédula con un error
de transposición puede caer, por casualidad, en la cédula válida de **otra** persona (la
parte 01 midió que el 1,7 % de las transposiciones pasan el módulo 10). Por eso la regla
exige una segunda evidencia independiente: la fecha o el nombre. Si la cédula coincide pero
el nombre y la fecha no, el par **no** se enlaza aquí; lo decidirá el modelo probabilístico
o una persona en la cola de revisión.

### Por qué la cédula tiene que ser válida

Dos registros con la misma cédula **inválida** comparten un error, no una identidad. No se
enlazan por regla.

### Jaro-Winkler y `nombre_ordenado`

Jaro-Winkler mide la similitud entre dos textos de 0 a 1 y premia que coincida el inicio.
Se aplica sobre `nombre_ordenado` (parte 03), así no importa si una institución invirtió
nombres y apellidos:

| Nombre A | Nombre B | Jaro-Winkler |
|---|---|---|
| `ANA LOPEZ MARIA PEREZ` | `ANA LOPEZ MARIA PERES` (typo) | 0,98 → enlaza |
| `ANA LOPEZ MARIA PEREZ` | `ANA LOPEZ PEREZ` (sin segundo nombre) | 0,93 → enlaza |
| `ANA LOPEZ MARIA PEREZ` | `LOPEZ LUIS VERA ZAMBRANO` | 0,66 → no enlaza |

El umbral 0,92 es deliberadamente alto: en esta etapa preferimos perder un enlace antes que
crear uno falso.

### Pares, no grupos

Las reglas producen **pares** (`record_id_l < record_id_r`, cada par una sola vez). Si una
persona tiene tres registros con la misma cédula, salen tres pares. Convertir pares en
grupos de personas es trabajo de la parte 06 (union-find).

## Resultado

```
python -m golden_record.pipeline --lote 1
> Reglas deterministas
  {'D1_cedula_y_fecha': 40647, 'D2_cedula_y_nombre': 1371}
```

Comparando con la verdad (adelanto de la evaluación de la parte 08), sobre el lote 1:

- **Precisión: 100 %.** Los 42 018 pares enlazados son de la misma persona.
- **Recall a nivel de pares: 86 %.** Hay 48 781 pares verdaderos y las reglas encuentran 42 018.

Los que se pierden explican por qué hace falta el resto del proyecto:

| Motivo | Pares verdaderos | Enlazados por reglas |
|---|---:|---:|
| Misma cédula válida | 42 160 | 42 018 |
| A uno de los dos le falta la cédula (MSP, MTDH) | 4 164 | 0 |
| Cédulas distintas por error de digitación | 2 456 | 0 |

Los 142 pares con misma cédula válida que no se enlazan tienen error en el nombre **y** en
la fecha a la vez: la regla es conservadora a propósito.

**Conclusión:** las reglas no se equivocan, pero se quedan cortas. Todo registro sin cédula
o con la cédula mal digitada queda fuera, y en un registro social esos son justamente los
casos que importan (personas atendidas sin documento, formularios llenados a mano).

En el lote 2 el conteo crece a 51 552 y 1 744 porque silver contiene los dos lotes y las
reglas comparan todo contra todo: un registro nuevo puede enlazarse con uno del lote 1.

## Cómo probarlo

```bash
python -m golden_record.pipeline --lote 1
pytest
```

`tests/test_deterministic.py` cubre cada regla con registros escritos a mano: D1, D2 con
día y mes invertidos, nombres invertidos, cédula inválida, misma cédula con otra persona,
cédula vacía y que cada par aparezca una sola vez.

**Siguiente parte:** el modelo probabilístico con Splink, que compara cédula, nombre, fecha
y contacto con distintos niveles de similitud y aprende cuánto pesa cada uno.