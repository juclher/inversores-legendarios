#!/usr/bin/env python3
"""Calcula las métricas de cada inversor a partir de datos.json y las guarda en metricas.json.

Uso:
    python3 metricas.py analisis/ITX.MC/datos.json

Cada métrica lleva su valor, su fórmula y la cuenta hecha con los números reales,
para que cualquiera pueda comprobarla. Una métrica que no se puede calcular queda
con valor null y el motivo; nunca se rellena con una estimación.
Después compara cada métrica con los criterios fijos de referencias/criterios.json.
"""
import json
import math
import os
import statistics
import sys
from datetime import date, timedelta

AQUI = os.path.dirname(os.path.abspath(__file__))
RUTA_CRITERIOS = os.path.join(AQUI, "..", "referencias", "criterios.json")


# ---------------------------------------------------------------- utilidades
def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def validos(lista):
    return [v for v in (lista or []) if num(v) is not None]


def fmt(v, dec=2):
    if v is None:
        return "sin dato"
    if isinstance(v, bool):
        return "sí" if v else "no"
    if abs(v) >= 1e9:
        return f"{v / 1e9:,.2f} mil M".replace(",", "X").replace(".", ",").replace("X", ".")
    if abs(v) >= 1e6:
        return f"{v / 1e6:,.1f} M".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def div(a, b):
    a, b = num(a), num(b)
    if a is None or b is None or b == 0:
        return None
    return a / b


def cagr(reciente, antiguo, anos):
    reciente, antiguo = num(reciente), num(antiguo)
    if reciente is None or antiguo is None or anos <= 0 or antiguo <= 0 or reciente <= 0:
        return None
    return (reciente / antiguo) ** (1 / anos) - 1


def suma_4(lista):
    """Suma de los últimos 4 trimestres (doce meses), solo si los cuatro tienen dato."""
    ultimos = (lista or [])[:4]
    if len(ultimos) < 4 or any(num(v) is None for v in ultimos):
        return None
    return sum(ultimos)


class Metricas:
    def __init__(self):
        self.m = {}

    def poner(self, clave, valor, unidad="", formula="", cuenta="", nota=""):
        if isinstance(valor, float):
            valor = round(valor, 4)
        self.m[clave] = {"valor": valor, "unidad": unidad, "formula": formula,
                         "cuenta": cuenta if valor is not None else (cuenta or "faltan datos"), "nota": nota}
        return valor

    def v(self, clave):
        x = self.m.get(clave)
        return None if x is None else x["valor"]


# ---------------------------------------------------------------- clasificación
def tipo_empresa(info):
    sector = (info.get("sector") or "").lower()
    industria = (info.get("industry") or "").lower()
    if "bank" in industria or "banco" in industria:
        return "banco"
    if "insurance" in industria:
        return "aseguradora"
    if sector == "utilities":
        return "electrica"
    return "general"


CICLICAS = ("auto", "steel", "chemical", "airline", "oil", "gas", "mining", "metal", "semiconductor",
            "construction", "building", "paper", "lodging", "resort", "travel", "shipping", "marine")


def categoria_lynch(m, info, tipo):
    """Clasificación orientativa de Peter Lynch; el agente puede corregirla con lo que sepa del negocio."""
    g = m.v("crecimiento_ventas")
    industria = (info.get("industry") or "").lower()
    beneficios = m.extra.get("beneficios_anuales", [])
    if beneficios and beneficios[0] is not None and beneficios[0] > 0 and any(b is not None and b <= 0 for b in beneficios[1:]):
        return "en recuperación", "volvió a ganar dinero tras al menos un año de pérdidas"
    if any(p in industria for p in CICLICAS) or (info.get("sector") or "") in ("Basic Materials", "Energy"):
        return "cíclica", f"su industria ({info.get('industry')}) va con el ciclo económico"
    if g is None:
        return "sin clasificar", "sin datos de crecimiento"
    if tipo == "electrica" or g < 5:
        return "crecimiento lento", f"las ventas crecen un {fmt(g, 1)} % al año"
    if g < 12:
        return "robusta", f"las ventas crecen un {fmt(g, 1)} % al año"
    return "crecimiento rápido", f"las ventas crecen un {fmt(g, 1)} % al año"


# ---------------------------------------------------------------- valoración
def dcf(fcf, g, p, n_alto, n_total):
    """Valor actual de la empresa: g durante n_alto años, luego baja en línea recta hasta el crecimiento final."""
    r, gf = p["tasa_descuento"], p["crecimiento_final"]
    valor, flujo = 0.0, fcf
    for ano in range(1, n_total + 1):
        if ano <= n_alto:
            tasa = g
        else:
            paso = (ano - n_alto) / (n_total - n_alto)
            tasa = g + (gf - g) * paso
        flujo *= 1 + tasa
        valor += flujo / (1 + r) ** ano
    terminal = flujo * (1 + gf) / (r - gf)
    return valor + terminal / (1 + r) ** n_total


def crecimiento_implicito(objetivo_ev, fcf, p, n_alto, n_total):
    """Crecimiento anual durante los primeros años que hace que el valor iguale al precio (bisección)."""
    bajo, alto = -0.5, 2.0
    if dcf(fcf, bajo, p, n_alto, n_total) > objetivo_ev:
        return bajo
    if dcf(fcf, alto, p, n_alto, n_total) < objetivo_ev:
        return None
    for _ in range(100):
        medio = (bajo + alto) / 2
        if dcf(fcf, medio, p, n_alto, n_total) < objetivo_ev:
            bajo = medio
        else:
            alto = medio
    return (bajo + alto) / 2


