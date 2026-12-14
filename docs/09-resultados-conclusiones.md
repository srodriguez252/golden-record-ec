# Parte 09 — Resultados finales y conclusiones
 
## Qué se construyó
 
Un pipeline completo de resolución de entidades sobre datos que imitan a los de un registro
social ecuatoriano:
 
1. **Datos sintéticos** de 20 000 personas en 5 instituciones, con 12 tipos de error
   controlados y casos difíciles a propósito (homónimos, gemelos, hermanos).
2. **Bronze y silver** en DuckDB: cinco esquemas distintos llevados a uno solo y
   normalizados.
3. **Reglas deterministas** para los casos inequívocos.
4. **Splink** (Fellegi-Sunter entrenado con EM, sin etiquetas) para el resto.
5. **Union-find con restricción cannot-link** y una **cola de revisión manual**.
6. **Golden record** con supervivencia, ids estables y **SCD Tipo 2**.
7. **Evaluación** automática contra la verdad conocida en cada corrida.
 
En esta parte se publican los reportes de las dos corridas (`reportes/`) y el proyecto pasa
a la versión 1.0.0.
 
## Resultados finales
 
### Por etapa
 
| Etapa | Lote 1: P | Lote 1: R | Lote 2: P | Lote 2: R |
|---|---:|---:|---:|---:|
| Solo reglas | 1,0000 | 0,8627 | 1,0000 | 0,8638 |
| + Splink, sin restricción | 0,9820 | 0,9994 | 0,9825 | 0,9992 |
| + cannot-link | 0,9992 | 0,9994 | 0,9995 | 0,9993 |
| + revisión manual | 0,9990 | 0,9994 | **0,9996** | **0,9995** |
 
### Cola de revisión
 
| | Lote 1 | Lote 2 |
|---|---:|---:|
| Pares en cola | 554 | 122 |
| … por conflicto de cédulas ancla | 380 | 85 |
| … por probabilidad dudosa | 174 | 37 |
| Escalados a corrección de cédula | 4 | 4 |
 
La cola del lote 2 es más de cuatro veces más chica: las decisiones del lote 1 persisten y esos
pares no vuelven.
 
### Golden record
 
| | Lote 1 | Lote 2 |
|---|---:|---:|
| Golden activos | 18 954 | 19 807 |
| Cédula correcta (si alguna fuente la tiene) | 99,99 % | 99,99 % |
| Fecha correcta | 99,7 % | 99,8 % |
| Nombre correcto | 98,2 % | 98,8 % |
| Registro completo correcto | 97,3 % | 98,4 % |
| Movimientos | 18 954 nuevos | 847 nuevos · 3 407 actualizados · 6 divididos |
 
La calidad del golden **mejora con el segundo lote**: más registros por persona dan
votaciones más sólidas.
 
## Conclusiones
 
**1. Las reglas son la línea base, no la solución.** Una regla bien pensada (cédula válida
más una segunda evidencia) tiene precisión perfecta y se explica en una frase. Pero pierde
el 14 % de los pares, y son justamente los registros más difíciles: personas atendidas sin
documento o con el número mal escrito.
 
**2. Un modelo probabilístico se entrena sin etiquetas, pero hay que leer sus pesos.**
Splink aprendió solo que una cédula a un dígito de distancia es casi tan buena evidencia
como una idéntica. También aprendió un peso absurdo (−25,6) para "cantón distinto" porque en
el lote 1 nadie se muda. La métrica final no lo delataba; mirar los pesos sí.
 
**3. Los errores más caros son estructurales, y se arreglan con estructura.** Los falsos
positivos no eran homónimos sino gemelos unidos por transitividad. Ningún umbral los
separaba. Una restricción de dominio (dos cédulas confiables distintas son dos personas)
eliminó el 97 % de los pares falsos sin perder recall, y después el umbral dejó de importar
para la precisión.
 
**4. La revisión humana es una etapa más y se mide.** El revisor simulado se equivoca en el
2 % de los casos y casi todos sus errores son gemelos. Aplicarle la misma restricción
convierte esos errores en casos escalados, que es lo que haría una institución real: dos
cédulas válidas para "la misma persona" las resuelve el Registro Civil.
 
**5. Un golden record sin historial no sirve en producción.** Los ids estables y el SCD
Tipo 2 permiten que otro sistema confíe en el `golden_id`, y que una corrección (como las 6
divisiones del lote 2) quede registrada en vez de romper referencias.

 