#!/usr/bin/env python3
"""Descarga los datos públicos de una acción y los guarda en datos.json.

Uso:
    python3 datos.py ITX.MC [--carpeta analisis/ITX.MC]
    python3 datos.py --buscar "Inditex"

Fuente: Yahoo Finance a través de la librería yfinance (pública, no oficial).
No inventa nada: si un dato no está, se guarda como null y se anota en "avisos".
"""
import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone

try:
    import yfinance as yf
except ImportError:
    sys.exit("Falta la librería yfinance. Instálala con: python3 -m pip install yfinance")

# Para cada dato, los nombres de fila que usa Yahoo, en orden de preferencia.
FILAS_RESULTADOS = {
    "ventas": ["Total Revenue", "Operating Revenue"],
    "beneficio_bruto": ["Gross Profit"],
    "beneficio_explotacion": ["Operating Income", "Total Operating Income As Reported"],
    "ebit": ["EBIT"],
    "ebitda": ["EBITDA", "Normalized EBITDA"],
    "beneficio_neto": ["Net Income Common Stockholders", "Net Income"],
    "bpa_diluido": ["Diluted EPS"],
    "acciones_medias_diluidas": ["Diluted Average Shares"],
    "gasto_intereses": ["Interest Expense"],
    "impuestos": ["Tax Provision"],
    "beneficio_antes_impuestos": ["Pretax Income"],
    "resultado_no_operativo": ["Other Income Expense"],
    "tipo_impositivo": ["Tax Rate For Calcs"],
    "id": ["Research And Development"],
}
FILAS_BALANCE = {
    "patrimonio": ["Stockholders Equity", "Common Stock Equity"],
    "activo_total": ["Total Assets"],
    "deuda_total": ["Total Debt"],
    "caja": ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"],
    "deuda_neta_yahoo": ["Net Debt"],
    "arrendamientos": ["Capital Lease Obligations"],
    "capital_invertido": ["Invested Capital"],
    "acciones_emitidas": ["Ordinary Shares Number", "Share Issued"],
    "fondo_comercio_intangibles": ["Goodwill And Other Intangible Assets"],
    "activo_corriente": ["Current Assets"],
    "pasivo_corriente": ["Current Liabilities"],
}
FILAS_CAJA = {
    "flujo_operativo": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "capex": ["Capital Expenditure"],
    "flujo_caja_libre": ["Free Cash Flow"],
    "recompras": ["Repurchase Of Capital Stock", "Common Stock Payments"],
    "dividendos_pagados": ["Cash Dividends Paid", "Common Stock Dividend Paid"],
    "emision_acciones": ["Issuance Of Capital Stock", "Common Stock Issuance"],
}
CAMPOS_INFO = [
    "longName", "shortName", "sector", "industry", "country", "exchange", "currency",
    "financialCurrency", "marketCap", "enterpriseValue", "sharesOutstanding", "impliedSharesOutstanding",
    "trailingPE", "forwardPE", "trailingEps", "forwardEps", "priceToBook", "bookValue",
    "dividendRate", "dividendYield", "payoutRatio", "beta", "heldPercentInsiders",
    "heldPercentInstitutions", "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
    "returnOnEquity", "returnOnAssets", "debtToEquity", "earningsGrowth", "revenueGrowth",
    "targetMeanPrice", "numberOfAnalystOpinions", "fullTimeEmployees", "website",
    "longBusinessSummary", "mostRecentQuarter", "lastFiscalYearEnd",
]


def limpio(v):
    """Convierte a float/int/str serializable; NaN e infinitos pasan a None."""
    if v is None:
        return None
    try:
        if hasattr(v, "item"):
            v = v.item()
    except Exception:
        pass
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, (int, float, str, bool)):
        return v
    return str(v)