# ---------------------------------------------------------------- cálculo
CLAVES_AJUSTE = ("precio", "acciones", "ventas_12m", "beneficio_12m", "ebit_12m", "ebitda_12m", "fcf_12m",
                 "patrimonio", "deuda_total", "caja")


def leer_ajustes(ruta):
    """Cifras contrastadas que mandan sobre las de Yahoo (p. ej. resultados recién publicados).

    Formato: {"fuente": "nota de resultados 9M, 02/12/2026 — url", "fecha": "2026-10-31",
              "valores": {"beneficio_12m": 6581000000, ...}}
    """
    with open(ruta, encoding="utf-8") as f:
        aj = json.load(f)
    if not aj.get("fuente"):
        sys.exit("ajustes.json necesita «fuente»: de dónde salen las cifras, con fecha y enlace.")
    valores = aj.get("valores") or {}
    malas = [k for k in valores if k not in CLAVES_AJUSTE]
    if malas:
        sys.exit(f"Claves de ajuste no válidas: {', '.join(malas)}. Válidas: {', '.join(CLAVES_AJUSTE)}")
    if any(num(v) is None for v in valores.values()):
        sys.exit("Todos los valores de ajustes.json tienen que ser números.")
    return aj


def calcular(d, criterios, ajustes=None):
    m = Metricas()
    m.extra = {}
    aj = (ajustes or {}).get("valores", {})
    origen_aj = f"ajuste: {(ajustes or {}).get('fuente', '')}"
    info = d.get("info", {})
    tipo = tipo_empresa(info)
    p = criterios["parametros_valoracion"]
    mon = d.get("moneda") or ""
    A_r, A_b, A_c = d["anual"]["resultados"], d["anual"]["balance"], d["anual"]["caja"]
    T_r, T_b, T_c = d["trimestral"]["resultados"], d["trimestral"]["balance"], d["trimestral"]["caja"]
    n_anos = len(A_r.get("fechas", []))

    precio = aj.get("precio", d["precio"]["valor"])
    m.poner("precio", precio, mon, "último cierre",
            origen_aj if "precio" in aj else f"cierre del {d['precio']['fecha']}")

    # Acciones: las de la ficha; si no, las del último balance.
    acciones = num(d.get("acciones_en_circulacion"))
    origen_acc = "ficha de Yahoo"
    if acciones is None:
        for lista in (T_b.get("acciones_emitidas"), A_b.get("acciones_emitidas")):
            acciones = next((x for x in validos(lista)), None)
            if acciones:
                origen_acc = "último balance"
                break
    if "acciones" in aj:
        acciones, origen_acc = aj["acciones"], origen_aj
    m.poner("acciones", acciones, "acciones", "acciones en circulación", origen_acc)

    cap = m.poner("capitalizacion", (precio * acciones) if acciones else None, mon, "precio × acciones",
                  f"{fmt(precio)} × {fmt(acciones)}")

    # Balance más reciente (trimestral si existe).
    def ultimo_balance(clave):
        for fuente, etiqueta in ((T_b, "último trimestre"), (A_b, "último año")):
            vals = fuente.get(clave) or []
            if vals and num(vals[0]) is not None:
                return vals[0], etiqueta, (fuente.get("fechas") or ["?"])[0]
        return None, None, None

    patrimonio, et_pat, f_pat = ultimo_balance("patrimonio")
    deuda, et_deu, f_deu = ultimo_balance("deuda_total")
    caja, _, _ = ultimo_balance("caja")
    if "patrimonio" in aj:
        patrimonio, et_pat, f_pat = aj["patrimonio"], "ajuste", (ajustes or {}).get("fecha", "?")
    if "deuda_total" in aj:
        deuda, et_deu, f_deu = aj["deuda_total"], "ajuste", (ajustes or {}).get("fecha", "?")
    if "caja" in aj:
        caja = aj["caja"]
    activo, _, _ = ultimo_balance("activo_total")
    act_c, _, _ = ultimo_balance("activo_corriente")
    pas_c, _, _ = ultimo_balance("pasivo_corriente")

    deuda_neta = (deuda - (caja or 0)) if deuda is not None else None
    if tipo in ("banco", "aseguradora"):
        m.poner("deuda_neta", None, mon, "deuda − caja", nota="En bancos y aseguradoras la deuda es su materia prima: no se usa.")
    else:
        m.poner("deuda_neta", deuda_neta, mon, "deuda total − caja e inversiones a corto",
                f"{fmt(deuda)} − {fmt(caja)} ({et_deu}, {f_deu})")
    arrend, _, _ = ultimo_balance("arrendamientos")
    if tipo not in ("banco", "aseguradora") and deuda is not None and arrend:
        m.poner("deuda_neta_sin_arrendamientos", deuda - arrend - (caja or 0), mon,
                "deuda total − pasivos por arrendamientos − caja",
                f"{fmt(deuda)} − {fmt(arrend)} − {fmt(caja)}",
                "Informativa: muchas empresas publican su deuda o caja neta sin alquileres. Los criterios usan la deuda con alquileres.")
    m.poner("caja_neta", (deuda_neta < 0) if deuda_neta is not None and tipo not in ("banco", "aseguradora") else None,
            "sí/no", "caja > deuda", f"deuda neta {fmt(deuda_neta)}")

    ev = (cap + deuda_neta) if cap is not None and deuda_neta is not None and tipo not in ("banco", "aseguradora") else None
    m.poner("valor_empresa", ev, mon, "capitalización + deuda neta", f"{fmt(cap)} + {fmt(deuda_neta)}")

    # Doce meses (TTM): suma de 4 trimestres; si faltan, el último año fiscal.
    def doce_meses(clave_r, fuente_t=T_r, fuente_a=A_r):
        s = suma_4(fuente_t.get(clave_r))
        if s is not None:
            return s, f"últimos 4 trimestres hasta {(fuente_t.get('fechas') or ['?'])[0]}"
        vals = fuente_a.get(clave_r) or []
        if vals and num(vals[0]) is not None:
            return vals[0], f"año fiscal {(fuente_a.get('fechas') or ['?'])[0]}"
        return None, "sin dato"

    ventas, o_ventas = doce_meses("ventas")
    beneficio, o_benef = doce_meses("beneficio_neto")
    ebit, o_ebit = doce_meses("ebit")
    if ebit is None:
        ebit, o_ebit = doce_meses("beneficio_explotacion")
    ebitda, o_ebitda = doce_meses("ebitda")
    fcf, o_fcf = doce_meses("flujo_caja_libre", T_c, A_c)
    for clave in ("ventas_12m", "beneficio_12m", "ebit_12m", "ebitda_12m", "fcf_12m"):
        if clave in aj:
            valor = aj[clave]
            if clave == "ventas_12m":
                ventas, o_ventas = valor, origen_aj
            elif clave == "beneficio_12m":
                beneficio, o_benef = valor, origen_aj
            elif clave == "ebit_12m":
                ebit, o_ebit = valor, origen_aj
            elif clave == "ebitda_12m":
                ebitda, o_ebitda = valor, origen_aj
            else:
                fcf, o_fcf = valor, origen_aj
    capex, _ = doce_meses("capex", T_c, A_c)
    id_, _ = doce_meses("id")
    m.poner("ventas_12m", ventas, mon, "ventas de doce meses", o_ventas)
    m.poner("beneficio_12m", beneficio, mon, "beneficio neto atribuible de doce meses", o_benef)
    m.poner("ebit_12m", ebit, mon, "beneficio de explotación (EBIT) de doce meses", o_ebit)
    m.poner("ebitda_12m", ebitda, mon, "EBITDA de doce meses", o_ebitda)
    m.poner("fcf_12m", fcf, mon, "flujo de caja libre de doce meses (flujo operativo − inversión)", o_fcf)

    bpa = m.poner("bpa", div(beneficio, acciones), mon, "beneficio 12 meses / acciones",
                  f"{fmt(beneficio)} / {fmt(acciones)}")
    vcpa = m.poner("vcpa", div(patrimonio, acciones), mon, "patrimonio / acciones",
                   f"{fmt(patrimonio)} / {fmt(acciones)} ({et_pat}, {f_pat})")
    # Resultados fuera de la explotación (p. ej. revalorización de participadas): si pesan mucho,
    # el PER queda artificialmente bajo. Se calcula un PER sin ellos, solo informativo.
    no_op, o_no_op = doce_meses("resultado_no_operativo")
    antes_imp, _ = doce_meses("beneficio_antes_impuestos")
    per_sin = None
    if (no_op is not None and antes_imp and beneficio and cap and "beneficio_12m" not in aj
            and tipo not in ("banco", "aseguradora") and abs(no_op) > 0.2 * abs(antes_imp)):
        impuestos, _ = doce_meses("impuestos")
        tasa = min(max(div(impuestos, antes_imp) or 0.21, 0), 0.35)
        recurrente = beneficio - no_op * (1 - tasa)
        per_sin = div(cap, recurrente) if recurrente and recurrente > 0 else None
        d.setdefault("avisos", []).append(
            f"El {abs(no_op) / abs(antes_imp):.0%} del beneficio antes de impuestos de doce meses viene de fuera de "
            f"la explotación ({fmt(no_op)} {mon}). PER sin esa partida: {fmt(per_sin, 1)}. "
            "Compruébalo en las cuentas oficiales y, si es extraordinario, usa ajustes.json.")
    m.poner("per_sin_no_operativo", per_sin, "veces",
            "capitalización / (beneficio − resultado no operativo × (1 − tipo impositivo))",
            f"resultado no operativo {fmt(no_op)} ({o_no_op})", "Informativo: no entra en los criterios.")

    per = div(precio, bpa) if bpa and bpa > 0 else None
    m.poner("per", per, "veces", "precio / BPA", f"{fmt(precio)} / {fmt(bpa)}",
            "" if per is not None or bpa is None else "Con pérdidas el PER no tiene sentido.")
    pvc = div(precio, vcpa) if vcpa and vcpa > 0 else None
    m.poner("pvc", pvc, "veces", "precio / valor contable por acción", f"{fmt(precio)} / {fmt(vcpa)}")
    graham = math.sqrt(22.5 * bpa * vcpa) if bpa and vcpa and bpa > 0 and vcpa > 0 else None
    m.poner("numero_graham", graham, mon, "√(22,5 × BPA × valor contable por acción)",
            f"√(22,5 × {fmt(bpa)} × {fmt(vcpa)})")
    m.poner("precio_sobre_graham", div(precio, graham), "veces", "precio / número de Graham",
            f"{fmt(precio)} / {fmt(graham)}")

    # Rentabilidades por año.
    benef_a = A_r.get("beneficio_neto") or []
    pat_a = A_b.get("patrimonio") or []
    roes = [div(b, e) * 100 for b, e in zip(benef_a, pat_a) if div(b, e) is not None and num(e) and e > 0]
    m.extra["beneficios_anuales"] = benef_a
    m.poner("roe_ultimo", roes[0] if roes else None, "%", "beneficio neto / patrimonio (último año)",
            f"{fmt(benef_a[0] if benef_a else None)} / {fmt(pat_a[0] if pat_a else None)}")
    m.poner("roe_medio", statistics.mean(roes) if roes else None, "%", "media del ROE de cada año",
            ", ".join(fmt(x, 1) for x in roes) + f" ({len(roes)} años)" if roes else "")
    m.poner("roe_minimo", min(roes) if roes else None, "%", "el ROE más bajo de los años disponibles",
            ", ".join(fmt(x, 1) for x in roes))

    ebit_a = A_r.get("ebit") or []
    if not validos(ebit_a):
        ebit_a = A_r.get("beneficio_explotacion") or []
    tasa_a = A_r.get("tipo_impositivo") or []
    cap_inv_a = A_b.get("capital_invertido") or []
    roics = []
    for i, (e, ci) in enumerate(zip(ebit_a, cap_inv_a)):
        t = tasa_a[i] if i < len(tasa_a) and num(tasa_a[i]) is not None and 0 <= tasa_a[i] < 0.6 else 0.25
        if num(e) is not None and num(ci) and ci > 0:
            roics.append(e * (1 - t) / ci * 100)
    if tipo in ("banco", "aseguradora"):
        roics = []
    m.poner("roic_medio", statistics.mean(roics) if roics else None, "%",
            "EBIT × (1 − tipo impositivo) / capital invertido, media de los años",
            ", ".join(fmt(x, 1) for x in roics) if roics else "",
            "No se usa en bancos ni aseguradoras." if tipo in ("banco", "aseguradora") else "")
    m.poner("roic_minimo", min(roics) if roics else None, "%", "el ROIC más bajo de los años disponibles",
            ", ".join(fmt(x, 1) for x in roics))

    # Márgenes.
    ventas_a = A_r.get("ventas") or []
    bruto_a = A_r.get("beneficio_bruto") or []
    explot_a = A_r.get("beneficio_explotacion") or []
    m_bruto = [div(b, v) * 100 for b, v in zip(bruto_a, ventas_a) if div(b, v) is not None]
    m_expl = [div(b, v) * 100 for b, v in zip(explot_a, ventas_a) if div(b, v) is not None]
    if tipo in ("banco", "aseguradora"):
        m_bruto, m_expl = [], []
    m.poner("margen_bruto", m_bruto[0] if m_bruto else None, "%", "beneficio bruto / ventas (último año)",
            ", ".join(fmt(x, 1) for x in m_bruto) + " (del más reciente al más antiguo)" if m_bruto else "")
    m.poner("tendencia_margen_bruto", (m_bruto[0] - m_bruto[-1]) if len(m_bruto) >= 2 else None, "puntos",
            "margen bruto último año − margen bruto primer año",
            f"{fmt(m_bruto[0], 1)} − {fmt(m_bruto[-1], 1)}" if len(m_bruto) >= 2 else "")
    m.poner("margen_explotacion", m_expl[0] if m_expl else None, "%", "beneficio de explotación / ventas (último año)",
            ", ".join(fmt(x, 1) for x in m_expl) + " (del más reciente al más antiguo)" if m_expl else "")
    m.poner("tendencia_margen_explotacion", (m_expl[0] - m_expl[-1]) if len(m_expl) >= 2 else None, "puntos",
            "margen de explotación último año − primer año",
            f"{fmt(m_expl[0], 1)} − {fmt(m_expl[-1], 1)}" if len(m_expl) >= 2 else "")
    m.poner("rango_margen_explotacion", (max(m_expl) - min(m_expl)) if len(m_expl) >= 2 else None, "puntos",
            "margen de explotación máximo − mínimo", f"{fmt(max(m_expl), 1)} − {fmt(min(m_expl), 1)}" if len(m_expl) >= 2 else "")
    m.poner("margen_neto", div(beneficio, ventas) * 100 if div(beneficio, ventas) is not None and tipo not in ("banco", "aseguradora") else None,
            "%", "beneficio 12 meses / ventas 12 meses", f"{fmt(beneficio)} / {fmt(ventas)}")
    m.poner("margen_fcf", div(fcf, ventas) * 100 if div(fcf, ventas) is not None and tipo not in ("banco", "aseguradora") else None,
            "%", "caja libre 12 meses / ventas 12 meses", f"{fmt(fcf)} / {fmt(ventas)}")
    m.poner("id_sobre_ventas", div(id_, ventas) * 100 if div(id_, ventas) is not None else None, "%",
            "I+D 12 meses / ventas 12 meses", f"{fmt(id_)} / {fmt(ventas)}",
            "" if id_ is not None else "La empresa no publica el I+D aparte (o Yahoo no lo tiene).")
    m.poner("capex_sobre_ventas", div(abs(capex), ventas) * 100 if capex is not None and div(capex, ventas) is not None else None,
            "%", "inversión (capex) 12 meses / ventas 12 meses", f"{fmt(abs(capex) if capex else None)} / {fmt(ventas)}")

    # Crecimiento anual compuesto.
    iv = [i for i, x in enumerate(ventas_a) if num(x) is not None]
    g_v = cagr(ventas_a[iv[0]], ventas_a[iv[-1]], iv[-1] - iv[0]) if len(iv) >= 2 else None
    m.poner("crecimiento_ventas", g_v * 100 if g_v is not None else None, "% anual",
            "(ventas último año / ventas primer año)^(1/años) − 1",
            f"({fmt(ventas_a[iv[0]])} / {fmt(ventas_a[iv[-1]])})^(1/{iv[-1] - iv[0]}) − 1" if len(iv) >= 2 else "")
    bpa_a = A_r.get("bpa_diluido") or []
    if len(validos(bpa_a)) < 2:
        bpa_a = [div(b, s) for b, s in zip(benef_a, A_r.get("acciones_medias_diluidas") or [])]
    if len(validos(bpa_a)) < 2:
        bpa_a = [div(b, s) for b, s in zip(benef_a, A_b.get("acciones_emitidas") or [])]
    ib = [i for i, x in enumerate(bpa_a) if num(x) is not None]
    g_b = cagr(bpa_a[ib[0]], bpa_a[ib[-1]], ib[-1] - ib[0]) if len(ib) >= 2 else None
    m.poner("crecimiento_bpa", g_b * 100 if g_b is not None else None, "% anual",
            "(BPA último año / BPA primer año)^(1/años) − 1",
            f"({fmt(bpa_a[ib[0]])} / {fmt(bpa_a[ib[-1]])})^(1/{ib[-1] - ib[0]}) − 1" if len(ib) >= 2 else "",
            "" if g_b is not None else "No se calcula si algún extremo es negativo.")
    peg = div(per, g_b * 100) if per is not None and g_b is not None and g_b > 0 else None
    m.poner("peg", peg, "veces", "PER / crecimiento anual del BPA (en %)", f"{fmt(per)} / {fmt(g_b * 100 if g_b else None)}",
            "Usa el crecimiento pasado; Lynch usaba el esperado." if peg is not None else "Sin crecimiento positivo del BPA no hay PEG.")

    # Deuda.
    if tipo not in ("banco", "aseguradora"):
        dne = div(deuda_neta, ebitda) if ebitda and ebitda > 0 else None
        m.poner("deuda_neta_ebitda", dne, "veces", "deuda neta / EBITDA 12 meses", f"{fmt(deuda_neta)} / {fmt(ebitda)}",
                "Negativo = más caja que deuda." if dne is not None and dne < 0 else "")
        m.poner("deuda_patrimonio", div(deuda, patrimonio), "veces", "deuda total / patrimonio", f"{fmt(deuda)} / {fmt(patrimonio)}")
        m.poner("ratio_corriente", div(act_c, pas_c), "veces", "activo corriente / pasivo corriente", f"{fmt(act_c)} / {fmt(pas_c)}")
    else:
        for k in ("deuda_neta_ebitda", "deuda_patrimonio", "ratio_corriente"):
            m.poner(k, None, "veces", nota="No se usa en bancos ni aseguradoras.")
    m.poner("apalancamiento", div(activo, patrimonio), "veces", "activo total / patrimonio", f"{fmt(activo)} / {fmt(patrimonio)}")

    # Caja libre.
    fcf_a = A_c.get("flujo_caja_libre") or []
    if tipo in ("banco", "aseguradora"):
        for k in ("fcf_yield", "fcf_sobre_beneficio", "ev_ebit", "fcf_positivo_todos_los_anos"):
            m.poner(k, None, nota="En bancos y aseguradoras no hay un flujo de caja libre comparable.")
    else:
        m.poner("fcf_yield", div(fcf, ev) * 100 if div(fcf, ev) is not None and ev > 0 else None, "%",
                "caja libre 12 meses / valor de la empresa", f"{fmt(fcf)} / {fmt(ev)}")
        m.poner("fcf_sobre_beneficio", div(fcf, beneficio) * 100 if beneficio and beneficio > 0 and fcf is not None else None, "%",
                "caja libre 12 meses / beneficio 12 meses", f"{fmt(fcf)} / {fmt(beneficio)}")
        m.poner("ev_ebit", div(ev, ebit) if ebit and ebit > 0 else None, "veces", "valor de la empresa / EBIT 12 meses",
                f"{fmt(ev)} / {fmt(ebit)}")
        fv = validos(fcf_a)
        m.poner("fcf_positivo_todos_los_anos", all(x > 0 for x in fv) if fv else None, "sí/no",
                "caja libre > 0 en cada año", ", ".join(fmt(x) for x in fv))

    bv = validos(benef_a)
    m.poner("anos_con_beneficio", sum(1 for x in bv if x > 0) if bv else None, f"de {len(bv)} años",
            "años con beneficio neto positivo", ", ".join(fmt(x) for x in bv))
    m.poner("beneficio_todos_los_anos", all(x > 0 for x in bv) if bv else None, "sí/no",
            "beneficio neto > 0 en cada año", ", ".join(fmt(x) for x in bv))

    # Dividendos.
    divs = d.get("dividendos") or []
    hoy = date.fromisoformat(d["precio"]["fecha"])
    ult_ano = sum(v for f, v in divs if date.fromisoformat(f) > hoy - timedelta(days=365))
    m.poner("rentabilidad_dividendo", ult_ano / precio * 100 if precio else None, "%",
            "dividendos cobrados en los últimos 12 meses / precio", f"{fmt(ult_ano, 4)} / {fmt(precio)}")
    anos_div = {f[:4] for f, _ in divs}
    anos_cotiza = {f[:4] for f in d["cotizacion"]["fechas"]}
    primer_ano = min(anos_cotiza) if anos_cotiza else str(hoy.year)
    # Solo años naturales completos: ni el primero (parcial) ni el actual.
    completos = sorted(a for a in anos_cotiza if primer_ano < a < str(hoy.year))[-4:]
    m.poner("dividendo_todos_los_anos", all(a in anos_div for a in completos) if completos else None, "sí/no",
            "ha pagado dividendo en cada uno de los últimos años completos",
            "años: " + ", ".join(f"{a} {'✓' if a in anos_div else '✗'}" for a in completos))
    pagados = (A_c.get("dividendos_pagados") or [None])[0]
    m.poner("payout", div(abs(pagados), benef_a[0]) * 100 if pagados is not None and benef_a and num(benef_a[0]) and benef_a[0] > 0 else None,
            "%", "dividendos pagados / beneficio neto (último año)", f"{fmt(abs(pagados) if pagados else None)} / {fmt(benef_a[0] if benef_a else None)}")

    # Recompras: variación del número de acciones.
    acc_a = A_b.get("acciones_emitidas") or []
    ia = [i for i, x in enumerate(acc_a) if num(x) is not None]
    if len(ia) >= 2:
        cambio = (acc_a[ia[0]] / acc_a[ia[-1]] - 1) * 100
        m.poner("cambio_acciones", cambio, "%", "acciones último balance anual / primero − 1",
                f"{fmt(acc_a[ia[0]])} / {fmt(acc_a[ia[-1]])} − 1 ({ia[-1] - ia[0]} años)",
                "Negativo = recompra; positivo = emite acciones nuevas.")
    else:
        m.poner("cambio_acciones", None, "%")

    m.poner("insiders", info.get("heldPercentInsiders") * 100 if num(info.get("heldPercentInsiders")) is not None else None,
            "%", "acciones en manos de directivos y consejeros", "ficha de Yahoo")

    # Trimestres: crecimiento interanual y aceleración.
    vq = T_r.get("ventas") or []
    bq = T_r.get("beneficio_neto") or []
    fq = T_r.get("fechas") or []

    def hace_un_ano(i):
        """Posición del mismo trimestre del año anterior, buscada por fecha (Yahoo a veces se salta trimestres)."""
        if i >= len(fq):
            return None
        objetivo = date.fromisoformat(fq[i]) - timedelta(days=365)
        for j in range(i + 1, len(fq)):
            if abs((date.fromisoformat(fq[j]) - objetivo).days) <= 20:
                return j
        return None

    def interanual(lista, i):
        j = hace_un_ano(i)
        if j is not None and j < len(lista) and num(lista[i]) is not None and num(lista[j]) and lista[j] > 0:
            return (lista[i] / lista[j] - 1) * 100
        return None

    g0 = interanual(vq, 0)
    g1 = interanual(vq, 1)
    ref_acel = "el del trimestre anterior"
    if g1 is None and len(ventas_a) >= 2 and div(ventas_a[0], ventas_a[1]) is not None:
        g1 = (ventas_a[0] / ventas_a[1] - 1) * 100
        ref_acel = f"el del último año fiscal ({(A_r.get('fechas') or ['?'])[0]})"
    j0 = hace_un_ano(0)
    m.poner("crecimiento_ventas_trimestre", g0, "%", "ventas último trimestre / mismo trimestre del año anterior − 1",
            f"{fmt(vq[0] if vq else None)} ({fq[0] if fq else '?'}) / {fmt(vq[j0] if j0 is not None else None)} "
            f"({fq[j0] if j0 is not None else 'sin el mismo trimestre del año anterior'}) − 1")
    m.poner("crecimiento_ventas_referencia", g1, "%", f"crecimiento de referencia: {ref_acel}", "")
    m.poner("aceleracion_ventas", (g0 - g1) if g0 is not None and g1 is not None else None, "puntos",
            f"crecimiento interanual del último trimestre − {ref_acel}", f"{fmt(g0, 1)} − {fmt(g1, 1)}")
    if j0 is not None and j0 < len(bq) and num(bq[0]) is not None and num(bq[j0]) is not None and bq[j0] != 0:
        gb = (bq[0] - bq[j0]) / abs(bq[j0]) * 100
    else:
        gb = None
    m.poner("crecimiento_beneficio_trimestre", gb, "%", "(beneficio último trimestre − el del año anterior) / |el del año anterior|",
            f"{fmt(bq[0] if bq else None)} frente a {fmt(bq[j0] if j0 is not None and j0 < len(bq) else None)}")
    m.poner("ultimo_trimestre_en_datos", fq[0] if fq else None, "fecha", "cierre del último trimestre que tiene Yahoo", "",
            "Comprueba si la empresa ha publicado resultados más recientes.")

    # Cotización.
    cierres = d["cotizacion"]["cierre"]
    ajust = d["cotizacion"].get("cierre_ajustado") or cierres
    fechas = d["cotizacion"]["fechas"]
    if cierres:
        maximo = max(cierres)
        f_max = fechas[cierres.index(maximo)]
        m.poner("caida_desde_maximo", (precio / maximo - 1) * 100, "%", "precio / máximo de 5 años − 1",
                f"{fmt(precio)} / {fmt(maximo)} (máximo del {f_max}) − 1")
        pico, peor = ajust[0], 0.0
        for v in ajust:
            pico = max(pico, v)
            peor = min(peor, v / pico - 1)
        m.poner("maxima_caida_5a", peor * 100, "%", "la mayor caída de un máximo a un mínimo posterior en 5 años",
                "con cotizaciones ajustadas por dividendos")
        ult = ajust[-253:]
        rend = [math.log(b / a) for a, b in zip(ult, ult[1:]) if a > 0 and b > 0]
        m.poner("volatilidad", statistics.stdev(rend) * math.sqrt(252) * 100 if len(rend) > 20 else None, "% anual",
                "desviación típica de los rendimientos diarios del último año × √252", f"{len(rend)} sesiones")
        media200 = statistics.mean(cierres[-200:]) if len(cierres) >= 200 else None
        m.poner("media_200", media200, mon, "media de los últimos 200 cierres", "")
        m.poner("sobre_media_200", (precio > media200) if media200 else None, "sí/no", "precio > media de 200 sesiones",
                f"{fmt(precio)} frente a {fmt(media200)}")
        m.poner("rentabilidad_1a", (ajust[-1] / ajust[-253] - 1) * 100 if len(ajust) > 253 else None, "%",
                "cotización ajustada hoy / hace un año − 1", "incluye dividendos")
        m.poner("rentabilidad_5a_anual", ((ajust[-1] / ajust[0]) ** (1 / 5) - 1) * 100 if len(ajust) > 1000 else None, "% anual",
                "(cotización ajustada hoy / hace 5 años)^(1/5) − 1", "incluye dividendos")

    # Valoración.
    n_alto, n_total = p["anos_crecimiento_alto"], p["anos_totales"]
    r, gf = p["tasa_descuento"], p["crecimiento_final"]
    valores = {"prudente": None, "base": None, "optimista": None}
    nota_val, cuenta_val, metodo = "", "", ""
    if tipo == "banco" or tipo == "aseguradora":
        metodo = "valor contable × (ROE − g) / (coste del capital − g)"
        if vcpa and roes:
            escenarios = {"prudente": min(roes) / 100, "base": statistics.mean(roes) / 100, "optimista": max(roes) / 100}
            for k, roe in escenarios.items():
                valores[k] = vcpa * max(roe - gf, 0) / (r - gf)
            cuenta_val = (f"VC/acción {fmt(vcpa)}; ROE prudente {fmt(escenarios['prudente'] * 100, 1)} %, "
                          f"base {fmt(escenarios['base'] * 100, 1)} %, optimista {fmt(escenarios['optimista'] * 100, 1)} %; "
                          f"coste del capital {r * 100:.0f} %, g {gf * 100:.0f} %")
        nota_val = "En un banco se valora por lo que rinde su patrimonio, no por su caja libre."
    elif tipo == "electrica":
        metodo = "no se calcula"
        nota_val = ("Una eléctrica invierte casi todo lo que genera: su caja libre es pequeña o negativa y un descuento de "
                    "flujos no tiene sentido. Mira PER, dividendo, deuda y el valor de sus activos regulados.")
    elif fcf is None or fcf <= 0:
        metodo = "descuento de flujos de caja (no calculable)"
        nota_val = "La caja libre de doce meses no es positiva: no se puede descontar."
    elif deuda_neta is None or acciones is None:
        metodo = "descuento de flujos de caja (no calculable)"
        nota_val = "Falta la deuda o el número de acciones."
    else:
        metodo = f"descuento de flujos de caja a {n_total} años"
        g_hist = g_v if g_v is not None else 0.0
        g_base = min(max(g_hist, p["crecimiento_base_min"]), p["crecimiento_base_max"])
        escenarios = {"prudente": g_base * p["factor_prudente"], "base": g_base,
                      "optimista": min(g_base * p["factor_optimista"], p["crecimiento_optimista_max"])}
        if g_base == 0:
            escenarios["prudente"] = -0.02
            escenarios["optimista"] = 0.03
        for k, g in escenarios.items():
            valores[k] = (dcf(fcf, g, p, n_alto, n_total) - deuda_neta) / acciones
        cuenta_val = (f"caja libre {fmt(fcf)}; crecimiento años 1-{n_alto}: prudente {fmt(escenarios['prudente'] * 100, 1)} %, "
                      f"base {fmt(escenarios['base'] * 100, 1)} %, optimista {fmt(escenarios['optimista'] * 100, 1)} % "
                      f"(base = crecimiento histórico de ventas {fmt(g_hist * 100, 1)} % acotado entre "
                      f"{p['crecimiento_base_min'] * 100:.0f} y {p['crecimiento_base_max'] * 100:.0f} %); "
                      f"después baja en línea recta hasta {gf * 100:.0f} %; descuento {r * 100:.0f} %; "
                      f"menos deuda neta {fmt(deuda_neta)}; entre {fmt(acciones)} acciones")
        objetivo = cap + deuda_neta
        gi = crecimiento_implicito(objetivo, fcf, p, n_alto, n_total)
        m.poner("crecimiento_implicito", gi * 100 if gi is not None else None, "% anual",
                f"crecimiento de la caja libre en los años 1-{n_alto} que hace que el valor iguale al precio de hoy",
                f"resuelto numéricamente con la caja libre {fmt(fcf)} y los mismos supuestos",
                "Si es mucho mayor que lo que ha crecido, el precio ya es optimista.")
        if gi is not None and g_v is not None:
            m.poner("holgura_crecimiento", (g_v - gi) * 100, "puntos",
                    "crecimiento histórico de ventas − crecimiento que descuenta el precio",
                    f"{fmt(g_v * 100, 1)} − {fmt(gi * 100, 1)}")
    for k, val in valores.items():
        m.poner(f"valor_{k}", val, mon, metodo, cuenta_val if k == "base" else "", nota_val if k == "base" else "")
    m.poner("precio_sobre_valor_base", div(precio, valores["base"]) if valores["base"] and valores["base"] > 0 else None,
            "veces", "precio / valor base", f"{fmt(precio)} / {fmt(valores['base'])}")
    m.poner("precio_sobre_valor_prudente", div(precio, valores["prudente"]) if valores["prudente"] and valores["prudente"] > 0 else None,
            "veces", "precio / valor prudente", f"{fmt(precio)} / {fmt(valores['prudente'])}")
    for k in ("crecimiento_implicito", "holgura_crecimiento"):
        if k not in m.m:
            m.poner(k, None, nota=nota_val or "Sin valoración por flujos.")

    cat, por_que = categoria_lynch(m, info, tipo)
    m.poner("categoria_lynch", cat, "", "clasificación orientativa de Lynch", por_que,
            "El agente de Lynch puede corregirla (p. ej. «activos escondidos») explicando por qué.")
    return m, tipo, n_anos


