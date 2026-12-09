#!/usr/bin/env python3
"""Genera el informe del consejo (HTML y, si hay navegador, PDF).

Uso:
    python3 informe.py analisis/ITX.MC

Necesita metricas.json, votos.json y consejo.json en la carpeta (consejo.json lo crea consejo.py).
Para el PDF busca Chrome, Edge, Brave o Chromium; si no encuentra ninguno, deja el HTML
para imprimirlo como PDF desde cualquier navegador.
"""
import html
import json
import os
import platform
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from metricas import fmt  # noqa: E402

ETIQUETA = {"A_FAVOR": "A FAVOR", "A_LA_ESPERA": "A LA ESPERA", "EN_CONTRA": "EN CONTRA"}
CLASE = {"A_FAVOR": "favor", "A_LA_ESPERA": "espera", "EN_CONTRA": "contra"}


def e(x):
    return html.escape(str(x)) if x is not None else ""


def lista(items):
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items or []) + "</ul>"


def valor_txt(valor, unidad):
    if valor is None:
        return "sin dato"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, str):
        return valor
    dec = 1 if unidad in ("%", "% anual", "puntos") else 2
    u = "" if unidad in ("veces", "sí/no", "acciones", "fecha") else f" {unidad}"
    sufijo = "x" if unidad == "veces" else ""
    return f"{fmt(valor, dec)}{sufijo}{u}"


def grafico_valor(met, precio, mon):
    """Barras horizontales: valor prudente, base y optimista frente al precio de hoy."""
    filas = [("Prudente", met.get("valor_prudente", {}).get("valor"), "#c0504d"),
             ("Base", met.get("valor_base", {}).get("valor"), "#5b6573"),
             ("Optimista", met.get("valor_optimista", {}).get("valor"), "#3d8b4f"),
             ("Precio hoy", precio, "#1d232b")]
    filas = [f for f in filas if isinstance(f[1], (int, float)) and f[1] > 0]
    if len(filas) < 2:
        return ""
    maximo = max(v for _, v, _ in filas) * 1.15
    ancho, alto_fila = 520, 28
    partes = []
    for i, (nombre, v, color) in enumerate(filas):
        y = i * alto_fila + 4
        w = v / maximo * (ancho - 110)
        partes.append(f'<text x="0" y="{y + 15}" font-size="11">{nombre}</text>'
                      f'<rect x="90" y="{y}" width="{w:.1f}" height="18" rx="3" fill="{color}"/>'
                      f'<text x="{96 + w:.1f}" y="{y + 14}" font-size="11" font-weight="600">{fmt(v)} {e(mon)}</text>')
    xp = 90 + precio / maximo * (ancho - 110)
    alto = len(filas) * alto_fila + 8
    partes.append(f'<line x1="{xp:.1f}" y1="0" x2="{xp:.1f}" y2="{alto}" stroke="#1d232b" stroke-dasharray="3 3"/>')
    return f'<svg width="{ancho}" height="{alto}" xmlns="http://www.w3.org/2000/svg" font-family="Helvetica, Arial">{"".join(partes)}</svg>'