def tabla(df, filas, n, escala=1.0):
    """Extrae de un DataFrame de Yahoo las filas pedidas (columnas = fechas, más reciente primero)."""
    salida = {"fechas": []}
    if df is None or df.empty:
        for clave in filas:
            salida[clave] = []
        return salida
    df = df.iloc[:, :n]
    salida["fechas"] = [str(c)[:10] for c in df.columns]
    for clave, nombres in filas.items():
        serie = None
        for nombre in nombres:
            if nombre in df.index:
                serie = df.loc[nombre]
                break
        if serie is None:
            salida[clave] = [None] * len(df.columns)
        else:
            valores = []
            for v in serie:
                v = limpio(v)
                valores.append(v * escala if isinstance(v, (int, float)) and clave not in ("tipo_impositivo",) else v)
            salida[clave] = valores
    return salida


def buscar(texto):
    try:
        resultado = yf.Search(texto, max_results=8)
        citas = resultado.quotes
    except Exception as e:  # noqa: BLE001
        sys.exit(f"No se pudo buscar «{texto}»: {e}")
    lista = [
        {
            "ticker": q.get("symbol"),
            "nombre": q.get("longname") or q.get("shortname"),
            "bolsa": q.get("exchDisp") or q.get("exchange"),
            "tipo": q.get("quoteType"),
        }
        for q in citas
        if q.get("quoteType") == "EQUITY"
    ]
    print(json.dumps(lista, ensure_ascii=False, indent=2))


def tipo_cambio(desde, hacia):
    """Tipo de cambio de la moneda de las cuentas a la de cotización (1 si coinciden)."""
    if not desde or not hacia or desde == hacia:
        return 1.0, None
    par = f"{desde}{hacia}=X"
    try:
        h = yf.Ticker(par).history(period="5d")["Close"].dropna()
        if len(h):
            return float(h.iloc[-1]), par
    except Exception:  # noqa: BLE001
        pass
    return None, par


