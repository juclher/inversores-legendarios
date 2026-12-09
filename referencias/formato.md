# Formato de votos.json

El gestor lo escribe en la carpeta del análisis después de recibir los votos de los agentes.
`scripts/consejo.py` lo valida y sale con error si falta algo.

```json
{
  "empresa": "Inditex",
  "ticker": "ITX.MC",
  "contexto_usuario": "Para tenerla 10 años",
  "contraste": [
    {"dato": "Precio", "yahoo": "59,80 €", "otra_fuente": "59,80 €", "coincide": true, "fuente": "Web de BME, cierre 07/12/2026 — https://…"},
    {"dato": "Beneficio neto anual", "yahoo": "6.220 M€", "otra_fuente": "6.220 M€", "coincide": true, "fuente": "Cuentas anuales FY2025 — https://…"},
    {"dato": "Deuda neta", "yahoo": "…", "otra_fuente": "…", "coincide": false, "fuente": "…"}
  ],
  "avisos": ["Inditex publicó sus resultados de 9 meses el 02/12/2026; Yahoo aún no los tiene. Los agentes los han usado."],
  "fuentes": ["Inditex, resultados 9M 2026 (02/12/2026) — https://…"],
  "votos": [
    {
      "id": "graham",
      "voto": "EN_CONTRA",
      "confianza": 85,
      "frase": "Cotiza a 29,6 veces beneficios y a 10,4 veces su valor contable: muy lejos de lo que Graham pagaría.",
      "razones": ["PER 29,6 frente a 15 como máximo", "P/VC 10,4 frente a 1,5", "Precio 2,6 veces el número de Graham"],
      "cambiaria": "Un precio por debajo de 23 € (su número de Graham)."
    }
  ],
  "gestor": {
    "veredicto": "BUENA EMPRESA, PRECIO EXIGENTE",
    "resumen": "Dos o tres frases con el porqué del veredicto, con cifras.",
    "lo_mejor": ["…"],
    "lo_peor": ["…"],
    "riesgos": ["…"],
    "que_cambiaria": ["El dato concreto que hay que mirar en los próximos resultados"],
    "precio_orientativo": 45.0,
    "precio_orientativo_razon": "Por qué ese precio y cuántos inversores verían margen a partir de él.",
    "correcciones": ["Cifras que algún agente usó mal y cómo se corrigieron (vacío si ninguna)."]
  }
}
```

- `id`: graham, buffett, munger, burry, pabrai, parames, lynch, fisher, wood, druckenmiller, ackman, taleb, damodaran.
- `voto`: `A_FAVOR`, `A_LA_ESPERA` o `EN_CONTRA`.
- `veredicto`: `INTERESANTE A ESTE PRECIO`, `BUENA EMPRESA, PRECIO EXIGENTE`, `EL CONSEJO SE DIVIDE` o `NO PASA EL FILTRO`.
- `precio_orientativo`: número o `null` si la mayoría no vería margen a ningún precio razonable.
- Todo en español; cifras con coma decimal.

# Formato de ajustes.json (opcional)

Cifras contrastadas que mandan sobre las de Yahoo, por ejemplo porque la empresa acaba de publicar
resultados y Yahoo aún no los tiene. Solo cifras comprobadas, siempre con su fuente.

```json
{"fuente": "Inditex, resultados 9M 2026 (02/12/2026) — https://…",
 "fecha": "2026-10-31",
 "valores": {"beneficio_12m": 6581000000, "ventas_12m": 41768000000}}
```

Claves válidas: `precio`, `acciones`, `ventas_12m`, `beneficio_12m`, `ebit_12m`, `ebitda_12m`, `fcf_12m`,
`patrimonio`, `deuda_total`, `caja`. Importes en la moneda de cotización, sin redondear a millones.

# Comparar dos empresas

En `votos.json` de cada empresa, el gestor añade `"comparacion"`: 3-4 frases con cuál prefiere el consejo,
por cuántos votos y por qué (el mismo texto en las dos). El informe conjunto se crea con
`python3 SKILL_DIR/scripts/informe.py analisis/TICKER1 analisis/TICKER2`.
