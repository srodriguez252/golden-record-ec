# Parte 06 — Clustering con restricción cannot-link y cola de revisión

## De pares a personas

Las partes 04 y 05 producen **pares**: "el registro A y el B son la misma persona". Pero
el golden record necesita **grupos**: todos los registros de una persona juntos. Si A=B y
B=C, entonces A, B y C son una sola persona aunque nunca se hayan comparado A y C.

Eso es encontrar las **componentes conexas** de un grafo (registros = nodos, pares =
aristas), y la estructura clásica para hacerlo es **union-find**:

- `buscar(x)`: sigue los punteros `padre` hasta la raíz del grupo. Con **compresión de
  caminos**, cada nodo recorrido queda apuntando directo a la raíz y la próxima búsqueda es
  inmediata.
- `unir(a, b)`: cuelga la raíz de un grupo debajo de la del otro.

Procesar las ~50 000 aristas toma una fracción de segundo. La raíz siempre es el
`record_id` menor, así que el id de cada grupo es **determinista**: la misma entrada da los
mismos grupos en cada ejecución.

## El problema de la transitividad: los gemelos

La transitividad es también el punto débil. En la parte 05 vimos que los falsos positivos
eran gemelos. Este es el caso real que más se repite en la cola:

| Registro | Fuente | Cédula | Nombre | Nacimiento |
|---|---|---|---|---|
| RC-0017005 | RC | 0218869550 | LÓPEZ JIMÉNEZ ROSA ELIZABETH | 2018-04-24 |
| RC-0017006 | RC | 0219616919 | LÓPEZ JIMÉNEZ MARTINA | 2018-04-24 |
| MSP-0014403 | MSP | *(vacía)* | LOPEZ JIMENEZ ROSA | 2018-04-24 |

Los tres registros tienen la misma dirección en Guaranda. La atención del MSP sin
cédula es de Rosa, pero también se parece muchísimo a Martina: mismos apellidos, misma
fecha, mismo cantón, misma dirección. Splink le da probabilidad 1,0 con las dos. Si se
aceptan ambas aristas, la transitividad **fusiona a las dos hermanas en una sola persona**.
Subir el umbral no lo arregla, porque las dos aristas son igual de fuertes.

## La restricción cannot-link

La solución es estructural. Cada registro puede tener una **cédula ancla**: una cédula
válida en la que confiamos mucho, porque viene del Registro Civil o porque aparece en 2 o
más registros. Cada grupo del union-find lleva el conjunto de anclas de sus registros, y la
regla es:

> **Nunca se unen dos grupos que tienen cédulas ancla distintas.**

En el ejemplo, la atención del MSP se une primero al grupo de Rosa. Cuando llega la arista
hacia Martina, los grupos tienen anclas distintas (0218869550 y 0219616919): la arista se
**bloquea** y va a la cola de revisión, donde una persona confirma que son dos gemelas.

Dos detalles que importan:

- **El orden de las aristas.** Primero las deterministas, luego las decisiones humanas y al
  final Splink, de mayor a menor probabilidad. Así la evidencia más fuerte decide primero
  a qué grupo pertenece cada registro.
- **Una cédula sin ancla no restringe.** Una cédula que aparece una sola vez y no viene del
  Registro Civil puede ser un error de digitación, así que no se usa para bloquear.

## Medido contra la verdad (lote 1)

Métricas de pares, contando todos los pares que quedan dentro de cada grupo (adelanto de la
parte 08):

| Etapa | Precisión | Recall | Pares falsos | Grupos con 2+ personas |
|---|---:|---:|---:|---:|
| Solo reglas | 1,0000 | 0,8627 | 0 | 0 |
| Reglas + Splink, **sin** restricción | 0,9820 | 0,9994 | 894 | 121 |
| Reglas + Splink, **con** cannot-link | **0,9992** | **0,9994** | **39** | **11** |

De los 121 grupos mezclados sin restricción, **118 eran gemelos**. La restricción elimina
el 96 % de los pares falsos **sin perder recall**: es la mejora más grande del proyecto y
la que vale la pena contar en una entrevista.

Quedan 11 grupos mezclados: casi todos gemelos donde uno de los dos no está en el Registro
Civil, así que no tiene cédula ancla y la restricción no puede actuar.

## La cola de revisión manual

Va a revisión todo par que no se pudo decidir solo:

| Motivo | Lote 1 |
|---|---:|
| conflicto de cédulas ancla (aristas bloqueadas) | 380 |
| probabilidad en la franja dudosa (0,50 a 0,95) | 174 |
| **total** | **554** |

Cada fila trae lo que una persona necesita para decidir: las dos fuentes, cédulas, nombres
y fechas **originales** (no los normalizados) y una línea de evidencia en lenguaje claro,
armada con los `gamma_*` de Splink: `cédula faltante, nombre parecido, fecha igual`. La
cola se guarda en `gold.cola_revision` y en `reportes/cola_revision_lote_N.csv`, que se
puede abrir en Excel.

Las decisiones van a `gold.decisiones_revision` y **persisten entre lotes**: un par que
alguien marcó como `DISTINTA` nunca vuelve a enlazarse, y uno marcado como
`MISMA_PERSONA` se convierte en arista para siempre.

## El revisor también se equivoca

Para medir el efecto de trabajar la cola, `revisor_simulado.py` decide con la verdad
conocida y se equivoca a propósito en el 2 % de los casos. En producción, esa tabla la
llenaría una persona desde una interfaz.

En el lote 1 resolvió 554 pares con 11 errores. Algunos de esos errores dicen que dos
gemelas son la misma persona. Si las decisiones humanas pudieran saltarse la restricción,
un error de un revisor fusionaría a dos personas con cédula propia. Por eso **la
restricción también aplica a las decisiones humanas**: esos casos no se fusionan, se
**escalan a corrección de cédula** (`reportes/escalados_correccion_cedula_lote_N.csv`). En
un registro real, dos cédulas válidas para "la misma persona" las resuelve el Registro
Civil, no el equipo de datos.

| Lote | Pares en cola | Decisiones | Escalados |
|---|---:|---|---:|
| 1 | 554 | 535 distinta, 19 misma persona | 4 |
| 2 | 122 | 106 distinta, 16 misma persona | 4 |

Un resultado honesto: en el lote 1 la revisión **baja un poco** la precisión (0,9992 →
0,9990) porque los errores humanos que no chocan con un ancla sí se aplican. La revisión
humana no es gratis; se mide como cualquier otra etapa.

## Cómo probarlo

```bash
python -m golden_record.pipeline --lote 1 --simular-revision
python -m golden_record.pipeline --lote 2 --simular-revision
pytest
```

Sin `--simular-revision` la cola queda `PENDIENTE` y los grupos finales son los
automáticos. `tests/test_linking.py` prueba el union-find (transitividad e id
determinista), la restricción contra gemelos, el orden de las aristas, que una decisión
humana no rompa la restricción, el umbral, las decisiones que agregan y quitan aristas, y
el revisor simulado.

**Siguiente parte:** el golden record: un registro por persona con los mejores valores de
cada fuente, ids estables entre lotes e historial con SCD Tipo 2.