CSS = """
@page { size: A4; margin: 16mm 15mm; }
* { box-sizing: border-box; }
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; color: #1d232b; font-size: 10.5pt; line-height: 1.45; margin: 0; }
.pagina { page-break-after: always; }
.pagina:last-child { page-break-after: auto; }
h1 { font-size: 26pt; margin: 0 0 4px; letter-spacing: -0.5px; }
h2 { font-size: 15pt; margin: 0 0 10px; padding-bottom: 6px; border-bottom: 2px solid #1d232b; }
h3 { font-size: 11pt; margin: 14px 0 4px; }
.sub { color: #5b6573; font-size: 10pt; }
.veredicto { margin: 28px 0 18px; padding: 18px 20px; border-radius: 6px; background: #f1f4f8; border-left: 6px solid #1d232b; }
.veredicto .t { font-size: 18pt; font-weight: 700; }
.marcador { display: flex; gap: 10px; margin: 14px 0; }
.marcador div { flex: 1; text-align: center; padding: 10px; border-radius: 6px; }
.marcador b { display: block; font-size: 22pt; }
.favor { background: #e3f3e6; color: #1e6b33; }
.espera { background: #fbf1d9; color: #82590a; }
.contra { background: #f9e1e0; color: #962a26; }
.nota { background: #eceff3; color: #1d232b; }
table { width: 100%; border-collapse: collapse; font-size: 8pt; margin: 6px 0 10px; }
th, td { text-align: left; padding: 2px 5px; border-bottom: 1px solid #dde2e8; vertical-align: top; }
th { background: #f1f4f8; font-weight: 600; }
td.num { text-align: right; white-space: nowrap; }
.ok { color: #1e6b33; font-weight: 700; } .no { color: #962a26; font-weight: 700; } .nd { color: #8a93a0; }
.rejilla { column-count: 2; column-gap: 10px; }
.voto { border: 1px solid #dde2e8; border-radius: 6px; padding: 6px 8px; margin-bottom: 6px; break-inside: avoid; font-size: 8.5pt; line-height: 1.35; }
.voto .cab { display: flex; justify-content: space-between; align-items: baseline; }
.voto .chip { font-size: 8.5pt; font-weight: 700; padding: 2px 8px; border-radius: 10px; }
.voto .frase { font-style: italic; margin: 4px 0; }
.voto ul { margin: 2px 0 2px 18px; padding: 0; }
.dos { display: flex; gap: 16px; } .dos > div { flex: 1; }
.aviso { font-size: 8.5pt; color: #5b6573; border-top: 1px solid #dde2e8; padding-top: 8px; margin-top: 18px; }
.peq { font-size: 8.5pt; color: #5b6573; }
"""


