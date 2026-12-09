"""Pruebas de las fórmulas con datos inventados y resultados calculados a mano.

Ejecutar desde la carpeta de la skill:  python3 -m unittest discover tests
"""
import copy
import json
import math
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))
import consejo  # noqa: E402
import metricas  # noqa: E402

with open(os.path.join(RAIZ, "referencias", "criterios.json"), encoding="utf-8") as f:
    CRITERIOS = json.load(f)


def fechas_cotizacion(n):
    from datetime import date, timedelta
    inicio = date(2021, 12, 1)
    return [(inicio + timedelta(days=i)).isoformat() for i in range(n)]


def datos_ejemplo():
    """Empresa ficticia: 100 acciones, precio 20, sin deuda neta, beneficio 10 al año."""
    n = 1300
    cierres = [20.0] * n
    cierres[600] = 40.0  # un máximo intermedio
    return {
        "ticker": "PRUEBA", "nombre": "Empresa de prueba", "moneda": "EUR",
        "fuente": "prueba", "fecha_descarga": "2026-12-09",
        "precio": {"valor": 20.0, "fecha": fechas_cotizacion(n)[-1]},
        "acciones_en_circulacion": 100,
        "info": {"sector": "Industrials", "industry": "Specialty Business Services", "heldPercentInsiders": 0.10},
        "anual": {
            "resultados": {
                "fechas": ["2025-12-31", "2024-12-31", "2023-12-31", "2022-12-31"],
                "ventas": [133.1, 121.0, 110.0, 100.0],          # crece un 10 % al año
                "beneficio_bruto": [66.55, 60.5, 55.0, 50.0],
                "beneficio_explotacion": [20.0, 18.0, 16.0, 15.0],
                "ebit": [20.0, 18.0, 16.0, 15.0],
                "ebitda": [25.0, 23.0, 21.0, 20.0],
                "beneficio_neto": [13.31, 12.1, 11.0, 10.0],     # BPA crece un 10 % al año
                "acciones_medias_diluidas": [100, 100, 100, 100],
                "bpa_diluido": [None, None, None, None],
                "tipo_impositivo": [0.25, 0.25, 0.25, 0.25],
                "id": [None] * 4,
            },
            "balance": {
                "fechas": ["2025-12-31", "2024-12-31", "2023-12-31", "2022-12-31"],
                "patrimonio": [100.0, 90.0, 80.0, 70.0],
                "deuda_total": [10.0, 10.0, 10.0, 10.0],
                "caja": [10.0, 10.0, 10.0, 10.0],
                "activo_total": [150.0, 140.0, 130.0, 120.0],
                "capital_invertido": [110.0, 100.0, 90.0, 80.0],
                "acciones_emitidas": [100, 100, 100, 100],
                "activo_corriente": [60.0] * 4, "pasivo_corriente": [20.0] * 4,
            },
            "caja": {
                "fechas": ["2025-12-31", "2024-12-31", "2023-12-31", "2022-12-31"],
                "flujo_caja_libre": [10.0, 9.0, 8.0, 7.0],
                "capex": [-3.0, -3.0, -3.0, -3.0],
                "dividendos_pagados": [-5.0, -5.0, -5.0, -5.0],
            },
        },
        "trimestral": {"resultados": {"fechas": []}, "balance": {"fechas": []}, "caja": {"fechas": []}},
        "cotizacion": {"fechas": fechas_cotizacion(n), "cierre": cierres, "cierre_ajustado": cierres},
        "dividendos": [[f"{a}-06-01", 0.5] for a in (2022, 2023, 2024, 2025, 2026)],
        "avisos": [],
    }


