# Powerball Quant Lab v4 · Auditoría exploratoria de sesgo físico

Base: 443 sorteos (19/04/2018 a 08/10/2026, no actualizada a diciembre de 2026). Fuente secundaria pendiente de validación completa contra el operador. Simulación Monte Carlo 1.200 veces, semilla 731.

## Resultados observados

| Prueba | p-valor |
|---|---:|
| Frecuencias globales · 35 números | 0,7544 |
| Frecuencias globales · Powerball 1–20 | 0,2415 |
| Máximo |z| entre los 55 números (corrección global) | 0,7694 |
| Cambio entre las dos mitades del histórico (permutación conjunta) | 0,2290 |

La mayor desviación en frecuencia individual observada corresponde al número principal **31** (70 apariciones versus 88,6 esperadas; z≈−2,21). Su p-valor individual sin ajustar es 0,0278, pero el ajuste conservador Bonferroni por examinar 55 valores da p=1,00. Ningún resultado es suficiente para afirmar un sesgo físico.

Modelo estacionario prequential K=100 (sin tuning en 2026): variación media de Brier frente al uniforme **+0,0000127** (IC 95% exploratorio −0,000479 a +0,000477); variación de log-loss Powerball **−0,01620** (IC 95% −0,06864 a +0,03166). Positivo favorece al modelo experimental, y ambos intervalos contienen cero.

## Límites de la inferencia

Los registros tienen los números principales **ordenados de menor a mayor**; no existe orden físico de salida verificable en la base, ni códigos de máquina o conjuntos de bolas. Ninguna inferencia válida sobre posición, pesos, desgaste o identificación de máquinas es posible todavía. El módulo incluye un esquema para registrar evidencia adicional de fuentes verificadas, pero no la inventa.

La ausencia de significancia no prueba que la máquina sea perfecta. El conjunto es limitado para sesgos pequeños; encontrar un patrón retrospectivo no demuestra una ventaja predictiva futura.