def construir(m, votos, consejo):
    met = m["metricas"]
    g = votos.get("gestor", {})
    mc = consejo["marcador"]
    mon = m.get("moneda") or ""
    precio = m["precio"]
    p = []

    # 1 · Portada
    p.append(f"""<section class="pagina">
<div class="sub">Consejo de 13 inversores · análisis educativo</div>
<h1>{e(m['nombre'])}</h1>
<div class="sub">{e(m['ticker'])} · {e(m.get('sector'))} / {e(m.get('industria'))} · precio {fmt(precio['valor'])} {e(mon)} (cierre del {e(precio['fecha'])})</div>
<div class="veredicto"><div class="sub">Veredicto del consejo</div><div class="t">{e(g.get('veredicto'))}</div>
<p>{e(g.get('resumen'))}</p></div>
<div class="marcador">
<div class="favor"><b>{mc['A_FAVOR']}</b>a favor</div>
<div class="espera"><b>{mc['A_LA_ESPERA']}</b>a la espera</div>
<div class="contra"><b>{mc['EN_CONTRA']}</b>en contra</div>
<div class="nota"><b>{consejo['nota']}</b>nota sobre 100</div></div>
<p class="peq">Nota = {e(consejo['formula_nota'])}.</p>
<h3>Por estilo</h3>
<table><tr><th>Estilo</th><th>A favor</th><th>A la espera</th><th>En contra</th></tr>
<tr><td>Inversores de valor (Graham, Buffett, Munger, Burry, Pabrai, Paramés)</td><td>{consejo['por_estilo']['valor']['A_FAVOR']}</td><td>{consejo['por_estilo']['valor']['A_LA_ESPERA']}</td><td>{consejo['por_estilo']['valor']['EN_CONTRA']}</td></tr>
<tr><td>El resto (crecimiento, ciclo, riesgo, valoración)</td><td>{consejo['por_estilo']['otros']['A_FAVOR']}</td><td>{consejo['por_estilo']['otros']['A_LA_ESPERA']}</td><td>{consejo['por_estilo']['otros']['EN_CONTRA']}</td></tr></table>
<p class="peq">{e(consejo['aviso_sesgo'])}</p>
<div class="aviso">No es asesoramiento financiero ni una recomendación de compra o venta. Los trece no son las personas: es el método que cada una ha publicado, aplicado con datos públicos. Datos de {e(m['fuente'])}, descargados el {e(m['fecha_descarga'])}. En bolsa se puede perder dinero.</div>
</section>""")

    # 2 · Lo que dice el gestor
    precio_or = g.get("precio_orientativo")
    p.append(f"""<section class="pagina"><h2>Lo que dice el gestor</h2>
<div class="dos"><div><h3>Lo mejor</h3>{lista(g.get('lo_mejor'))}</div><div><h3>Lo peor</h3>{lista(g.get('lo_peor'))}</div></div>
<h3>Riesgos</h3>{lista(g.get('riesgos'))}
<h3>Qué cambiaría el veredicto</h3>{lista(g.get('que_cambiaria'))}
<h3>Precio orientativo</h3>
<p>{('A partir de <b>' + fmt(precio_or) + ' ' + e(mon) + '</b> la mayoría vería margen de seguridad con su método. ') if isinstance(precio_or, (int, float)) else ''}{e(g.get('precio_orientativo_razon'))}</p>
<p class="peq">No es un precio objetivo ni una orden de compra.</p>
{('<h3>Correcciones del gestor</h3>' + lista(g.get('correcciones'))) if g.get('correcciones') else ''}
{('<h3>Votos que chocaban con sus criterios (revisados)</h3>' + lista(consejo['votos_a_revisar'])) if consejo['votos_a_revisar'] else ''}
{('<h3>Para lo que lo quieres</h3><p>' + e(votos.get('contexto_usuario')) + '</p>') if votos.get('contexto_usuario') else ''}
</section>""")

    # 3 · Lo que pide cada uno
    filas = []
    for c in m["checklist"]:
        for i, cr in enumerate(c["criterios"]):
            marca = {True: '<span class="ok">✓</span>', False: '<span class="no">✗</span>', None: '<span class="nd">–</span>'}[cr["cumple"]]
            umbral = ("sí" if cr["umbral"] else "no") if cr["op"] == "es" else f"{cr['op']} {fmt(cr['umbral'], 1)}"
            quien = f"<b>{e(c['nombre'])}</b><br><span class='peq'>{c['cumple']} de {c['con_dato']}</span>" if i == 0 else ""
            filas.append(f"<tr><td>{quien}</td><td>{e(cr['texto'])}</td><td class='num'>{umbral}</td>"
                         f"<td class='num'>{valor_txt(cr['valor'], cr['unidad'])}</td><td>{marca}</td></tr>")
    p.append(f"""<section class="pagina"><h2>Lo que pide cada uno</h2>
<p class="peq">Criterios numéricos fijos, iguales para todas las empresas (referencias/criterios.json). ✓ cumple · ✗ no cumple · – sin dato o no aplica. Cada inversor vota también con lo que no sale en los números.</p>
<table><tr><th>Inversor</th><th>Criterio</th><th>Pide</th><th>Valor</th><th></th></tr>{''.join(filas)}</table></section>""")

    # 4-5 · Los 13 votos
    tarjetas = []
    nombres = {c["id"]: c["nombre"] for c in m["checklist"]}
    for v in votos["votos"]:
        tarjetas.append(f"""<div class="voto"><div class="cab"><b>{e(nombres.get(v['id'], v['id']))}</b>
<span class="chip {CLASE[v['voto']]}">{ETIQUETA[v['voto']]} · confianza {v['confianza']}</span></div>
<div class="frase">«{e(v['frase'])}»</div>{lista(v.get('razones'))}
<div class="peq">Cambiaría si: {e(v.get('cambiaria'))}</div></div>""")
    p.append(f"""<section class="pagina"><h2>Los 13 votos</h2><div class="rejilla">{''.join(tarjetas)}</div></section>""")

    # 6 · Valoración
    vb = met.get("valor_base", {})
    gi = met.get("crecimiento_implicito", {})
    p.append(f"""<section class="pagina"><h2>Cuánto podría valer</h2>
<div class="marcador">
<div class="contra"><b>{fmt(met['valor_prudente']['valor'])}</b>prudente</div>
<div class="nota"><b>{fmt(met['valor_base']['valor'])}</b>base</div>
<div class="favor"><b>{fmt(met['valor_optimista']['valor'])}</b>optimista</div>
<div class="espera"><b>{fmt(precio['valor'])}</b>precio hoy</div></div>
{grafico_valor(met, precio['valor'], mon)}
<p class="peq">La línea discontinua marca el precio de hoy: a su izquierda, el valor queda por debajo del precio.</p>
<p><b>Método:</b> {e(vb.get('formula'))}. {e(vb.get('nota'))}</p>
<p class="peq">{e(vb.get('cuenta'))}</p>
<h3>El crecimiento que descuenta el precio</h3>
<p>{('Para que el precio de hoy tenga sentido, la caja libre tendría que crecer un <b>' + fmt(gi.get('valor'), 1) + ' % al año</b> los próximos cinco años. Las ventas han crecido un ' + fmt(met['crecimiento_ventas']['valor'], 1) + ' % al año.') if gi.get('valor') is not None else e(gi.get('nota') or 'No se calcula para este tipo de empresa.')}</p>
<p class="peq">Un cambio pequeño en los supuestos mueve mucho el valor: es una referencia, no una cifra exacta. Supuestos: descuento {m['parametros_valoracion']['tasa_descuento'] * 100:.0f} %, crecimiento final {m['parametros_valoracion']['crecimiento_final'] * 100:.0f} %, iguales para todas las empresas.</p>
</section>""")

    # 7 · Datos y fuentes
    claves = ["precio", "capitalizacion", "valor_empresa", "ventas_12m", "beneficio_12m", "fcf_12m", "bpa", "vcpa", "per", "pvc",
              "numero_graham", "roe_medio", "roic_medio", "margen_explotacion", "margen_neto", "crecimiento_ventas", "crecimiento_bpa",
              "peg", "deuda_neta", "deuda_neta_ebitda", "fcf_yield", "ev_ebit", "rentabilidad_dividendo", "cambio_acciones",
              "caida_desde_maximo", "maxima_caida_5a", "volatilidad", "crecimiento_ventas_trimestre", "aceleracion_ventas", "categoria_lynch"]
    filas = "".join(f"<tr><td>{e(k.replace('_', ' '))}</td><td class='num'>{valor_txt(met[k]['valor'], met[k]['unidad'])}</td>"
                    f"<td class='peq'>{e(met[k]['formula'])}<br>{e(met[k]['cuenta'])}</td></tr>" for k in claves if k in met)
    contraste = "".join(f"<tr><td>{e(c.get('dato'))}</td><td>{e(c.get('yahoo'))}</td><td>{e(c.get('otra_fuente'))}</td>"
                        f"<td>{'✓' if c.get('coincide') else '✗'}</td><td class='peq'>{e(c.get('fuente'))}</td></tr>"
                        for c in votos.get("contraste", []))
    avisos = m.get("avisos", []) + votos.get("avisos", [])
    fuentes = votos.get("fuentes", [])
    p.append(f"""<section class="pagina"><h2>Datos, cuentas y fuentes</h2>
<h3>Contraste con una segunda fuente</h3>
<table><tr><th>Dato</th><th>Yahoo</th><th>Otra fuente</th><th></th><th>Fuente</th></tr>{contraste}</table>
<h3>Métricas principales</h3>
<table><tr><th>Métrica</th><th>Valor</th><th>Fórmula y cuenta</th></tr>{filas}</table>
{('<h3>Avisos</h3>' + lista(avisos)) if avisos else ''}
{('<h3>Fuentes consultadas</h3>' + lista(fuentes)) if fuentes else ''}
<div class="aviso">Datos de {e(m['fuente'])}, descargados el {e(m['fecha_descarga'])}; cuentas de los últimos {m['anos_de_cuentas']} años fiscales y trimestres disponibles. Métricas sin dato: {e(', '.join(m['metricas_sin_dato']) or 'ninguna')}.</div>
</section>""")

    return "".join(p)


