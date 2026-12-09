#!/usr/bin/env python3
"""Criba varias acciones solo con Python (sin agentes ni uso de Claude) y las ordena.

Uso:
    python3 cribar.py ITX.MC SAN.MC IBE.MC ASML.AS NVDA
    python3 cribar.py --archivo mis_tickers.txt        (un ticker por línea; # para comentarios)
    python3 cribar.py ITX.MC SAN.MC --carpeta analisis --sin-descargar

Para cada ticker descarga los datos (datos.py), calcula las métricas (metricas.py) y enseña una tabla
con las cifras clave y cuántos criterios cumple cada grupo de inversores. Guarda la tabla en
analisis/criba-AAAA-MM-DD.csv para abrirla con Numbers o Excel.

Sirve para decidir qué empresas merecen el análisis completo del consejo. No vota ni da veredicto:
contar criterios cumplidos no es lo mismo que el juicio de los 13.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import date

AQUI = os.path.dirname(os.path.abspath(__file__))
GRUPOS = {1: "Valor", 2: "Gangas", 3: "Crecimiento", 4: "Riesgo/ciclo", 5: "Valoración"}


def ejecutar(script, *args):
    r = subprocess.run([sys.executable, os.path.join(AQUI, script), *args], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def fila(ruta_metricas):
    with open(ruta_metricas, encoding="utf-8") as f:
        m = json.load(f)
    v = lambda k: m["metricas"].get(k, {}).get("valor")  # noqa: E731
    por_grupo = {}
    for c in m["checklist"]:
        g = por_grupo.setdefault(c["grupo"], [0, 0])
        g[0] += c["cumple"]
        g[1] += c["con_dato"]
    total_si = sum(g[0] for g in por_grupo.values())
    total_dato = sum(g[1] for g in por_grupo.values())
    return {
        "ticker": m["ticker"], "nombre": (m["nombre"] or "")[:28], "tipo": m["tipo_empresa"],
        "precio": v("precio"), "moneda": m.get("moneda"), "per": v("per"),
        "per_sin_no_operativo": v("per_sin_no_operativo"), "pvc": v("pvc"),
        "roe_medio": v("roe_medio"), "deuda_neta_ebitda": v("deuda_neta_ebitda"), "fcf_yield": v("fcf_yield"),
        "crec_ventas": v("crecimiento_ventas"), "valor_base": v("valor_base"),
        "precio_sobre_valor_base": v("precio_sobre_valor_base"), "crec_implicito": v("crecimiento_implicito"),
        **{f"grupo_{GRUPOS[g]}": f"{s}/{d}" for g, (s, d) in sorted(por_grupo.items())},
        "criterios": f"{total_si}/{total_dato}",
        "cuota": round(total_si / total_dato * 100) if total_dato else None,
        "ultimo_trimestre": v("ultimo_trimestre_en_datos"),
        "avisos": " | ".join(m.get("avisos") or []),
    }


def n(x, dec=1):
    if x is None:
        return "—"
    if isinstance(x, (int, float)):
        return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return str(x)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tickers", nargs="*")
    p.add_argument("--archivo", help="archivo con un ticker por línea")
    p.add_argument("--carpeta", default="analisis", help="carpeta de los análisis (por defecto analisis)")
    p.add_argument("--sin-descargar", action="store_true", help="usa los datos.json que ya tengas")
    a = p.parse_args()
    tickers = [t.strip().upper() for t in a.tickers]
    if a.archivo:
        with open(a.archivo, encoding="utf-8") as f:
            tickers += [l.split("#")[0].strip().upper() for l in f if l.split("#")[0].strip()]
    if not tickers:
        p.error("indica al menos un ticker")

    filas, fallos = [], []
    for i, t in enumerate(tickers):
        carpeta = os.path.join(a.carpeta, t)
        print(f"[{i + 1}/{len(tickers)}] {t}…", flush=True)
        if not a.sin_descargar:
            ok, salida = ejecutar("datos.py", t, "--carpeta", carpeta)
            if not ok:
                fallos.append((t, salida.splitlines()[-1] if salida else "error"))
                continue
            time.sleep(1)  # no saturar a Yahoo
        ok, salida = ejecutar("metricas.py", os.path.join(carpeta, "datos.json"))
        if not ok:
            fallos.append((t, salida.splitlines()[-1] if salida else "error"))
            continue
        filas.append(fila(os.path.join(carpeta, "metricas.json")))

    filas.sort(key=lambda f: (f["cuota"] is None, -(f["cuota"] or 0)))
    print()
    cab = f"{'Ticker':<9} {'Precio':>9} {'PER':>6} {'P/VC':>6} {'ROE':>6} {'DN/EBITDA':>9} {'FCF %':>6} {'P/valor':>7} {'Criterios':>10}  Valor·Gangas·Crec·Riesgo·Valorac."
    print(cab)
    print("-" * len(cab))
    for f in filas:
        grupos = " · ".join(f.get(f"grupo_{g}", "—") for g in GRUPOS.values())
        print(f"{f['ticker']:<9} {n(f['precio'], 2):>9} {n(f['per']):>6} {n(f['pvc']):>6} {n(f['roe_medio']):>6} "
              f"{n(f['deuda_neta_ebitda']):>9} {n(f['fcf_yield']):>6} {n(f['precio_sobre_valor_base'], 2):>7} "
              f"{f['criterios'] + ' (' + n(f['cuota'], 0) + ' %)':>10}  {grupos}")
    for t, motivo in fallos:
        print(f"{t:<9} ERROR: {motivo}")
    con_aviso = [f for f in filas if f["avisos"]]
    if con_aviso:
        print("\nAvisos (revísalos antes de fiarte de la fila):")
        for f in con_aviso:
            for texto in f["avisos"].split(" | "):
                print(f"  {f['ticker']}: {texto}")

    if filas:
        os.makedirs(a.carpeta, exist_ok=True)
        destino = os.path.join(a.carpeta, f"criba-{date.today().isoformat()}.csv")
        with open(destino, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(filas[0].keys()), delimiter=";")
            w.writeheader()
            w.writerows(filas)
        print(f"\nTabla guardada en {destino}")
    print("P/valor = precio / valor base (por debajo de 1, el precio queda por debajo del valor estimado).")
    print("Contar criterios no es el veredicto del consejo: úsalo para elegir qué analizar a fondo.")


if __name__ == "__main__":
    main()
