#!/usr/bin/env python3
"""Valida los votos del consejo y calcula el marcador y la nota con una fórmula fija.

Uso:
    python3 consejo.py analisis/ITX.MC

Lee metricas.json y votos.json de esa carpeta y escribe consejo.json.
El marcador y la nota los calcula este script, no el gestor: así no se pueden
redondear a favor de ninguna conclusión. Además marca los votos que chocan con
sus propios criterios numéricos para que el gestor los revise y lo explique.
Sale con código 1 si votos.json no cumple el formato.
"""
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
VOTOS = {"A_FAVOR": 1.0, "A_LA_ESPERA": 0.5, "EN_CONTRA": 0.0}
VEREDICTOS = ["INTERESANTE A ESTE PRECIO", "BUENA EMPRESA, PRECIO EXIGENTE", "EL CONSEJO SE DIVIDE", "NO PASA EL FILTRO"]


def cargar(carpeta):
    with open(os.path.join(carpeta, "metricas.json"), encoding="utf-8") as f:
        metricas = json.load(f)
    with open(os.path.join(carpeta, "votos.json"), encoding="utf-8") as f:
        votos = json.load(f)
    with open(os.path.join(AQUI, "..", "referencias", "criterios.json"), encoding="utf-8") as f:
        criterios = json.load(f)
    return metricas, votos, criterios


def validar(votos, criterios, parcial):
    errores = []
    ids = {i["id"] for i in criterios["inversores"]}
    vistos = set()
    for v in votos.get("votos", []):
        quien = v.get("id", "?")
        if quien not in ids:
            errores.append(f"Inversor desconocido: {quien}")
        if quien in vistos:
            errores.append(f"Voto repetido: {quien}")
        vistos.add(quien)
        if v.get("voto") not in VOTOS:
            errores.append(f"{quien}: el voto debe ser A_FAVOR, A_LA_ESPERA o EN_CONTRA")
        c = v.get("confianza")
        if not isinstance(c, (int, float)) or not 0 <= c <= 100:
            errores.append(f"{quien}: la confianza debe ser un número de 0 a 100")
        if len((v.get("frase") or "").split()) > 25:
            errores.append(f"{quien}: la frase pasa de 25 palabras")
        if not v.get("frase"):
            errores.append(f"{quien}: falta la frase")
        if not (1 <= len(v.get("razones") or []) <= 3):
            errores.append(f"{quien}: hacen falta entre 1 y 3 razones")
        if not v.get("cambiaria"):
            errores.append(f"{quien}: falta qué le haría cambiar de voto")
    faltan = ids - vistos
    if faltan and not parcial:
        errores.append("Faltan votos de: " + ", ".join(sorted(faltan)))
    g = votos.get("gestor") or {}
    if not parcial:
        if g.get("veredicto") not in VEREDICTOS:
            errores.append("gestor.veredicto debe ser uno de: " + " | ".join(VEREDICTOS))
        for campo in ("resumen", "lo_mejor", "lo_peor", "riesgos", "que_cambiaria"):
            if not g.get(campo):
                errores.append(f"gestor.{campo} está vacío")
        if not votos.get("contraste"):
            errores.append("Falta el contraste de precio, beneficio y deuda con una segunda fuente (contraste)")
    return errores


def calcular(metricas, votos, criterios):
    por_id = {i["id"]: i for i in criterios["inversores"]}
    check = {c["id"]: c for c in metricas["checklist"]}
    lista = votos.get("votos", [])
    marcador = {k: sum(1 for v in lista if v.get("voto") == k) for k in VOTOS}
    peso = sum(v["confianza"] for v in lista) or 1
    nota = round(sum(VOTOS[v["voto"]] * v["confianza"] for v in lista) / peso * 100)

    grupos = {}
    for v in lista:
        inv = por_id.get(v["id"], {})
        g = str(inv.get("grupo"))
        grupos.setdefault(g, {"nombre": criterios["grupos"].get(g, g), **{k: 0 for k in VOTOS}})
        grupos[g][v["voto"]] += 1
    estilos = {"valor": {k: 0 for k in VOTOS}, "otros": {k: 0 for k in VOTOS}}
    for v in lista:
        e = "valor" if por_id.get(v["id"], {}).get("estilo") == "valor" else "otros"
        estilos[e][v["voto"]] += 1

    revisar = []
    for v in lista:
        c = check.get(v["id"])
        if not c or c["con_dato"] == 0:
            continue
        cuota = c["cumple"] / c["con_dato"]
        if v["voto"] == "A_FAVOR" and cuota < 0.34:
            revisar.append(f"{c['nombre']} vota A FAVOR cumpliendo solo {c['cumple']} de {c['con_dato']} de sus criterios.")
        if v["voto"] == "EN_CONTRA" and cuota >= 0.8:
            revisar.append(f"{c['nombre']} vota EN CONTRA cumpliendo {c['cumple']} de {c['con_dato']} de sus criterios.")
    return {
        "marcador": marcador, "nota": nota,
        "formula_nota": "Σ(puntos × confianza) / Σ confianza × 100, con A FAVOR = 1, A LA ESPERA = 0,5 y EN CONTRA = 0",
        "por_grupo": grupos, "por_estilo": estilos,
        "aviso_sesgo": (f"El consejo tiene {sum(1 for i in criterios['inversores'] if i.get('estilo') == 'valor')} inversores de "
                        f"valor de {len(criterios['inversores'])}: en empresas caras tiende a salir A LA ESPERA. "
                        "Mira también el desglose por estilo."),
        "votos_a_revisar": revisar,
    }


def main():
    if len(sys.argv) < 2:
        sys.exit("Uso: python3 consejo.py carpeta_del_analisis [--parcial]")
    carpeta = sys.argv[1]
    parcial = "--parcial" in sys.argv
    metricas, votos, criterios = cargar(carpeta)
    errores = validar(votos, criterios, parcial)
    if errores:
        print("votos.json no es válido:")
        for e in errores:
            print("  -", e)
        sys.exit(1)
    res = calcular(metricas, votos, criterios)
    with open(os.path.join(carpeta, "consejo.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    mc = res["marcador"]
    print(f"Marcador: {mc['A_FAVOR']} a favor · {mc['A_LA_ESPERA']} a la espera · {mc['EN_CONTRA']} en contra · nota {res['nota']}/100")
    for nombre, e in res["por_estilo"].items():
        print(f"  {nombre:<6}: {e['A_FAVOR']}-{e['A_LA_ESPERA']}-{e['EN_CONTRA']}")
    for r in res["votos_a_revisar"]:
        print("  REVISAR:", r)


if __name__ == "__main__":
    main()
