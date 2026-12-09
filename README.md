# Consejo de 13 inversores legendarios · skill para Claude Code

Analiza una acción cotizada con los métodos publicados de 13 inversores: Graham, Buffett, Munger, Burry, Pabrai,
García Paramés, Lynch, Fisher, Cathie Wood, Druckenmiller, Ackman, Taleb y Damodaran. Baja datos públicos de
esta semana, calcula unas 40 métricas con su cuenta, lanza 5 agentes que votan por separado y un gestor da
el veredicto del consejo con un informe PDF.

> **No es asesoramiento financiero** ni una recomendación de compra o venta. Es un análisis educativo con
> datos públicos. Los 13 no son las personas: es el método que cada una ha publicado. En bolsa se puede
> perder dinero; antes de invertir, infórmate o consulta a un asesor registrado (en España, en la CNMV).

## Cómo garantiza la objetividad

| Riesgo de sesgo | Qué hace la skill |
| --- | --- |
| Cifras inventadas o de memoria | Todas salen de un script o de una fuente con fecha y enlace; si falta, «sin dato». |
| Datos desactualizados | Contraste obligatorio de precio, beneficio y deuda con una segunda fuente; los resultados recién publicados entran en las métricas con `ajustes.json`, siempre con su fuente. |
| Noticias sin confirmar | Una noticia solo cuenta para el voto si la da una fuente oficial o dos medios distintos. |
| Criterios ajustados a la conclusión | Umbrales fijos en `referencias/criterios.json`, iguales para todas las empresas. |
| Un agente influye en otro | Cada agente vota sin ver los votos de los demás. |
| El gestor maquilla el resultado | El marcador y la nota los calcula `scripts/consejo.py` con una fórmula pública. |
| Votos que contradicen los números | `consejo.py` los marca y el gestor tiene que explicarlos. |
| El consejo no está equilibrado | 6 de 13 son inversores de valor: el informe enseña el resultado por estilo. |
| Precisión falsa en la valoración | Tres escenarios y el crecimiento que descuenta el precio, con todos los supuestos a la vista. |

## Qué necesitas

- **Claude Code** (incluido en los planes de pago de Claude, desde Pro).
- **Python 3.9 o posterior** y la librería `yfinance` (en un entorno propio de la skill, paso 3).
- Para el PDF: **Chrome, Edge, Brave o Chromium**. Sin ninguno, deja un HTML que puedes imprimir como PDF.
- No hace falta ninguna clave ni cuenta de datos.

## Instalación paso a paso

### 1. Descarga la skill
Desde GitHub: botón **Code → Download ZIP** y descomprímelo. O con git:

```bash
git clone https://github.com/USUARIO/REPOSITORIO.git
```

### 2. Cópiala en la carpeta de skills de Claude
La carpeta que copias tiene que llamarse exactamente `inversores-legendarios` y tener dentro `SKILL.md`.