def evaluar(m, tipo, criterios):
    def aplica(a):
        if a == "todas":
            return True
        if a == "no_financieras":
            return tipo not in ("banco", "aseguradora")
        if a == "bancos":
            return tipo == "banco"
        return True

    salida = []
    for inv in criterios["inversores"]:
        filas = []
        for c in inv["criterios"]:
            if not aplica(c["aplica"]):
                continue
            valor = m.v(c["metrica"])
            if valor is None:
                cumple = None
            elif c["op"] == "es":
                cumple = bool(valor) == c["umbral"]
            elif c["op"] == "<=":
                cumple = valor <= c["umbral"]
            else:
                cumple = valor >= c["umbral"]
            filas.append({"texto": c["texto"], "metrica": c["metrica"], "op": c["op"], "umbral": c["umbral"],
                          "valor": valor, "unidad": m.m.get(c["metrica"], {}).get("unidad", ""), "cumple": cumple})
        n_si = sum(1 for f in filas if f["cumple"] is True)
        n_dato = sum(1 for f in filas if f["cumple"] is not None)
        salida.append({"id": inv["id"], "nombre": inv["nombre"], "grupo": inv["grupo"], "criterios": filas,
                       "cumple": n_si, "con_dato": n_dato, "total": len(filas)})
    return salida


