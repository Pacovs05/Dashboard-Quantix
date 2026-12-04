# Sistema visual del tablero · LeadSales × Quantix

Este documento explica **por qué el tablero se ve como se ve**, para que cualquier persona pueda agregar pantallas sin
romper la consistencia. Atiende el comentario del Prof. Gustavo Romero: *"no está documentada la paleta con el uso de
cada color ni la decisión tipográfica"*. Los valores viven en `app/estilos.py` y `.streamlit/config.toml`.

## 1. Principios
1. **La pregunta va primero.** Cada gráfica se titula con la pregunta de negocio que contesta ("¿En qué mes del onboarding se van más?"), seguida de la respuesta corta en gris.
2. **Un color, un significado.** El morado señala lo que hay que mirar; el resto se apaga en grises y lilas. Ningún color significa dos cosas.
3. **Honestidad visible.** Cada gráfica lleva un rótulo de solidez de la evidencia y un pie con unidad, población, periodo y fuente. Los grupos con menos de 20 cuentas se muestran en gris como "no evaluable".
4. **Nada depende solo del color.** Toda distinción se refuerza con forma (●◆▲■, rombo vs círculo), texto o línea punteada.

## 2. Paleta y uso de cada color

| Muestra | Nombre (`PAL`) | HEX | Uso (y solo ese uso) | Contraste sobre blanco |
|---|---|---|---|---|
| 🟪 | `morado` | `#4338CA` | Dato principal y barra que hay que mirar primero; botones y controles activos; rótulo "Observado"; inicio del degradado de la banda de título | 7.9 : 1 (AA texto normal) |
| 🟪 | `medio` | `#5F4CE5` | Datos secundarios (barras de comparación) y rótulo "Estimado" | 5.8 : 1 (AA) |
| 🟪 | `claro` | `#7B61FF` | Acentos: borde de la idea clave, final del degradado, banda de capacidad (15% de opacidad), foco | 4.2 : 1 (solo texto grande o elementos gráficos) |
| 🟦 | `lila` | `#A5B4FC` | Relleno del grupo de referencia en cajas y comparaciones. **Nunca para texto** | 2.0 : 1 |
| ⬛ | `texto` | `#1F2937` | Todo el texto de lectura | 14.7 : 1 |
| ⬜ | `gris` | `#6B7280` | Texto secundario, notas al pie, líneas de promedio, grupo "sin la señal", rótulos "Hipótesis" y "Escenario" | 4.8 : 1 (AA) |
| ⬜ | `borde` | `#E5E7EB` | Rejillas, bordes de tarjetas y barras "no evaluable" | — |
| ⬜ | `fondo` | `#F7F7FB` | Barra lateral y fondo de tarjetas | — |
| ⬜ | `idea` | `#F5F3FF` | Fondo de la idea clave de cada pantalla (texto encima: 13.4 : 1) | — |
| 🟧 | `ambar` | `#B45309` | Umbrales operativos: línea de capacidad KAM, K elegido, borde de avisos. **No significa "malo"** | 5.0 : 1 (AA) |
| 🟫 | `aviso_texto` sobre `aviso_fondo` | `#7C2D12` / `#FFF7ED` | Avisos de método ("el puntaje solo desempata") | 8.8 : 1 |

**Por qué morados:** son los colores de marca de LeadSales, así que el tablero se siente propio del socio y no de una
herramienta externa. Se descartó el rojo/verde (semáforo) por dos razones: (a) induce a leer "riesgo" como certeza
y (b) es la combinación más difícil para personas con daltonismo.

**Orden de series categóricas:** `morado → medio → claro → lila → gris` (`SERIE`). Con más de 5 series se agrupa en "otros".

## 3. Tipografía

| Elemento | Fuente | Tamaño | Peso | Color |
|---|---|---|---|---|
| Título de pantalla (banda) | Inter | 23 px (1.45 rem) | 700 | blanco sobre degradado |
| Pregunta de cada gráfica | Inter | 19 px (h4) | 600 | `texto` |
| Respuesta corta bajo la pregunta | Inter | 14 px | 400 | `gris` |
| Cuerpo, tablas, ejes | Inter | 13 px | 400 | `texto` |
| Notas al pie (unidad, base, fuente) | Inter | 12.5 px | 400 | `gris` |
| Números de indicadores | Inter | 32 px | 600 | `morado` |
| Rótulos de evidencia (chips) | Inter | 11.5 px | 600 | blanco sobre su color |

**Por qué Inter:** es una sans serif diseñada para pantalla, con números tabulares (las cifras de una tabla quedan
alineadas) y buena lectura en tamaños chicos como las notas al pie. Si no carga (sin internet), el tablero cae a
Segoe UI / Roboto / Arial, con métricas parecidas. Se usa **una sola familia**: la jerarquía se marca con tamaño y peso,
no con fuentes distintas.

## 4. Rótulos de evidencia (chips)

| Chip | Color | Cuándo usarlo |
|---|---|---|
| ● Observado | `morado` | Conteos y tasas reales de los datos (curva de permanencia, motivos) |
| ◆ Estimado | `medio` | Salidas de un modelo (puntaje, perfiles, curvas por K) |
| ▲ Hipótesis | `gris` | Asociaciones entre una señal y la baja: no prueban causa |
| ■ Escenario | `gris` | Cálculos con supuestos del equipo (horas por acción, tamaño del piloto) |

## 5. Componentes

| Componente | Dónde | Regla |
|---|---|---|
| Banda de título | Arriba de cada pantalla | Nombre de la pantalla + filtro activo + fecha de los datos |
| Idea clave | Debajo de la banda | Máximo 2 líneas: qué responde la pantalla y la conclusión principal |
| Aviso | Pantallas con modelo | Fondo ámbar claro; solo para límites de método, no para alarmas de negocio |
| Indicador | Resumen | Valor grande + nota con el denominador ("298 de 986 altas"); sin flechas verde/rojo |
| Gráfica | Todas | Pregunta + chip + respuesta corta + gráfica + nota al pie |
| Tabla priorizada | Cuentas de esta semana | Columna "Por qué" en palabras antes que cualquier número; fila seleccionable → ficha |
| Ficha de cuenta | Ventana emergente | Checklist ✅/❌ de los días 0–30 + acción, responsable y tipo de decisión |

## 6. Reglas para gráficas
- Barras con **intervalo de confianza 95%** (Wilson) y la cifra escrita con su base: "33.9% (59/174)".
- **Promedio** como línea gris punteada con su etiqueta.
- **Umbral operativo** (capacidad, K) como línea ámbar discontinua.
- Eje Y en porcentaje empieza en 0. Sin 3D, sin pasteles y sin doble eje.
- Hover con el mismo texto que la etiqueta, más el denominador.
- Grupos con n < 20: barra `borde` y texto "no evaluable (n<20)".

## 7. Cómo agregar una pantalla nueva sin romper la consistencia
1. `banda()` con el nombre de la pantalla y `idea()` con la conclusión principal.
2. Por cada gráfica: `encabezado(pregunta, estado, respuesta)`, luego la figura de Plotly (la plantilla `leadsales` ya aplica la fuente, los colores y la rejilla) y luego `nota()` con la base.
3. Usa solo colores de `PAL`. Si necesitas un significado nuevo, agrégalo a esta tabla antes de usarlo.