class TestFormulas(unittest.TestCase):
    def setUp(self):
        self.m, self.tipo, _ = metricas.calcular(datos_ejemplo(), CRITERIOS)
        self.v = self.m.v

    def test_tipo(self):
        self.assertEqual(self.tipo, "general")

    def test_per_y_pvc(self):
        self.assertAlmostEqual(self.v("bpa"), 0.1331, places=4)
        self.assertAlmostEqual(self.v("per"), 20 / 0.1331, places=2)
        self.assertAlmostEqual(self.v("pvc"), 20.0, places=4)          # 20 / (100/100)

    def test_numero_graham(self):
        self.assertAlmostEqual(self.v("numero_graham"), math.sqrt(22.5 * 0.1331 * 1.0), places=4)

    def test_crecimientos(self):
        self.assertAlmostEqual(self.v("crecimiento_ventas"), 10.0, places=2)
        self.assertAlmostEqual(self.v("crecimiento_bpa"), 10.0, places=2)
        self.assertAlmostEqual(self.v("peg"), self.v("per") / 10.0, places=2)

    def test_rentabilidades(self):
        self.assertAlmostEqual(self.v("roe_ultimo"), 13.31, places=2)
        self.assertAlmostEqual(self.v("roic_medio"),
                               sum(e * 0.75 / c * 100 for e, c in [(20, 110), (18, 100), (16, 90), (15, 80)]) / 4, places=2)

    def test_deuda_y_caja(self):
        self.assertEqual(self.v("deuda_neta"), 0.0)
        self.assertAlmostEqual(self.v("valor_empresa"), 2000.0)
        self.assertAlmostEqual(self.v("fcf_yield"), 0.5, places=4)       # 10 / 2000
        self.assertAlmostEqual(self.v("ev_ebit"), 100.0, places=4)       # 2000 / 20
        self.assertTrue(self.v("fcf_positivo_todos_los_anos"))
        self.assertAlmostEqual(self.v("ratio_corriente"), 3.0)

    def test_cotizacion(self):
        self.assertAlmostEqual(self.v("caida_desde_maximo"), -50.0, places=4)
        self.assertAlmostEqual(self.v("maxima_caida_5a"), -50.0, places=4)

    def test_dividendo_todos_los_anos(self):
        self.assertTrue(self.v("dividendo_todos_los_anos"))
        self.assertAlmostEqual(self.v("payout"), 5 / 13.31 * 100, places=2)

    def test_dcf_coherente(self):
        # El valor base con crecimiento 10 % debe estar entre el prudente y el optimista.
        self.assertLess(self.v("valor_prudente"), self.v("valor_base"))
        self.assertLess(self.v("valor_base"), self.v("valor_optimista"))
        # El crecimiento implícito reproduce el precio.
        p = CRITERIOS["parametros_valoracion"]
        g = self.v("crecimiento_implicito") / 100
        ev = metricas.dcf(10.0, g, p, p["anos_crecimiento_alto"], p["anos_totales"])
        self.assertAlmostEqual(ev, 2000.0, delta=0.5)

    def test_dcf_a_mano(self):
        # Crecimiento constante igual al final → fórmula de Gordon: F(1+g)/(r−g).
        p = dict(CRITERIOS["parametros_valoracion"])
        valor = metricas.dcf(10.0, p["crecimiento_final"], p, 5, 10)
        self.assertAlmostEqual(valor, 10 * 1.02 / (0.09 - 0.02), places=6)

    def test_sin_dato_no_cumple(self):
        check = metricas.evaluar(self.m, self.tipo, CRITERIOS)
        fisher = next(c for c in check if c["id"] == "fisher")
        id_ventas = next(c for c in fisher["criterios"] if c["metrica"] == "id_sobre_ventas")
        self.assertIsNone(id_ventas["cumple"])

    def test_banco_no_usa_deuda(self):
        d = datos_ejemplo()
        d["info"]["industry"] = "Banks - Diversified"
        m, tipo, _ = metricas.calcular(d, CRITERIOS)
        self.assertEqual(tipo, "banco")
        self.assertIsNone(m.v("deuda_neta_ebitda"))
        self.assertIsNotNone(m.v("valor_base"))
        check = metricas.evaluar(m, tipo, CRITERIOS)
        burry = next(c for c in check if c["id"] == "burry")
        self.assertIn("pvc", [c["metrica"] for c in burry["criterios"]])
        self.assertNotIn("ev_ebit", [c["metrica"] for c in burry["criterios"]])

    def test_perdidas(self):
        d = datos_ejemplo()
        d["anual"]["resultados"]["beneficio_neto"] = [-5.0, 12.1, 11.0, 10.0]
        m, _, _ = metricas.calcular(d, CRITERIOS)
        self.assertIsNone(m.v("per"))
        self.assertIsNone(m.v("numero_graham"))
        self.assertFalse(m.v("beneficio_todos_los_anos"))


