"""
Sistema visual del tablero (paleta, tipografía, rótulos de evidencia y estilo de gráficas).
La documentación de cada decisión está en docs/diseno/sistema_visual.md: si cambias un valor aquí, cámbialo allá.
"""
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# ---------------------------------------------------------------- paleta (cada color tiene UN uso)
PAL = {
    "morado":      "#4338CA",  # dato principal, títulos de gráfica, botones, la barra que hay que mirar primero
    "medio":       "#5F4CE5",  # datos secundarios y rótulo «Estimado»
    "claro":       "#7B61FF",  # acentos: borde de la idea clave, banda de capacidad, foco de controles
    "lila":        "#A5B4FC",  # relleno de comparación (grupo de referencia); nunca para texto
    "texto":       "#1F2937",  # todo el texto de lectura
    "gris":        "#6B7280",  # texto secundario, notas, líneas de promedio, grupo «sin la señal», rótulo «Hipótesis/Escenario»
    "borde":       "#E5E7EB",  # rejillas, bordes de tarjetas, barras «no evaluable»
    "fondo":       "#F7F7FB",  # fondo de barra lateral y tarjetas
    "idea":        "#F5F3FF",  # fondo de la idea clave de cada pantalla
    "ambar":       "#B45309",  # advertencias y umbrales operativos (capacidad, K elegido); nunca como «malo»
    "aviso_fondo": "#FFF7ED",  # fondo de avisos de método
    "aviso_texto": "#7C2D12",  # texto de avisos de método
    "blanco":      "#FFFFFF",
}
SERIE = [PAL["morado"], PAL["medio"], PAL["claro"], PAL["lila"], PAL["gris"]]   # orden de series categóricas
FUENTE = "Inter, 'Segoe UI', Roboto, Arial, sans-serif"

# Rótulo de solidez de la evidencia: símbolo + palabra + color (nunca solo color)
ESTADO = {
    "obs": ("● Observado", PAL["morado"], "Conteo real de los datos"),
    "est": ("◆ Estimado", PAL["medio"], "Sale de un modelo"),
    "hip": ("▲ Hipótesis", PAL["gris"], "Asociación; no prueba causa"),
    "esc": ("■ Escenario", PAL["gris"], "Cálculo con supuestos del equipo"),
}

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stDataFrame {{font-family: {FUENTE};}}
.block-container {{padding-top: 1.1rem; max-width: 1400px;}}
h1, h2, h3, h4 {{color: {PAL['texto']}; font-weight: 600; letter-spacing: -0.01em;}}
.banda {{background: linear-gradient(90deg, {PAL['morado']}, {PAL['claro']}); color: white; padding: 14px 20px; border-radius: 10px; margin-bottom: 10px;}}
.banda h2 {{margin: 0; font-size: 1.45rem; color: white; font-weight: 700;}}
.banda p {{margin: 2px 0 0; font-size: .85rem; opacity: .95;}}
.chip {{display: inline-block; font-size: .72rem; font-weight: 600; color: white; border-radius: 4px; padding: 2px 7px; margin-left: 6px; vertical-align: middle;}}
.idea {{background: {PAL['idea']}; border-left: 4px solid {PAL['claro']}; padding: 10px 14px; border-radius: 6px; font-size: .95rem; margin: 4px 0 12px; color: {PAL['texto']};}}
.aviso {{background: {PAL['aviso_fondo']}; border: 1px solid {PAL['ambar']}; color: {PAL['aviso_texto']}; padding: 8px 12px; border-radius: 6px; font-size: .86rem; margin-bottom: 8px;}}
.respuesta {{color: {PAL['gris']}; font-size: .9rem; margin: -6px 0 4px;}}
.nota {{color: {PAL['gris']}; font-size: .78rem; margin-top: -6px;}}
div[data-testid="stMetricValue"] {{color: {PAL['morado']}; font-weight: 600;}}
section[data-testid="stSidebar"] {{background: {PAL['fondo']};}}
</style>"""


def aplicar_css():
    st.markdown(CSS, unsafe_allow_html=True)


def chip(estado):
    etiqueta, color, ayuda = ESTADO[estado]
    return f"<span class='chip' style='background:{color}' title='{ayuda}'>{etiqueta}</span>"


def banda(titulo, subtitulo):
    st.markdown(f"<div class='banda'><h2>{titulo}</h2><p>{subtitulo}</p></div>", unsafe_allow_html=True)


def encabezado(pregunta, estado, respuesta=None):
    """Cada gráfica se titula con la pregunta de negocio, su rótulo de evidencia y la respuesta corta."""
    st.markdown(f"#### {pregunta} {chip(estado)}", unsafe_allow_html=True)
    if respuesta:
        st.markdown(f"<div class='respuesta'>{respuesta}</div>", unsafe_allow_html=True)


def idea(texto):
    st.markdown(f"<div class='idea'>{texto}</div>", unsafe_allow_html=True)


def aviso(texto):
    st.markdown(f"<div class='aviso'>⚠ {texto}</div>", unsafe_allow_html=True)


def nota(texto):
    """Pie de gráfica: unidad, población, periodo y fuente."""
    st.markdown(f"<div class='nota'>{texto}</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------- plantilla de Plotly
pio.templates["leadsales"] = go.layout.Template(layout=go.Layout(
    font=dict(family=FUENTE, size=13, color=PAL["texto"]), colorway=SERIE,
    plot_bgcolor="white", paper_bgcolor="white", hoverlabel=dict(bgcolor="white", font=dict(family=FUENTE)),
    margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=1.1, x=0),
    xaxis=dict(showgrid=False, linecolor=PAL["borde"], ticks=""),
    yaxis=dict(gridcolor=PAL["borde"], zeroline=False, rangemode="tozero")))
pio.templates.default = "leadsales"