def descargar(ticker, carpeta):
    avisos = []
    t = yf.Ticker(ticker)
    try:
        info_completa = t.info or {}
    except Exception as e:  # noqa: BLE001
        info_completa = {}
        avisos.append(f"No se pudo leer la ficha de la empresa: {e}")
    info = {k: limpio(info_completa.get(k)) for k in CAMPOS_INFO}

    historia = t.history(period="5y", auto_adjust=False)
    if historia is None or historia.empty:
        sys.exit(f"Yahoo no devuelve cotizaciones para «{ticker}». Revisa el ticker (sufijo de bolsa: .MC, .PA, .AS…).")
    cierres = historia["Close"].dropna()
    ajustados = historia["Adj Close"].dropna() if "Adj Close" in historia else cierres

    # Londres cotiza en peniques (GBp): se pasa todo a libras.
    moneda = info.get("currency")
    escala_precio = 1.0
    if moneda in ("GBp", "GBX"):
        escala_precio = 0.01
        avisos.append("La acción cotiza en peniques; los precios se han pasado a libras (GBP).")
        moneda = "GBP"

    precio = float(cierres.iloc[-1]) * escala_precio
    fecha_precio = str(cierres.index[-1])[:10]

    moneda_cuentas = info.get("financialCurrency") or moneda
    if moneda_cuentas == "GBp":
        moneda_cuentas = "GBP"
    fx, par = tipo_cambio(moneda_cuentas, moneda)
    if fx is None:
        avisos.append(f"Las cuentas están en {moneda_cuentas} y la acción cotiza en {moneda}, y no se pudo leer {par}. "
                      "Las métricas por acción no son comparables con el precio.")
        fx = 1.0
    elif fx != 1.0:
        avisos.append(f"Las cuentas en {moneda_cuentas} se han pasado a {moneda} con {par} = {fx:.4f}.")

    anual = {}
    for nombre, df, filas in (
        ("resultados", t.income_stmt, FILAS_RESULTADOS),
        ("balance", t.balance_sheet, FILAS_BALANCE),
        ("caja", t.cashflow, FILAS_CAJA),
    ):
        anual[nombre] = tabla(df, filas, 4, fx)
    # El número de acciones y los porcentajes no se convierten de moneda.
    for clave in ("acciones_medias_diluidas",):
        anual["resultados"][clave] = tabla(t.income_stmt, {clave: FILAS_RESULTADOS[clave]}, 4)[clave]
    anual["balance"]["acciones_emitidas"] = tabla(t.balance_sheet, {"acciones_emitidas": FILAS_BALANCE["acciones_emitidas"]}, 4)["acciones_emitidas"]

    trimestral = {
        "resultados": tabla(t.quarterly_income_stmt, FILAS_RESULTADOS, 8, fx),
        "balance": tabla(t.quarterly_balance_sheet, FILAS_BALANCE, 2, fx),
        "caja": tabla(t.quarterly_cashflow, FILAS_CAJA, 4, fx),
    }
    trimestral["balance"]["acciones_emitidas"] = tabla(
        t.quarterly_balance_sheet, {"acciones_emitidas": FILAS_BALANCE["acciones_emitidas"]}, 2)["acciones_emitidas"]
    trimestral["resultados"]["acciones_medias_diluidas"] = tabla(
        t.quarterly_income_stmt, {"acciones_medias_diluidas": FILAS_RESULTADOS["acciones_medias_diluidas"]}, 8)["acciones_medias_diluidas"]

    if not anual["resultados"]["fechas"]:
        avisos.append("Yahoo no tiene cuentas anuales de esta empresa: habrá que buscarlas en internet.")

    try:
        divs = t.dividends
        divs = divs[divs.index >= cierres.index[0]]
        dividendos = [[str(i)[:10], round(float(v) * escala_precio, 6)] for i, v in divs.items()]
    except Exception:  # noqa: BLE001
        dividendos = []

    # Acciones: con varias clases (GOOGL/GOOG, META, BRK-B) la ficha solo da las de la clase
    # cotizada; las «implícitas» suman todas las clases, que es lo que cuenta para valorar.
    acciones = info.get("sharesOutstanding")
    implicitas = info.get("impliedSharesOutstanding")
    if implicitas and (not acciones or implicitas > acciones * 1.05):
        if acciones:
            miles = lambda x: f"{x:,.0f}".replace(",", ".")  # noqa: E731
            avisos.append(f"Varias clases de acciones: se usan {miles(implicitas)} acciones (todas las clases), "
                          f"no las {miles(acciones)} de la clase cotizada.")
        acciones = implicitas

    datos = {
        "ticker": ticker,
        "nombre": info.get("longName") or info.get("shortName") or ticker,
        "fuente": f"Yahoo Finance (librería yfinance {getattr(yf, '__version__', '?')})",
        "fecha_descarga": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "moneda": moneda,
        "moneda_cuentas_original": moneda_cuentas,
        "tipo_cambio_cuentas": fx,
        "precio": {"valor": round(precio, 4), "fecha": fecha_precio},
        "acciones_en_circulacion": acciones,
        "info": info,
        "anual": anual,
        "trimestral": trimestral,
        "cotizacion": {
            "fechas": [str(i)[:10] for i in cierres.index],
            "cierre": [round(float(v) * escala_precio, 4) for v in cierres],
            "cierre_ajustado": [round(float(v) * escala_precio, 4) for v in ajustados.reindex(cierres.index).ffill()],
        },
        "dividendos": dividendos,
        "avisos": avisos,
    }
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, "datos.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)

    print(f"Datos guardados en {ruta}")
    print(f"  {datos['nombre']} ({ticker}) · {info.get('sector')} / {info.get('industry')}")
    print(f"  Precio: {precio:.2f} {moneda} (cierre del {fecha_precio})")
    print(f"  Cuentas anuales: {', '.join(anual['resultados']['fechas']) or 'ninguna'}")
    print(f"  Último trimestre: {(trimestral['resultados']['fechas'] or ['ninguno'])[0]}")
    for a in avisos:
        print(f"  AVISO: {a}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ticker", nargs="?", help="Ticker de Yahoo, p. ej. ITX.MC, ASML.AS, NVDA")
    p.add_argument("--carpeta", help="Carpeta de salida (por defecto analisis/<TICKER>)")
    p.add_argument("--buscar", help="Busca el ticker a partir del nombre de la empresa")
    a = p.parse_args()
    if a.buscar:
        buscar(a.buscar)
        return
    if not a.ticker:
        p.error("indica un ticker o usa --buscar")
    ticker = a.ticker.strip().upper()
    descargar(ticker, a.carpeta or os.path.join("analisis", ticker))


if __name__ == "__main__":
    main()