- **Mac:** en el Finder pulsa ⌘⇧G, escribe `~/.claude/skills` y pega la carpeta. Si `skills` no existe, créala.
- **Windows:** pega la carpeta en `C:\Users\TU_USUARIO\.claude\skills\` (créala si no existe).
- **Linux:** `~/.claude/skills/`.

### 3. Crea el entorno de Python de la skill (recomendado)
Así yfinance se instala solo para la skill y no toca las librerías que ya tengas:

```bash
python3 -m venv ~/.claude/skills/inversores-legendarios/.venv
```
```bash
~/.claude/skills/inversores-legendarios/.venv/bin/pip install -r ~/.claude/skills/inversores-legendarios/requirements.txt
```

La skill usa ese entorno si existe; si no, usa `python3`. En Windows la ruta es `.venv\Scripts\python.exe`.

### 4. Comprueba que funciona

```bash
cd ~/.claude/skills/inversores-legendarios && .venv/bin/python -m unittest discover tests
```

Tiene que acabar en `OK`. Después abre Claude Code y escribe `/skills`: debe aparecer `inversores-legendarios`.
Si no aparece, cierra Claude Code y vuelve a abrirlo.

### 5. Criba sin gastar uso de Claude (opcional)
Revisa muchas empresas solo con Python y elige cuáles analizar a fondo:

```bash
mkdir -p ~/Bolsa && cd ~/Bolsa && ~/.claude/skills/inversores-legendarios/.venv/bin/python ~/.claude/skills/inversores-legendarios/scripts/cribar.py ITX.MC SAN.MC IBE.MC ASML.AS NVDA
```

Enseña PER, P/VC, ROE, deuda, caja libre, precio frente al valor y cuántos criterios cumple cada grupo de
inversores, y guarda la tabla en `analisis/criba-FECHA.csv`. Contar criterios no es el veredicto del consejo.

## Uso

1. Crea una carpeta para tus análisis (por ejemplo «Bolsa») y abre Claude Code en ella.
2. Escribe una orden:

```
/inversores-legendarios Analiza Inditex. ¿Qué dirían de ella los 13 inversores?
/inversores-legendarios Compara Santander y BBVA. ¿Con cuál se quedaría el consejo?
/inversores-legendarios ¿Qué diría Graham de Iberdrola? Solo una idea rápida.
/inversores-legendarios Compara Inditex y H&M.
/inversores-legendarios Analiza ASML para tenerla 10 años.
```

La primera vez, Claude Code te pide permiso para buscar en internet, leer páginas, escribir en la carpeta y
ejecutar `python3`. Antes de aceptar «no volver a preguntar», puedes leer `SKILL.md` y la carpeta `scripts/`:
son texto y Python legibles, no hacen nada más que lo que describen.

El resultado queda en `analisis/<TICKER>/`: `datos.json`, `metricas.json`, `votos.json`, `consejo.json` e
`informe-inversores.pdf`.
Al comparar dos empresas, además, `analisis/informe-comparacion-TICKER1-TICKER2.pdf` con una página que las
pone lado a lado. Los 5 agentes trabajan con el modelo Sonnet para gastar menos de tu plan; el gestor usa el
modelo de tu sesión.

## Cómo leer el veredicto

| Veredicto | Significa |
| --- | --- |
| INTERESANTE A ESTE PRECIO | La mayoría entraría y hay margen entre lo que podría valer y lo que cuesta. |
| BUENA EMPRESA, PRECIO EXIGENTE | Gustan el negocio y los números, pero el precio ya cuenta con que todo salga bien. |
| EL CONSEJO SE DIVIDE | Dos bandos con buenos argumentos: lee por qué. |
| NO PASA EL FILTRO | La mayoría no entraría ni aunque bajara un poco. |

- **Nota (0-100):** Σ(puntos × confianza) / Σ confianza × 100, con A FAVOR = 1, A LA ESPERA = 0,5 y EN CONTRA = 0.
- **Valor prudente, base y optimista:** descuento de flujos a 10 años (9 % de descuento, 2 % de crecimiento final).
  En bancos, por su ROE; en eléctricas no se calcula. Es una referencia, no una cifra exacta.
- **Crecimiento que descuenta el precio:** lo que tendría que crecer la caja libre 5 años para justificar el precio de hoy.
- **Precio orientativo:** desde dónde al menos 7 de los 13 verían margen. No es un precio objetivo.

## Estructura

```
inversores-legendarios/
├── SKILL.md                 instrucciones para Claude (fases, agentes, gestor)
├── referencias/
│   ├── inversores.md        los 13 métodos, qué buscan y su fuente publicada
│   ├── criterios.json       umbrales numéricos fijos y supuestos de valoración
│   ├── sectores.md          bancos, aseguradoras, eléctricas, cíclicas, alquileres
│   └── formato.md           formato de votos.json, ajustes.json y comparaciones
├── scripts/
│   ├── datos.py             descarga de Yahoo Finance → datos.json
│   ├── metricas.py          métricas, valoración y checklist → metricas.json (acepta --ajustes)
│   ├── consejo.py           valida los votos, marcador y nota → consejo.json
│   ├── informe.py           informe HTML y PDF (una empresa o la comparación de dos)
│   └── cribar.py            criba de muchas empresas sin agentes → tabla y CSV
└── tests/test_metricas.py   pruebas de las fórmulas
```

## Personalizar

- **Cambiar un umbral:** edita `referencias/criterios.json`. Hazlo antes de analizar, nunca para cambiar un resultado.
- **Añadir un inversor:** añade su ficha en `referencias/inversores.md`, sus criterios en `criterios.json` y
  repártelo a un agente en `SKILL.md`.

## Limitaciones

- Yahoo Finance es una fuente pública pero no oficial y va con retraso respecto a los resultados publicados.
- Gasta bastante uso del plan: 5 agentes con búsquedas web. Para una idea rápida, pide un solo inversor.
- No sirve para fondos ni ETF. Con empresas pequeñas, recién salidas o sin beneficios, faltan datos.

## Créditos

Incorpora ideas de la skill de Víctor Corral (MIT): el archivo de ajustes, los agentes con Sonnet, la regla de
noticias y la comparación en el informe, reescritas para este código. Idea inspirada en [ai-hedge-fund](https://github.com/virattt/ai-hedge-fund) (MIT),
[market-sages](https://github.com/hyhmrright/market-sages) (MIT) y la guía de Víctor Corral. Código escrito
desde cero. Licencia MIT.
