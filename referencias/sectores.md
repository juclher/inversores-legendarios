# Empresas que se miran distinto

`metricas.py` detecta el tipo con el sector y la industria de Yahoo (`tipo_empresa` en metricas.json).

## Bancos (`banco`)
- La deuda es su materia prima: no hay deuda neta, EBITDA, EV/EBIT ni flujo de caja libre comparables.
  Esas métricas salen «sin dato» a propósito y los criterios que las usan no se aplican.
- Lo que importa: ROE frente al coste del capital, precio/valor contable (mejor el tangible si lo encuentras),
  solvencia (ratio CET1, búscalo en sus resultados), morosidad y rentabilidad del dividendo.
- Valor: valor contable por acción × (ROE − g) / (coste del capital − g), con ROE prudente (el mínimo de los
  años), base (la media) y optimista (el máximo).

## Aseguradoras (`aseguradora`)
- Igual que los bancos para deuda y caja. Mira ratio combinado (< 100 % = gana con el seguro), solvencia II y ROE.

## Eléctricas y servicios públicos (`electrica`)
- Invierten casi todo lo que generan: caja libre pequeña o negativa. No se calcula descuento de flujos.
- Mira: PER, rentabilidad y cobertura del dividendo, deuda neta/EBITDA (en el sector 3-4 es habitual: dilo,
  pero el criterio no se cambia), parte regulada del negocio y plan de inversiones.

## Empresas sin beneficios o recién salidas a bolsa
- PER, PEG, número de Graham y valor por flujos saldrán «sin dato». Varios inversores votarán A LA ESPERA con
  poca confianza: es lo correcto, no lo fuerces.

## Cíclicas (materias primas, autos, semiconductores, acero, aerolíneas…)
- Un PER bajo en lo alto del ciclo suele ser una trampa. Mira márgenes frente a su media histórica.

## Alquileres (arrendamientos, NIIF 16)
- Yahoo suma los pasivos por arrendamiento (alquileres de tiendas, oficinas, aviones) a la deuda. Muchas
  empresas, como Inditex, publican su caja o deuda neta **sin** ellos, así que las cifras no coinciden.
- `deuda_neta` incluye alquileres (más prudente, y es la que usan los criterios). `deuda_neta_sin_arrendamientos`
  es la comparable con lo que publica la empresa. En el contraste, compara la misma definición y explica la diferencia.

## Varias clases de acciones (Alphabet, Meta, Berkshire…)
- La ficha de Yahoo da solo las acciones de la clase que cotiza con ese ticker (GOOGL son unas 5.900 M de
  las 12.300 M de Alphabet). `datos.py` usa las acciones implícitas, que suman todas las clases, y lo avisa.
  Sin eso la capitalización sale a la mitad y el PER parece barato.

## Beneficios fuera de la explotación (revalorización de participadas, ventas de negocios)
- Si más del 20 % del beneficio antes de impuestos de doce meses viene de fuera de la explotación,
  `metricas.py` lo avisa y calcula `per_sin_no_operativo` (informativo). Ejemplo: Alphabet en 2026, por la
  revalorización de sus participaciones en empresas no cotizadas.
- No es dinero de la actividad y puede no repetirse. Confírmalo en las cuentas y, si es extraordinario,
  ajusta `beneficio_12m` en `ajustes.json` con la fuente.
