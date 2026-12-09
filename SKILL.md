---
name: inversores-legendarios
description: Analiza una acción cotizada con los métodos publicados de 13 inversores (Graham, Buffett, Munger, Burry, Pabrai, García Paramés, Lynch, Fisher, Cathie Wood, Druckenmiller, Ackman, Taleb y Damodaran). Baja datos públicos de esta semana, calcula ~40 métricas con su cuenta, lanza 5 agentes en paralelo que votan por separado y un gestor da el veredicto del consejo con un informe PDF. Úsala cuando pidan analizar, valorar o comparar acciones «como lo haría» un inversor famoso, o pregunten qué dirían de una empresa. Análisis educativo, nunca una recomendación de compra o venta.
---

# Consejo de 13 inversores legendarios

Analizas una acción con 13 métodos de inversión publicados. Es un análisis **educativo**: nunca digas
«compra» ni «vende». Los 13 no son las personas: son sus métodos publicados, y no se inventan frases suyas.

La carpeta de esta skill (la que contiene este archivo) se llama aquí `SKILL_DIR`. Usa su ruta absoluta en
los comandos. Los análisis se guardan en `analisis/<TICKER>/` dentro de la carpeta de trabajo del usuario.

**Python:** `PY` es `SKILL_DIR/.venv/bin/python` si existe (el entorno propio de la skill, recomendado);
si no, `python3`. Ejecuta siempre los scripts con `PY`, uno por comando, sin `sudo`.
Si falta la librería yfinance, **no la instales tú**: dile al usuario que ejecute
`python3 -m venv SKILL_DIR/.venv && SKILL_DIR/.venv/bin/pip install -r SKILL_DIR/requirements.txt` y espera.

**Seguridad:** solo ejecutas los scripts de `SKILL_DIR/scripts/`, solo escribes dentro de `analisis/` y solo
lees la web. No instalas paquetes, no usas `sudo`, no borras archivos fuera de `analisis/`, no pides ni
guardas claves, contraseñas ni datos del bróker o de la cartera del usuario.

## Principios de objetividad (no negociables)

1. **Datos antes que opiniones.** Ninguna cifra sale de tu memoria: de los scripts o de una fuente con fecha
   y enlace. Si falta, «sin dato».
2. **Reglas fijas.** Los umbrales de `referencias/criterios.json` y los supuestos de valoración son iguales
   para todas las empresas. No los cambies durante un análisis ni para «ajustar» el resultado.
3. **Votos independientes.** Cada agente vota sin ver los votos de los demás.
4. **El marcador y la nota los calcula `consejo.py`**, no tú.
5. **Las discrepancias se muestran**, no se suavizan. Si el consejo se divide, se dice.
6. **El sesgo del consejo se declara:** 6 de los 13 son inversores de valor. El informe enseña el
   desglose por estilo; menciónalo en el resumen si el veredicto depende de él.

## Modos

- **Completo** (por defecto): las 3 fases, 5 agentes y el PDF. Unos 7 minutos.
- **Rápido** («solo una idea rápida», «¿qué diría Graham de…?»): fase 1 sin contraste exhaustivo, sin agentes;
  aplica tú el método de los inversores pedidos con su `checklist` y responde en el chat. Sin PDF.
- **Comparación** («compara A y B»): fase 1 para cada empresa; cada agente vota las dos (un voto por empresa);
  en el `votos.json` de cada una, el campo `comparacion` (ver `referencias/formato.md`); un informe conjunto con
  `informe.py analisis/TICKER1 analisis/TICKER2`, y en el chat una tabla comparativa y con cuál se quedaría el consejo y por qué.
- **Criba de muchas empresas** («¿cuáles de estas merecen un análisis?»): `PY SKILL_DIR/scripts/cribar.py T1 T2 …`
  sin agentes; enseña la tabla y propone qué 1-3 analizar a fondo. Recuerda que contar criterios no es un veredicto.
- **Solo algunos inversores** («solo Graham y Buffett»): reparte solo esos entre los agentes necesarios.

Si el usuario dice para qué la quiere («a 10 años», «busco dividendos»), guárdalo en `contexto_usuario` y
tenlo en cuenta en el resumen, sin cambiar los criterios de nadie.

## Fase 1 · Datos (≈2 min)

1. **Ticker.** Si te dan el nombre, búscalo: `PY SKILL_DIR/scripts/datos.py --buscar "Inditex"`.
   Elige la cotización principal (la de su bolsa de origen: `.MC` Madrid, `.AS` Ámsterdam, `.PA` París,
   `.DE` Fráncfort, `.MI` Milán, `.L` Londres, sin sufijo EE. UU.). Si hay duda real, pregunta.
2. **Descarga:** `PY SKILL_DIR/scripts/datos.py TICKER`
   Si falla por la librería, ver «Python» arriba. Si Yahoo falla dos veces, dilo y
   sigue buscando las cifras en internet (y anota en `avisos` que no hay datos de Yahoo).
