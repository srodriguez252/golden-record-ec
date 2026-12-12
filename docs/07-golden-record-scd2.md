# Parte 07 — Golden record: supervivencia, IDs estables y SCD Tipo 2
 
## Qué es el golden record
 
Después de la parte 06 cada persona es un **grupo de registros**, y esos registros no
coinciden entre sí: uno trae un typo en el apellido, otro la fecha con día y mes invertidos,
otro no tiene cédula. El golden record es **una sola fila por persona** con el mejor valor
de cada atributo, un **identificador propio** que no cambia entre cargas y el **historial**
de cómo cambiaron sus datos. Es la tabla que consumiría un programa social para saber a
quién atiende.
 
Todo está en `golden.py` y se guarda en el esquema `gold`:
 
| Tabla | Contenido |
|---|---|
| `gold.dim_ciudadano` | la dimensión SCD Tipo 2: una fila por versión de cada persona |
| `gold.xref_registro_golden` | qué `golden_id` tiene hoy cada registro de origen |
| `gold.xref_historial` | lo mismo, guardado por lote |
| `gold.eventos_golden` | bitácora: NUEVO, ACTUALIZADO, FUSIONADO, DIVIDIDO |
 
## 1. Supervivencia: el mejor valor de cada atributo
 
Hay dos tipos de atributo y cada uno tiene su regla:
 
**Identidad** (cédula, nombre, fecha de nacimiento, sexo): **votación**. Gana el valor que
más registros repiten. Si empatan, gana el de la fuente más confiable, según
`PRIORIDAD_FUENTE` en `config.py`: Registro Civil, IESS, MINEDEC, MTDH y MSP. La votación
funciona porque los errores son minoría: si 4 registros dicen `1990-03-12` y uno dice
`1990-12-03`, gana la fecha correcta sin necesidad de saber cuál está mal.
 
El nombre tiene tres trucos:
 
- **Se vota sobre `nombre_ordenado`.** Un registro con nombres y apellidos invertidos vota
  por la misma variante que los demás.
- **Desempates en cascada:** que venga del Registro Civil, que sea la variante más completa
  (perder un segundo nombre es más común que inventarlo) y que no tenga palabras rarísimas.
- **La rareza delata los typos.** Se cuenta cuántas veces aparece cada palabra en todo el
  padrón. `MENDOZA` aparece miles de veces; `MEENDOZA` aparece una. Entre dos variantes
  empatadas, gana la que no tiene esa palabra rara. Así se corrigen incluso typos **del
  propio Registro Civil**, que también se equivoca (0,5 % de sus registros en la parte 02).
 
Una vez elegida la variante, el orden «nombres / apellidos» lo pone el registro de la fuente
más confiable.
 
**Contacto** (cantón, dirección, teléfono): **el dato más reciente** no nulo, según
`fecha_registro`. Para contactar a alguien sirve su último teléfono, no el más votado.
 
Cada golden lleva además `n_registros`, `fuentes` y una **confianza**: `ALTA` si tiene una
cédula válida del Registro Civil, `MEDIA` si tiene cédula pero no del RC, `BAJA` si no
tiene ninguna cédula válida.
 
## 2. IDs estables entre lotes
 
Cada vez que corre el pipeline, union-find arma los grupos desde cero y el id de cada grupo
(`cluster_id`) puede cambiar. Pero un sistema que consume el golden record necesita un id
que **no cambie**: el `golden_id` (`GR-0001686`).
 
`asignar_golden_ids` lo resuelve mirando qué `golden_id` tenían, en la carga anterior, los
registros de cada grupo nuevo:
 
| Situación | Qué pasa |
|---|---|
| El grupo trae registros de un solo golden anterior | hereda ese `golden_id` |
| **Fusión:** trae registros de dos o más | se queda el que aporta más registros; los otros se cierran como `FUSIONADO` y apuntan al sobreviviente |
| **División:** un golden anterior quedó repartido | lo conserva el grupo que se lleva más registros; el resto recibe un id nuevo con evento `DIVIDIDO` |
| Solo registros nuevos | `golden_id` nuevo, evento `NUEVO` |
 
