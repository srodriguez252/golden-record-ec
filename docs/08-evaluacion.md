# Parte 08 — Evaluación contra la verdad conocida y reportes
 
## Por qué una parte solo para medir
 
Hasta ahora cada documento adelantaba alguna cifra calculada a mano. Esta parte convierte
la evaluación en código: cada corrida del pipeline termina midiéndose contra la verdad
conocida de la parte 02 y deja un reporte en `reportes/metricas_lote_N.md` (y su versión
JSON). Así cualquier cambio futuro (un umbral, una regla, otro nivel en Splink) se puede
comparar con números, no con intuición.
 
La verdad (`data/verdad/`) se lee **solo** aquí y en el revisor simulado. El pipeline
nunca la usa para decidir.
 
## Métricas de pares
 
Es la forma estándar de medir *entity resolution*. Un **par de registros** es positivo si
pertenecen a la misma persona real. Si una persona tiene 3 registros, hay 3 pares que
deberían estar juntos (A-B, A-C, B-C).
 
- **Precisión** = pares que el sistema juntó y eran de la misma persona / todos los pares
  que juntó. Baja cuando se **fusionan personas distintas**.
- **Recall** = pares que el sistema juntó correctamente / todos los pares que debía juntar.
  Baja cuando una persona queda **partida en varios grupos**.
- **F1**: la media armónica de las dos.
- **Personas resueltas al 100 %**: todos sus registros en un solo grupo que no contiene a
  nadie más. Es la métrica más exigente y la más fácil de explicar a alguien de negocio.
 
Fusionar es peor que partir. Si dos personas comparten un golden record, una puede cobrar
el bono de la otra; si una persona queda partida, aparece dos veces y alguien lo nota en
una revisión. Por eso el diseño prioriza la precisión.
 
## Qué mide `evaluate.py`
 
| Función | Pregunta que responde |
|---|---|
| `metricas_pares` | ¿cuánto acierta cada etapa? |
| `recall_por_error` | ¿qué tipo de error de digitación se nos escapa más? |
| `falsos_positivos_por_relacion` | ¿a quién fusionamos por error: gemelos, hermanos u homónimos? |
| `exactitud_golden` | ¿el golden record tiene la cédula, el nombre y la fecha correctos? |
 
El pipeline calcula las métricas para **cuatro variantes** de los grupos, para ver cuánto
aporta cada etapa: solo reglas, reglas + Splink sin restricción, con restricción
*cannot-link*, y con la revisión manual. Además hace un **barrido del umbral** de Splink
entre 0,50 y 0,999. `reporte.py` arma con todo eso un Markdown legible.
 
Un ajuste en `linking.py`: las variantes "sin revisión" ahora ignoran **todas** las
decisiones humanas, también las `DISTINTA`. Antes esas decisiones se seguían aplicando y
hacían ver al barrido mejor de lo que es.
 
## Resultados (lote 2, acumulado: 55 262 registros, 19 802 personas)
 
| Etapa | Precisión | Recall | F1 | Falsos + | Falsos − | Personas al 100 % |
|---|---:|---:|---:|---:|---:|---:|
| Solo reglas deterministas | 1,0000 | 0,8638 | 0,9269 | 0 | 8 415 | 83,6 % |
| + Splink, sin restricción | 0,9825 | 0,9992 | 0,9908 | 1 097 | 47 | 98,6 % |
| + restricción cannot-link | 0,9995 | 0,9993 | 0,9994 | 31 | 46 | 99,8 % |
| + revisión manual | **0,9996** | **0,9995** | **0,9995** | 27 | 33 | **99,9 %** |
 
Cuatro lecturas:
 
1. **Las reglas no fallan, pero se quedan cortas:** pierden el 14 % de los pares.
2. **Splink recupera casi todo**, pero sin restricción paga con más de mil pares falsos.
3. **La restricción cannot-link es la mejora más grande:** de 1 097 a 31 pares falsos, sin
   perder recall. Los que quedan son gemelos sin cédula ancla.
4. **La revisión manual cierra la brecha**, aunque en el lote 1 bajó un poco la precisión
   (0,9992 → 0,9990) por los errores del revisor simulado.
 
### Barrido del umbral
 
| Umbral | Precisión | Recall | Falsos + | Falsos − |
|---:|---:|---:|---:|---:|
| 0,50 | 0,9996 | 0,9995 | 27 | 31 |
| 0,95 | 0,9996 | 0,9992 | 23 | 47 |
| 0,999 | 0,9996 | 0,9970 | 23 | 186 |
 
Con la restricción activa, **el umbral casi no mueve la precisión**: los falsos positivos
que quedan no dependen de la probabilidad, sino de la falta de cédula ancla. Subir el
umbral solo cuesta recall. Ese es un argumento fuerte para resolver los problemas con
estructura (la restricción) y no con umbrales más altos.
 
### Recall por tipo de error (lote 2)
 
Los errores que más se escapan son `fecha_anio` (98,5 %) y `nombre_typo` (99,5 %). Los de
cédula quedan sobre 99,6 %, y `ced_sin_cero` se recupera al 100 % porque se corrige en
silver. Los pares sin ningún error se enlazan siempre.
 
### Exactitud del golden record (lote 2)
 
| | Correcto |
|---|---:|
| cédula, cuando alguna fuente la tiene | 100 % |
| fecha de nacimiento | 99,8 % |
| nombre (mismas palabras) | 98,8 % |
| registro completo (los tres a la vez) | 98,4 % |
 
## Ejecución completa
 
`run_all.py` corre el proyecto desde cero: borra la base, genera los datos y procesa los
dos lotes con revisión simulada. Tarda alrededor de un minuto.
 
```bash
python -m golden_record.run_all
pytest
```
 
`tests/test_evaluate.py` prueba las métricas con casos chicos calculables a mano (resultado
perfecto, un registro perdido, dos personas fusionadas), el recall por error, la detección
de gemelos y que el reporte se escriba.
 
**Siguiente parte:** el cierre: README final con resultados, reportes publicados y
conclusiones.
 