class TestNoOperativo(unittest.TestCase):
    def test_sin_dato_no_hay_per_sin(self):
        m, _, _ = metricas.calcular(datos_ejemplo(), CRITERIOS)
        self.assertIsNone(m.v("per_sin_no_operativo"))

    def test_plusvalia_grande(self):
        d = datos_ejemplo()
        for q in (d["trimestral"]["resultados"], d["anual"]["resultados"]):
            q.pop("resultado_no_operativo", None)
            q.pop("beneficio_antes_impuestos", None)
            q.pop("impuestos", None)
        r = d["anual"]["resultados"]
        r["beneficio_antes_impuestos"] = [20.0, None, None, None]
        r["impuestos"] = [5.0, None, None, None]          # 25 %
        r["resultado_no_operativo"] = [8.0, None, None, None]
        m, _, _ = metricas.calcular(d, CRITERIOS)
        recurrente = m.v("beneficio_12m") - 8.0 * 0.75
        self.assertAlmostEqual(m.v("per_sin_no_operativo"), m.v("capitalizacion") / recurrente, places=3)
        self.assertTrue(any("fuera de la explotación" in a for a in d["avisos"]))


class TestAjustes(unittest.TestCase):
    def test_ajuste_beneficio(self):
        aj = {"fuente": "prueba", "valores": {"beneficio_12m": 26.62}}
        m, _, _ = metricas.calcular(datos_ejemplo(), CRITERIOS, aj)
        self.assertAlmostEqual(m.v("bpa"), 0.2662, places=4)
        self.assertIn("ajuste", m.m["beneficio_12m"]["cuenta"])

    def test_sin_ajustes_igual(self):
        a, _, _ = metricas.calcular(datos_ejemplo(), CRITERIOS)
        b, _, _ = metricas.calcular(datos_ejemplo(), CRITERIOS, {"fuente": "x", "valores": {}})
        self.assertEqual(a.v("per"), b.v("per"))


class TestConsejo(unittest.TestCase):
    def votos(self, reparto):
        ids = [i["id"] for i in CRITERIOS["inversores"]]
        return {"votos": [{"id": i, "voto": v, "confianza": 80, "frase": "Frase con 1 cifra.",
                           "razones": ["r"], "cambiaria": "c"} for i, v in zip(ids, reparto)],
                "gestor": {"veredicto": "EL CONSEJO SE DIVIDE", "resumen": "x", "lo_mejor": ["x"], "lo_peor": ["x"],
                           "riesgos": ["x"], "que_cambiaria": ["x"]},
                "contraste": [{"dato": "Precio"}]}

    def test_nota(self):
        reparto = ["A_FAVOR"] * 2 + ["A_LA_ESPERA"] * 8 + ["EN_CONTRA"] * 3
        m, tipo, _ = metricas.calcular(datos_ejemplo(), CRITERIOS)
        met = {"checklist": metricas.evaluar(m, tipo, CRITERIOS)}
        r = consejo.calcular(met, self.votos(reparto), CRITERIOS)
        self.assertEqual(r["marcador"], {"A_FAVOR": 2, "A_LA_ESPERA": 8, "EN_CONTRA": 3})
        self.assertEqual(r["nota"], round((2 * 1 + 8 * 0.5) / 13 * 100))
        self.assertEqual(sum(r["por_estilo"]["valor"].values()), 6)

    def test_validacion(self):
        v = self.votos(["A_FAVOR"] * 13)
        self.assertEqual(consejo.validar(v, CRITERIOS, False), [])
        malo = copy.deepcopy(v)
        malo["votos"][0]["voto"] = "COMPRAR"
        malo["votos"][1]["frase"] = " ".join(["palabra"] * 30)
        malo["votos"].pop()
        errores = consejo.validar(malo, CRITERIOS, False)
        self.assertEqual(len(errores), 3)


if __name__ == "__main__":
    unittest.main()