La asignación es *greedy*: se ordenan los pares (grupo, golden anterior) por cuántos
registros comparten y se asigna de mayor a menor, sin repetir.
 
## 3. SCD Tipo 2: el historial
 
La dimensión `gold.dim_ciudadano` es una **Slowly Changing Dimension de Tipo 2**: cuando
cambia un atributo no se sobrescribe la fila, se **cierra** la versión vigente y se
**inserta** una nueva. Cada versión tiene `fecha_inicio`, `fecha_fin` y `es_actual`.
 
- **Atributos tipo 2** (versionan): cédula, nombres, apellidos, fecha, sexo, cantón,
  dirección, teléfono. Para detectar cambios se compara un `hash_diff` (md5 de todos ellos)
  en vez de columna por columna.
- **Atributos tipo 1** (se sobrescriben en la versión vigente): `n_registros`, `fuentes`,
  `confianza`. Que llegue un registro más no es un cambio en la persona.
 
El orden de las operaciones importa: primero se actualizan los tipo 1 donde el hash no
cambió, luego se cierran las versiones con hash distinto (`fecha_fin` = día anterior al
proceso), después se insertan las versiones nuevas y por último se cierran los fusionados.
Las fechas de proceso de cada lote están en `config.FECHA_PROCESO_LOTE`.
 
Un ejemplo real del lote 2, una mudanza:
 
| golden_id | canton | direccion | telefono | fecha_inicio | fecha_fin | es_actual |
|---|---|---|---|---|---|---|
| GR-0001686 | ESMERALDAS | AV UNIVERSITARIA 1104 Y ESPEJO | 0933978503 | 2025-07-01 | 2025-12-31 | false |
| GR-0001686 | JIPIJAPA | AV 25 DE JULIO 2321 Y ROCAFUERTE | 0983132989 | 2026-01-01 | 9999-12-31 | true |
 
## Resultado
 
```
Lote 1: {'golden_activos': 18954, 'NUEVO': 18954}
Lote 2: {'golden_activos': 19807, 'ACTUALIZADO': 3407, 'NUEVO': 847, 'DIVIDIDO': 6}
```
 
En el lote 2 hubo **3 407 versiones nuevas**: en 3 291 cambió la dirección o el teléfono
(993 de ellas con cambio de cantón, mudanzas) y en 286 cambió algún atributo de identidad,
porque llegaron registros nuevos que inclinaron una votación.
 
Las **6 divisiones** merecen atención: en los 6 casos eran **gemelos** que el lote 1 había
fusionado. Con los registros nuevos del lote
2 apareció evidencia que los separó, y el sistema lo registró como `DIVIDIDO` en vez de
perder el historial. En 5 de los 6 la separación quedó perfecta.
 
Calidad contra la verdad, sobre los 19 807 golden activos:
 
| Atributo | Correcto |
|---|---:|
| cédula (cuando alguna fuente la tiene) | 100 % |
| fecha de nacimiento | 99,8 % |
| nombre completo (mismas palabras) | 98,8 % |
 
Hay 87 golden sin cédula válida (confianza `BAJA`): personas que solo aparecen en registros
sin cédula o con la cédula mal digitada.
 
## Cómo probarlo
 
```bash
python -m golden_record.pipeline --lote 1 --simular-revision
python -m golden_record.pipeline --lote 2 --simular-revision
pytest
```
 
`tests/test_golden.py` prueba la asignación de ids (nuevo, fusión, división), la
supervivencia con un caso armado a mano (votación de nombre invertido y fecha, orden del
Registro Civil, contacto más reciente, confianza) y corre **dos lotes completos** sobre 1 500
personas para verificar el SCD Tipo 2: una sola versión vigente por persona, versiones
cerradas el día antes del lote 2 y más del 99 % de ids conservados.
 
**Siguiente parte:** la evaluación completa contra la verdad conocida, con reportes por
etapa, por tipo de error y barrido de umbrales.