def main():
    args = sys.argv[1:]
    ajustes = None
    if "--ajustes" in args:
        i = args.index("--ajustes")
        if i + 1 >= len(args):
            sys.exit("Falta la ruta tras --ajustes")
        ajustes = leer_ajustes(args[i + 1])
        del args[i:i + 2]
    if len(args) != 1:
        sys.exit("Uso: python3 metricas.py ruta/a/datos.json [--ajustes ruta/a/ajustes.json]")
    ruta = args[0]
    with open(ruta, encoding="utf-8") as f:
        d = json.load(f)
    with open(RUTA_CRITERIOS, encoding="utf-8") as f:
        criterios = json.load(f)
    m, tipo, n_anos = calcular(d, criterios, ajustes)
    checklist = evaluar(m, tipo, criterios)
    sin_dato = [k for k, x in m.m.items() if x["valor"] is None]
    salida = {
        "ticker": d["ticker"], "nombre": d["nombre"], "moneda": d.get("moneda"), "tipo_empresa": tipo,
        "sector": d["info"].get("sector"), "industria": d["info"].get("industry"),
        "precio": d["precio"], "fecha_descarga": d["fecha_descarga"], "fuente": d["fuente"],
        "anos_de_cuentas": n_anos, "parametros_valoracion": criterios["parametros_valoracion"],
        "metricas": m.m, "checklist": checklist, "metricas_sin_dato": sin_dato,
        "avisos": d.get("avisos", []) + ([f"Cifras ajustadas ({', '.join(ajustes['valores'])}) con: {ajustes['fuente']}"] if ajustes else []),
        "ajustes": ajustes,
    }
    destino = os.path.join(os.path.dirname(ruta), "metricas.json")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=1)

    v = m.v
    print(f"Métricas guardadas en {destino}  ·  tipo de empresa: {tipo}")
    print(f"  Precio {fmt(v('precio'))} {d.get('moneda')} · PER {fmt(v('per'))} · P/VC {fmt(v('pvc'))} · "
          f"ROE medio {fmt(v('roe_medio'), 1)} % · deuda neta/EBITDA {fmt(v('deuda_neta_ebitda'))}")
    print(f"  Valor prudente / base / optimista: {fmt(v('valor_prudente'))} / {fmt(v('valor_base'))} / "
          f"{fmt(v('valor_optimista'))} · crecimiento que descuenta el precio: {fmt(v('crecimiento_implicito'), 1)} %")
    for c in checklist:
        print(f"  {c['nombre']:<26} cumple {c['cumple']} de {c['con_dato']} criterios con dato ({c['total']} en total)")
    print(f"  Sin dato: {', '.join(sin_dato) or 'ninguna'}")


if __name__ == "__main__":
    main()