def documento(titulo, cuerpo):
    return f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>{e(titulo)}</title><style>{CSS}</style></head><body>{cuerpo}</body></html>"


def pagina_comparacion(analisis):
    """Una tabla con las dos (o más) empresas lado a lado y el texto de comparación del gestor."""
    claves = [("Veredicto", lambda m, v, c: e(v.get("gestor", {}).get("veredicto"))),
              ("Marcador (favor · espera · contra)", lambda m, v, c: f"{c['marcador']['A_FAVOR']} · {c['marcador']['A_LA_ESPERA']} · {c['marcador']['EN_CONTRA']}"),
              ("Nota sobre 100", lambda m, v, c: str(c["nota"])),
              ("Precio", lambda m, v, c: f"{fmt(m['precio']['valor'])} {e(m.get('moneda'))}"),
              ("Valor base", lambda m, v, c: valor_txt(m["metricas"]["valor_base"]["valor"], m.get("moneda") or "")),
              ("PER", lambda m, v, c: valor_txt(m["metricas"]["per"]["valor"], "veces")),
              ("P/VC", lambda m, v, c: valor_txt(m["metricas"]["pvc"]["valor"], "veces")),
              ("ROE medio", lambda m, v, c: valor_txt(m["metricas"]["roe_medio"]["valor"], "%")),
              ("Rentabilidad por dividendo", lambda m, v, c: valor_txt(m["metricas"]["rentabilidad_dividendo"]["valor"], "%")),
              ("Precio orientativo", lambda m, v, c: valor_txt(v.get("gestor", {}).get("precio_orientativo"), m.get("moneda") or ""))]
    cab = "".join(f"<th>{e(m['nombre'])}<br><span class='peq'>{e(m['ticker'])}</span></th>" for m, _, _ in analisis)
    filas = "".join(f"<tr><td>{e(n)}</td>" + "".join(f"<td>{f(m, v, c)}</td>" for m, v, c in analisis) + "</tr>"
                    for n, f in claves)
    texto = next((v.get("comparacion") for _, v, _ in analisis if v.get("comparacion")), "")
    return f"""<section class="pagina"><div class="sub">Consejo de 13 inversores · comparación</div>
<h1>{' frente a '.join(e(m['nombre']) for m, _, _ in analisis)}</h1>
<table><tr><th></th>{cab}</tr>{filas}</table>
{('<div class="veredicto"><div class="sub">Con cuál se queda el consejo</div><p>' + e(texto) + '</p></div>') if texto else ''}
<div class="aviso">No es asesoramiento financiero ni una recomendación de compra o venta. Cada empresa tiene después su informe completo.</div>
</section>"""