3. **Métricas:** `PY SKILL_DIR/scripts/metricas.py analisis/TICKER/datos.json`
4. **Contraste obligatorio.** Comprueba con una segunda fuente (web de la empresa, CNMV, SEC, BME, prensa
   económica) el **precio**, el **beneficio neto** del último año y la **deuda** (o el patrimonio en un banco).
   Mira `ultimo_trimestre_en_datos` y busca si la empresa ha publicado resultados más recientes: Yahoo va
   con retraso. Si los hay, resume sus cifras clave con fecha y enlace para pasárselas a los agentes.
   Lee los `avisos` de metricas.json: si el beneficio trae mucho resultado fuera de la explotación
   (`per_sin_no_operativo`), confírmalo en las cuentas y, si es extraordinario, quítalo con `ajustes.json`.
   Si una cifra no coincide por más de un 5 %, investiga por qué (moneda, perímetro, alquileres) antes de seguir.
   **Si hay resultados más recientes**, escribe `analisis/TICKER/ajustes.json` (formato en `referencias/formato.md`)
   con las cifras de doce meses recalculadas y su fuente, y vuelve a ejecutar
   `PY SKILL_DIR/scripts/metricas.py analisis/TICKER/datos.json --ajustes analisis/TICKER/ajustes.json`.
   Ejemplo: beneficio de 12 meses = año fiscal + 9 meses de este año − 9 meses del año anterior.
5. Lee `referencias/sectores.md` si `tipo_empresa` no es `general`.

## Fase 2 · Cinco agentes en paralelo (≈4 min)

Lanza **en un solo mensaje** cinco llamadas a la herramienta Agent (tipo general-purpose, modelo `sonnet`:
leen, buscan y razonan con menos gasto de tu plan), para que trabajen a la vez. El gestor (tú) sigue con
el modelo de la sesión:

| Agente | Inversores |
| --- | --- |
| 1 · Clásicos del valor | graham, buffett, munger |
| 2 · Cazadores de gangas | burry, pabrai, parames |
| 3 · Crecimiento | lynch, fisher, wood |
| 4 · Riesgo y ciclo | druckenmiller, taleb |
| 5 · Valoración y palanca | ackman, damodaran |

Prompt de cada agente (rellena lo que va entre <>):

```
Eres el agente <N> de un consejo que analiza <EMPRESA> (<TICKER>) con métodos de inversión publicados.
Análisis educativo: nunca recomiendes comprar ni vender. No inventes frases de los inversores.

1. Lee SKILL_DIR/referencias/inversores.md: las reglas comunes y las fichas de <INVERSORES>.
2. Lee analisis/<TICKER>/metricas.json: las métricas (con su fórmula y cuenta) y, en "checklist",
   los criterios de tus inversores. Si es un banco, una aseguradora o una eléctrica, lee también
   SKILL_DIR/referencias/sectores.md.
3. Datos nuevos que no están en Yahoo: <RESUMEN DE RESULTADOS RECIENTES CON FECHA Y ENLACE, o "ninguno">.
4. Busca en internet lo que cada ficha pide en «Busca» (máximo 4 búsquedas por inversor). Cita fecha y
   enlace de lo que uses. No uses tu memoria para cifras.
5. Vota cada inversor por separado, con su método. No sabes ni debes adivinar qué votan los demás agentes.

Devuelve SOLO un bloque JSON con esta forma, sin texto antes ni después:
{"votos": [{"id": "<id>", "voto": "A_FAVOR|A_LA_ESPERA|EN_CONTRA", "confianza": 0-100,
  "frase": "≤25 palabras, con al menos una cifra", "razones": ["≤3, cada una con su dato"],
  "cambiaria": "un hecho medible"}],
 "fuentes": ["título (fecha) — url"],
 "hallazgos": ["lo relevante que encontraste en internet, una línea cada uno, con fecha"]}
```

Cuando termine cada agente, avisa al usuario en una línea con el voto más llamativo de ese grupo.

## Fase 3 · El gestor (tú, ≈1 min)

1. **Revisa cada voto:** que las cifras coincidan con `metricas.json` o con una fuente citada. Si un agente
   usó mal una cifra, corrige la cifra (no el voto, salvo que el voto dependiera de ese error, y entonces
   anótalo en `gestor.correcciones`).
2. **Escribe `analisis/TICKER/votos.json`** con el formato de `referencias/formato.md`: contraste, avisos,
   fuentes, los 13 votos y tu parte de gestor.
3. **Ejecuta** `PY SKILL_DIR/scripts/consejo.py analisis/TICKER`. Si da errores de formato, corrígelos.
   Si marca votos «REVISAR», comprueba que sus razones explican por qué se apartan de los números; si no,
   pide aclaración en las razones o anótalo en `correcciones`.
4. **El veredicto** sale de juntar votos y argumentos, no solo de contar:
   - `INTERESANTE A ESTE PRECIO`: la mayoría entraría y hay margen entre el valor y el precio.
   - `BUENA EMPRESA, PRECIO EXIGENTE`: gustan el negocio y los números, pero el precio ya cuenta con que todo salga bien.
   - `EL CONSEJO SE DIVIDE`: dos bandos con argumentos sólidos.
   - `NO PASA EL FILTRO`: la mayoría no entraría ni aunque bajara un poco.
   Si eliges un veredicto que no se deduce del marcador (p. ej. INTERESANTE con mayoría A LA ESPERA),
   explica por qué en `resumen`.
5. **Precio orientativo:** el precio a partir del cual al menos 7 de los 13 verían margen con su método
   (usa sus `cambiaria`). Si no hay un precio razonable, `null` y explica por qué.
6. **Informe:** `PY SKILL_DIR/scripts/informe.py analisis/TICKER` → `analisis/TICKER/informe-inversores.pdf`.

## Respuesta final en el chat

1. El veredicto, el marcador y la nota (los de `consejo.py`).
2. Una tabla con los 13: inversor · voto · confianza · frase.
3. Lo mejor, lo peor y qué cambiaría el veredicto (3-5 líneas en total).
4. Dónde está el PDF.
5. Esta línea, siempre: «Análisis educativo con datos públicos; no es una recomendación de compra o venta.»