def navegador():
    candidatos = []
    sistema = platform.system()
    if sistema == "Darwin":
        candidatos = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                      "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
                      "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    elif sistema == "Windows":
        for base in (os.environ.get("PROGRAMFILES", r"C:\Program Files"), os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
                     os.environ.get("LOCALAPPDATA", "")):
            candidatos += [os.path.join(base, r"Google\Chrome\Application\chrome.exe"),
                           os.path.join(base, r"Microsoft\Edge\Application\msedge.exe"),
                           os.path.join(base, r"BraveSoftware\Brave-Browser\Application\brave.exe")]
    for nombre in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
        ruta = shutil.which(nombre)
        if ruta:
            candidatos.append(ruta)
    return next((c for c in candidatos if c and os.path.exists(c)), None)


def a_pdf(ruta_html, ruta_pdf):
    nav = navegador()
    if not nav:
        return False, "No encontré Chrome, Edge, Brave ni Chromium."
    args = [nav, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={ruta_pdf}",
            "file://" + os.path.abspath(ruta_html).replace("\\", "/")]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        args.insert(1, "--no-sandbox")
    try:
        subprocess.run(args, check=True, capture_output=True, timeout=120)
    except Exception as ex:  # noqa: BLE001
        return False, f"El navegador no pudo crear el PDF: {ex}"
    return os.path.exists(ruta_pdf), ""


def main():
    carpetas = sys.argv[1:]
    if not carpetas:
        sys.exit("Uso: python3 informe.py carpeta_del_analisis [segunda_carpeta para comparar]")
    analisis = []
    for carpeta in carpetas:
        leer = lambda n: json.load(open(os.path.join(carpeta, n), encoding="utf-8"))  # noqa: E731
        try:
            analisis.append((leer("metricas.json"), leer("votos.json"), leer("consejo.json")))
        except FileNotFoundError as ex:
            sys.exit(f"Falta un archivo: {ex.filename}. Ejecuta antes metricas.py y consejo.py.")
    if len(analisis) == 1:
        m, votos, consejo = analisis[0]
        destino, titulo = carpetas[0], f"Consejo de inversores · {m['nombre']}"
        cuerpo = construir(m, votos, consejo)
        base = "informe-inversores"
    else:
        destino = os.path.dirname(os.path.abspath(carpetas[0]))
        titulo = "Consejo de inversores · " + " frente a ".join(m["nombre"] for m, _, _ in analisis)
        cuerpo = pagina_comparacion(analisis) + "".join(construir(m, v, c) for m, v, c in analisis)
        base = "informe-comparacion-" + "-".join(m["ticker"] for m, _, _ in analisis)
    ruta_html = os.path.join(destino, base + ".html")
    with open(ruta_html, "w", encoding="utf-8") as f:
        f.write(documento(titulo, cuerpo))
    ruta_pdf = os.path.join(destino, base + ".pdf")
    ok, motivo = a_pdf(ruta_html, ruta_pdf)
    if ok:
        print(f"Informe: {ruta_pdf}")
    else:
        print(f"{motivo} Informe en HTML (ábrelo y usa Imprimir → Guardar como PDF): {ruta_html}")


if __name__ == "__main__":
    main()
