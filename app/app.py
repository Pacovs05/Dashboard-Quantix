"""
Tablero de churn en onboarding · LeadSales · Equipo Quantix

Herramienta de soporte a la decisión para Customer Success / Health Maintenance:
a quién revisar cada semana, en qué momento y con qué acción, dentro de la capacidad del equipo KAM.

- Consume solo datos limpios y sin fuga (data/processed/) y modelos ya entrenados (models/*.joblib).
- Unidad de análisis: cuenta. Corte: día 30 desde el alta. Horizonte: baja en los días 31–90.

Correr:  streamlit run app/app.py
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
st.set_page_config(page_title="LeadSales · Churn en onboarding", page_icon="📉", layout="wide")

import estilos as E          # noqa: E402  (después de set_page_config)
import motor as M            # noqa: E402

PAL = E.PAL
E.aplicar_css()


@st.cache_resource(show_spinner="Cargando datos y modelos…")
def cargar():
    return M.cargar()


try:
    B = cargar()
except FileNotFoundError as e:
    st.error(f"Falta un archivo: {e.filename}. Corre primero `python data/preparar_datos.py` y `python models/entrenar_modelos.py` (ver README).")
    st.stop()
except Exception as e:   # p. ej. versiones de scikit-learn distintas a las de los .joblib
    st.error(f"No se pudieron cargar los modelos ({type(e).__name__}). Instala las versiones de requirements.txt o vuelve a correr "
             "`python models/entrenar_modelos.py`.")
    st.stop()
PAR, META, MOD = B["par"], B["meta"], B["modelos"]
CORTE = pd.Timestamp(PAR["corte_datos"]).strftime("%d-%b-%Y")
pct = lambda x: "—" if x is None or pd.isna(x) else f"{100 * x:.1f}%"


# ---------------------------------------------------------------- gráficas reutilizables
def barras_tasa(grupos, promedio=None, alto=330):
    """Barras de % de baja con IC95; los grupos con n<20 se muestran como 'no evaluable'."""
    x, y, e1, e2, txt, col = [], [], [], [], [], []
    for nombre, r, color in grupos:
        if r is None:
            x.append(f"{nombre}<br><b>no evaluable</b> (n<20)"); y.append(0); e1.append(0); e2.append(0); txt.append("no evaluable"); col.append(PAL["borde"])
        else:
            x.append(f"{nombre}<br><b>{pct(r['t'])}</b> ({r['k']}/{r['n']})"); y.append(r["t"]); e1.append(r["hi"] - r["t"]); e2.append(r["t"] - r["lo"])
            txt.append(f"{pct(r['t'])} ({r['k']}/{r['n']}) · IC95 {pct(r['lo'])}–{pct(r['hi'])}"); col.append(color)
    fig = go.Figure(go.Bar(x=x, y=y, marker_color=col, text=txt, textposition="none",
                           error_y=dict(type="data", symmetric=False, array=e1, arrayminus=e2, color=PAL["gris"]),
                           hovertemplate="%{text}<extra></extra>"))
    if promedio is not None:
        fig.add_hline(y=promedio, line_dash="dot", line_color=PAL["gris"], annotation_text=f"promedio {pct(promedio)}", annotation_position="top right")
    fig.update_layout(height=alto, showlegend=False)
    fig.update_yaxes(title="% de baja", tickformat=".0%", range=[0, max([v + e for v, e in zip(y, e1)] + [0.3]) * 1.2])
    return fig


def mostrar(fig):
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


# ---------------------------------------------------------------- barra lateral: menú + filtros
PAGINAS = ["1 · Resumen", "2 · Cuentas de esta semana", "3 · Señales tempranas", "4 · Qué hacer con cada perfil",
           "5 · Motivos de baja", "6 · Revisar mis cuentas", "7 · Cómo funciona el modelo"]
with st.sidebar:
    st.markdown(f"<h3 style='color:{PAL['morado']};margin-bottom:0'>LeadSales</h3><span style='color:{PAL['gris']}'>Churn en los primeros 90 días</span>",
                unsafe_allow_html=True)
    pagina = st.radio("Menú", PAGINAS, label_visibility="collapsed")
    st.divider()
    filtros_activos = not pagina.startswith(("6", "7"))
    st.markdown("**Filtros**" + ("" if filtros_activos else " <span style='color:#6B7280;font-size:.8rem'>(no aplican en esta pantalla)</span>"), unsafe_allow_html=True)
    seg = st.multiselect("Segmento", sorted(B["altas"].segmento.dropna().unique()), placeholder="Todos", disabled=not filtros_activos,
                         help="WhatsApp API tiene onboarding de un mes; Básico/Leads es self-serve.")
    planes = st.multiselect("Plan", sorted(B["altas"].plan.dropna().unique()), placeholder="Todos", disabled=not filtros_activos)
    meses = sorted(m for m in B["altas"].cohorte.unique() if (B["altas"].cohorte == m).sum() >= M.N_MIN)
    coh = st.multiselect("Mes de alta", meses, placeholder="Todos", disabled=not filtros_activos,
                         help="Compara cohortes para ver si un cambio en el onboarding movió la baja.")
    st.caption(f"Datos al {CORTE}. Grupos con menos de {M.N_MIN} cuentas se marcan como no evaluables.")
    st.markdown(" ".join(E.chip(k) for k in E.ESTADO), unsafe_allow_html=True)
    st.caption("● conteo real · ◆ sale de un modelo · ▲ asociación, no causa · ■ cálculo con supuestos del equipo")


def filtra(df):
    if seg: df = df[df.segmento.isin(seg)]
    if planes: df = df[df.plan.isin(planes)]
    if coh: df = df[df.cohorte.isin(coh)]
    return df


A, F, F60 = filtra(B["altas"]), filtra(B["d30"]), filtra(B["d60"])
etiqueta = " · ".join(x for x in [", ".join(seg), ", ".join(planes), ", ".join(coh)] if x) or "Todas las cuentas"
E.banda(pagina.split(" · ")[1], f"Filtro: {etiqueta} · datos al {CORTE}" if filtros_activos else f"Modelos entrenados el {META['fecha_entrenamiento']} · datos al {CORTE}")
if filtros_activos and A.empty:
    st.warning("No hay cuentas con estos filtros. Quita alguno para ver resultados.")
    st.stop()


# =====================================================================
# 1 · RESUMEN
# =====================================================================
if pagina.startswith("1"):
    b90 = A.dur <= 90
    E.idea(f"<b>3 de cada 10 cuentas nuevas se van antes de cumplir 90 días</b> ({int(b90.sum())} de {len(A)}). El momento más delicado es el "
           "<b>segundo mes</b> (días 31–60): por eso proponemos revisar cada cuenta al llegar a su día 30, y otra vez en el día 60."
           if etiqueta == "Todas las cuentas" else f"Con este filtro, {pct(b90.mean())} de las altas se van antes de 90 días ({int(b90.sum())} de {len(A)}).")
    H = st.segmented_control("Horizonte de la primera tarjeta", [30, 60, 90], default=90, format_func=lambda h: f"{h} días")
    H = H or 90
    c = st.columns(4)
    bh = A.dur <= H
    c[0].metric(f"Se van antes de {H} días", pct(bh.mean())); c[0].caption(f"{int(bh.sum())} de {len(A)} altas desde mar-2026")
    c[1].metric("Se van entre el día 31 y el 90", pct(F.y_baja_31_90.mean()) if len(F) else "—"); c[1].caption(f"{int(F.y_baja_31_90.sum())} de {len(F)} activas al día 30")
    mrr = F.loc[F.y_baja_31_90 == 1, "mrr_mes0_usd"].sum()
    c[2].metric("MRR mensual de esas cuentas", f"${mrr:,.0f}", help="MRR del primer mes (antes de la baja) de las cuentas que se fueron en días 31–90")
    c[2].caption(f"USD/mes en riesgo ({pct(mrr / F.mrr_mes0_usd.sum()) if len(F) else '—'} del MRR); no es pérdida evitable")
    c[3].metric("Llegan a su día 30 cada semana", f"{F.groupby('semana_dia30').size().mean():.0f}" if len(F) else "—")
    c[3].caption(f"promedio semanal · capacidad KAM: {M.CAPACIDAD[0]}–{M.CAPACIDAD[1]}")

    izq, der = st.columns(2)
    with izq:
        E.encabezado("¿Cuántas siguen activas día a día?", "obs", "Las caídas coinciden con el día 30 y el 60, es decir, con los cobros.")
        dias = np.arange(0, 91)
        fig = go.Figure()
        for (s, g), color, dash in zip(A.groupby("segmento"), [PAL["morado"], PAL["ambar"]], ["solid", "dash"]):
            fig.add_trace(go.Scatter(x=dias, y=[(~(g.dur <= d)).mean() for d in dias], name=f"{s} (n={len(g)})", line=dict(width=3, shape="hv", color=color, dash=dash),
                                     hovertemplate=f"{s} · día %{{x}}: %{{y:.1%}} siguen activas<extra></extra>"))
        for d in (30, 60): fig.add_vline(x=d, line_dash="dash", line_color=PAL["borde"])
        fig.update_layout(height=340); fig.update_yaxes(range=[0.6, 1.01], tickformat=".0%", title="% de altas activas", rangemode="normal")
        fig.update_xaxes(title="días desde el alta")
        mostrar(fig); E.nota(f"Base: {len(A)} altas desde mar-2026, todas con 90 días de seguimiento. Fuente: perfil_cuentas v3.")
    with der:
        E.encabezado("¿En qué mes del onboarding se van más?", "obs", "El segundo mes concentra el riesgo.")
        riesgo, grupos = len(A), []
        for lo, hi, color in ((0, 30, PAL["medio"]), (31, 60, PAL["morado"]), (61, 90, PAL["medio"])):
            k = int(A.dur.between(lo, hi).sum()); l, h = M.wilson(k, riesgo)
            grupos.append((f"Días {lo}–{hi}", {"k": k, "n": riesgo, "t": k / riesgo, "lo": l, "hi": h} if riesgo >= M.N_MIN else None, color)); riesgo -= k
        mostrar(barras_tasa(grupos, alto=340)); E.nota("% de las cuentas que seguían activas al inicio de cada tramo · IC95 de Wilson.")

    E.encabezado("¿Cambia según el mes de alta y el segmento?", "obs", "WhatsApp API y Básico/Leads se comportan casi igual: el problema no es de un solo plan.")
    t = A.groupby(["cohorte", "segmento"]).agg(n=("dur", "size"), bajas=("dur", lambda s: int((s <= 90).sum()))).reset_index()
    t = t[t.n >= M.N_MIN]; t["tasa"] = t.bajas / t.n
    fig = go.Figure()
    for (s, g), color, dash in zip(t.groupby("segmento"), [PAL["morado"], PAL["ambar"]], ["solid", "dash"]):
        fig.add_trace(go.Scatter(x=g.cohorte, y=g.tasa, name=s, mode="lines+markers", line=dict(dash=dash, width=3, color=color), customdata=g[["bajas", "n"]],
                                 hovertemplate=f"{s} · %{{x}}: %{{y:.1%}} (%{{customdata[0]}}/%{{customdata[1]}})<extra></extra>"))
    fig.update_layout(height=300); fig.update_xaxes(type="category", title="mes de alta"); fig.update_yaxes(tickformat=".0%", title="% se va en ≤90 días")
    mostrar(fig); E.nota("Solo cohortes con 20 o más altas por segmento.")


# =====================================================================
# 2 · CUENTAS DE ESTA SEMANA (pantalla operativa)
# =====================================================================
elif pagina.startswith("2"):
    E.aviso("La lista se arma con <b>alertas simples</b> que cualquiera puede revisar. El puntaje del modelo solo <b>desempata</b>: no es una probabilidad. "
            "Las acciones son <b>candidatas</b>: todavía no está medido cuánto reducen la baja.")
    EV = F[F.particion == "evaluacion"]
    if EV.empty:
        st.warning("No hay cuentas de la evaluación (altas jun–jul) con estos filtros.")
        st.stop()
    semanas = sorted(EV.semana_dia30.dt.date.unique())
    c1, c2 = st.columns([2, 3])
    sem = c1.selectbox("Semana en que las cuentas cumplen 30 días (lunes)", semanas, index=len(semanas) - 1, format_func=lambda d: d.strftime("%d %b %Y"),
                       help="Simulación con cuentas que el modelo no vio al entrenarse (altas de junio–julio).")
    K = c2.slider("¿Cuántas cuentas puede revisar el KAM esta semana? (K)", 5, 40, 10, step=5,
                  help="Capacidad declarada por LeadSales: 30–40 cuentas por semana.")
    S = EV[EV.semana_dia30.dt.date == sem]
    cola = M.lista_semana(S, K)
    horas = sum(M.ALERTAS[r][4] for r in cola.alerta_kam)
    m = st.columns(4)
    m[0].metric("Llegan al día 30 esta semana", len(S))
    m[1].metric("Con una alerta para el KAM", int((S.alerta_kam != "").sum()), help="Pidió cancelar · pago atrasado sin recuperar · uso bajo del primer mes")
    m[2].metric(f"En la lista (máx. {K})", len(cola))
    m[3].metric("Horas KAM estimadas", f"{horas:.1f} h"); m[3].caption("horas por acción: estimación del equipo ■")

    E.encabezado("¿A quién revisar esta semana y con qué acción?", "est", "Elige una fila para abrir la ficha de la cuenta.")
    vista = pd.DataFrame({"#": range(1, len(cola) + 1), "Cuenta": cola.account_id.values,
                          "Factor principal (por qué está en la lista)": cola.alerta_kam.map(lambda r: M.ALERTAS[r][0]).values,
                          "Acción": cola.alerta_kam.map(lambda r: f"{M.ALERTAS[r][1]}: {M.ALERTAS[r][2]}").values,
                          "Avisar también a": cola.avisar_tambien.values, "Decisión": cola.decision.values,
                          "Riesgo en su semana": cola.riesgo.values, "Perfil": cola.perfil.values,
                          "Uso del primer mes": cola.F04_uso_rel.values, "MRR primer mes (USD)": cola.mrr_mes0_usd.round(0).values})
    sel = st.dataframe(vista, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                       column_config={"#": st.column_config.NumberColumn(width="small"),
                                      "Factor principal (por qué está en la lista)": st.column_config.TextColumn(width="large"),
                                      "Riesgo en su semana": st.column_config.TextColumn(help="Tercio del puntaje entre las cuentas que llegan esa semana. No es probabilidad."),
                                      "Acción": st.column_config.TextColumn(width="medium"),
                                      "Uso del primer mes": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
                                      "MRR primer mes (USD)": st.column_config.NumberColumn(format="$%d")})
    if cola.empty:
        st.info("Esta semana ninguna cuenta tiene una alerta para el KAM. Las que tienen fricción de soporte o pago atrasado van directo a esas áreas.")
    st.download_button("⬇ Descargar la lista (CSV)", vista.to_csv(index=False).encode("utf-8"), f"lista_{sem}.csv", "text/csv")
    E.nota("Orden (Decision Engine DE-v1.1): alerta más urgente (pidió cancelar > pago sin recuperar > uso bajo) → más señales → puntaje × MRR. "
           "Las reglas deciden; el modelo solo desempata. Máximo un contacto KAM al mes por cuenta; sin descuentos automáticos.")

    @st.dialog("Ficha de la cuenta", width="large")
    def ficha(r):
        st.markdown(f"### {r.account_id} <span class='chip' style='background:{PAL['medio']}'>{r.perfil}</span>", unsafe_allow_html=True)
        st.caption(f"{r.segmento} · plan {r.plan} · alta {r.fecha_inicio:%d %b %Y} · MRR del primer mes: ${r.mrr_mes0_usd:,.0f} USD")
        izq, der = st.columns([3, 2])
        with izq:
            st.markdown("**Checklist de onboarding (días 0–30)**")
            for texto, ok, det in [
                ("Usó la plataforma al menos la mitad de los días", r.F04_uso_rel >= 0.5, f"{pct(r.F04_uso_rel)} de los días"),
                ("Tuvo reunión de acompañamiento", r.reuniones_acompanamiento > 0, f"{int(r.reuniones_acompanamiento)} reuniones"),
                ("Soporte respondió a tiempo (10 min o menos)", not r.F22_lenta, "sin tickets" if pd.isna(r.minutos_primera_respuesta_humana) else f"{r.minutos_primera_respuesta_humana:.0f} min de mediana"),
                ("Sin pago atrasado", not r.F13_mora, "con pago atrasado" if r.F13_mora else "al corriente"),
                ("No pidió cancelar en un ticket", not r.F12_intencion_cancelar, "pidió cancelar" if r.F12_intencion_cancelar else "—")]:
                st.markdown(f"{'✅' if ok else '❌'} {texto} · <span style='color:{PAL['gris']}'>{det}</span>", unsafe_allow_html=True)
            a = M.ALERTAS.get(r.alerta_kam, ("—", "—", "—", "—", 0))
            st.markdown(f"**Factor principal:** {a[0]}  \n**Acción:** {a[1]} · {a[2]}  \n**Responsable:** {a[3]} · **Decisión:** {r.decision}"
                        + (f"  \n**Avisar también a:** {r.avisar_tambien}" if r.avisar_tambien else ""))
        with der:
            st.markdown(f"**Qué empuja su puntaje** {E.chip('est')}", unsafe_allow_html=True)
            sube, baja = M.explicar(r, MOD["riesgo"])
            for nombre, v in sube.items():
                if v > 0: st.markdown(f"🔺 {nombre}")
            for nombre, v in baja.items():
                if v < 0: st.markdown(f"🔻 {nombre}")
            st.caption("Aporte de cada variable al puntaje de la logística (coeficiente × valor de la cuenta). Asociación, no causa.")
        st.caption(f"Riesgo: tercio {r.riesgo.lower()} de su semana (puntaje {r.puntaje:.3f}; solo ordena, no es probabilidad). Ingreso en juego: ${r.mrr_mes0_usd:,.0f} USD/mes. "
                   "Máximo un contacto KAM cada 30 días por cuenta.")

    if sel.selection.rows:
        ficha(cola.iloc[sel.selection.rows[0]])

    with st.expander("¿Qué tan bueno es este orden? (evaluación con altas de junio–julio)"):
        fig = go.Figure()
        for nombre, etq, color, dash in [("Regla simple (uso bajo)", "Regla simple (uso bajo)", PAL["gris"], "dot"),
                                         ("Nuestro modelo (logística)", "Nuestro modelo (logística)", PAL["morado"], "solid"),
                                         ("Modelo alternativo (XGBoost)", "XGBoost", PAL["lila"], "dash")]:
            d = pd.DataFrame(META["curvas_k"][nombre])
            fig.add_trace(go.Scatter(x=d.K, y=d.recall, name=etq, line=dict(color=color, dash=dash, width=3), customdata=d[["capturadas", "revisadas", "precision"]],
                                     hovertemplate="K=%{x}: atrapa %{y:.0%} de las bajas (%{customdata[0]}) revisando %{customdata[1]}; precisión %{customdata[2]:.0%}<extra>" + etq + "</extra>"))
        fig.add_vline(x=K, line_dash="dash", line_color=PAL["ambar"], annotation_text=f"K = {K}")
        fig.update_layout(height=300); fig.update_yaxes(tickformat=".0%", title="% de las bajas que se revisan", range=[0, 1.02]); fig.update_xaxes(title="cuentas revisadas por semana (K)")
        mostrar(fig)
        r10 = {n: pd.DataFrame(c).set_index("K").loc[10, "recall"] for n, c in META["curvas_k"].items()}
        st.markdown(f"{E.chip('est')} Revisando 10 cuentas por semana, la regla simple encuentra {pct(r10['Regla simple (uso bajo)'])} de las bajas, nuestro modelo "
                    f"{pct(r10['Nuestro modelo (logística)'])} y el XGBoost {pct(r10['Modelo alternativo (XGBoost)'])}. Ningún modelo supera a la regla: por eso las reglas deciden y el modelo solo desempata. "
                    f"Prueba con {META['particion']['n_eval']} cuentas ({META['particion']['bajas_eval']} se fueron).", unsafe_allow_html=True)


# =====================================================================
# 3 · SEÑALES TEMPRANAS
# =====================================================================
elif pagina.startswith("3"):
    E.idea("Cuatro señales observables <b>antes del día 30 o 60</b> van con más bajas. Son <b>asociaciones</b>: no prueban que actuar sobre ellas reduzca la baja. "
           "Que el mismo problema se repita, que un ticket se escale o el sentimiento automático <b>no</b> sirven como señal.")
    prom = F.y_baja_31_90.mean() if len(F) else None
    a, b = st.columns(2)
    with a:
        E.encabezado("Uso del primer mes", "hip", "Quien usa la plataforma menos de la mitad de los días se va más.")
        tr = pd.cut(F.F04_uso_rel, [-0.01, 0.4999, 0.8999, 0.9999, 1], labels=["< 50% de los días", "50–90%", "90–99%", "Todos los días"])
        mostrar(barras_tasa([(str(c), M.tasa(F[tr == c], "y_baja_31_90"), PAL["morado"] if i == 0 else PAL["medio"]) for i, c in enumerate(tr.cat.categories)], prom))
        E.nota(f"% que se va en días 31–90 · base {len(F)} activas al día 30 · uso = días con actividad / días del primer mes.")
    with b:
        E.encabezado("Caída de uso al día 60", "hip", "La señal más fuerte, pero con pocas cuentas.")
        orden = ["Estable o al alza", "Caída <50%", "Caída ≥50%", "Sin base (mes 0 sin actividad)"]
        mostrar(barras_tasa([(o.replace(" (mes 0 sin actividad)", "<br>(sin actividad el 1er mes)"), M.tasa(F60[F60.velocidad == o], "y_baja_61_120"),
                              PAL["morado"] if i >= 2 else PAL["medio"]) for i, o in enumerate(orden)], F60.y_baja_61_120.mean() if len(F60) else None))
        E.nota(f"% que se va en días 61–120 · base {len(F60)} activas al día 60 (altas hasta 17-jun).")
    E.encabezado("Soporte y pagos: con la señal vs sin la señal", "hip", "La respuesta humana lenta y el pago atrasado sí separan; repetición y escalamiento no.")
    G = F[F.tickets > 0]
    filas = [("Respuesta humana lenta", G, "F22_lenta"), ("Mismo problema 2+ veces", G, "F11_recurrencia"), ("Ticket escalado", G, "F21_escalamiento"),
             ("Pago atrasado el primer mes", F, "F13_mora")]
    fig = go.Figure()
    for v, nombre, color, sym in [(1, "Con la señal", PAL["morado"], "diamond"), (0, "Sin la señal", PAL["gris"], "circle")]:
        xs, ys, e1, e2, cd = [], [], [], [], []
        for et, base, col in filas:
            r = M.tasa(base[base[col] == v], "y_baja_31_90")
            if r: xs.append(et); ys.append(r["t"]); e1.append(r["hi"] - r["t"]); e2.append(r["t"] - r["lo"]); cd.append([r["k"], r["n"]])
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=nombre, marker=dict(size=15, color=color, symbol=sym),
                                 error_y=dict(type="data", symmetric=False, array=e1, arrayminus=e2, color=color), customdata=cd,
                                 hovertemplate="%{x} · " + nombre + ": %{y:.1%} (%{customdata[0]}/%{customdata[1]})<extra></extra>"))
    fig.update_layout(height=340, scattermode="group"); fig.update_yaxes(tickformat=".0%", title="% de baja")
    mostrar(fig)
    E.nota(f"Base: {len(G)} cuentas con tickets (las tres primeras) y {len(F)} activas (pago). Lenta = la primera respuesta de una persona tardó más de "
           f"{PAR['umbral_respuesta_lenta_min']:.0f} min (el 25% más lento, medido con tickets anteriores al 1-jun).")


# =====================================================================
# 4 · QUÉ HACER CON CADA PERFIL
# =====================================================================
elif pagina.startswith("4"):
    E.idea("Agrupamos las cuentas por cómo se comportan en su primer mes. Solo <b>«Sin activación»</b> se va claramente más; "
           "el perfil sirve para saber <b>qué conversación tener</b>. Las acciones son candidatas: proponemos un piloto para medir si funcionan.")
    ACC = {"Sin activación": ("Sesión de acompañamiento (1 h)", "Casi no usan la plataforma ni envían mensajes."),
           "Fricción de soporte": ("Soporte revisa y cierra sus tickets si la respuesta fue lenta", "Muchos tickets y problemas repetidos."),
           "Autónomas con pre-actividad": ("Sin acción; revisar uso en el día 60", "Ya usaban LeadSales antes de pagar; pocas reuniones."),
           "Activas acompañadas": ("Sin acción; revisar uso en el día 60", "Buen uso y más reuniones de acompañamiento.")}
    cols = st.columns(4)
    for c, (perfil, (accion, rasgo)) in zip(cols, ACC.items()):
        r = M.tasa(F[F.perfil == perfil], "y_baja_31_90")
        with c.container(border=True):
            st.markdown(f"**{perfil}**")
            st.metric("Se van en días 31–90", pct(r["t"]) if r else "no evaluable")
            st.caption(f"{r['k']} de {r['n']} cuentas" if r else "menos de 20 cuentas")
            st.caption(rasgo)
            st.markdown(f"<span style='color:{PAL['morado']}'>→ {accion}</span>", unsafe_allow_html=True)
    st.markdown(f"{E.chip('est')} <span class='nota'>Perfiles hechos con K-Means (k = 4) sobre el comportamiento de los días 0–30; el desenlace no se usó para agrupar. "
                f"Promedio del filtro: {pct(F.y_baja_31_90.mean() if len(F) else None)}.</span>", unsafe_allow_html=True)
    st.divider()
    izq, der = st.columns([3, 2])
    with izq:
        E.encabezado("A cada señal, una acción (Decision Engine DE-v1.1)", "esc", "La acción más barata que atiende cada fricción; el incentivo queda en pausa.")
        sem30 = max(F.semana_dia30.nunique(), 1)
        sem60 = max((pd.to_datetime(F60.fecha_inicio) + pd.Timedelta(days=60)).dt.to_period("W").nunique(), 1)
        r5_ids = set(F.account_id[F.PE01_baja_activ == 1])
        g06 = F60.velocidad.isin(["Caída ≥50%", "Sin base (mes 0 sin actividad)"]) & ~F60.account_id.isin(r5_ids)
        def fila(rg, base, col, ycol, semanas, etiqueta=None):
            r = M.tasa(base[base[col] == 1], ycol); n = int((base[col] == 1).sum())
            a = M.ALERTAS[rg]
            return {"Si la cuenta…": etiqueta or a[0], "Acción": f"{a[1]}: {a[2]}", "Quién": a[3], "Por semana": round(n / semanas, 2),
                    "Se fueron (riesgo del grupo)": f"{pct(r['t'])} ({r['k']}/{r['n']})" if r else f"no evaluable (n={n})"}
        G = F[F.tickets > 0]
        R = [fila("R-05", F, "R-05", "y_baja_31_90", sem30, "1 · Usó menos de la mitad de los días del 1.er mes"),
             fila("R-06", F60.assign(g=g06.astype(int)), "g", "y_baja_61_120", sem60, "2 · Su uso cayó a la mitad al 2.º mes (sin la señal 1)"),
             fila("R-02", G, "R-02", "y_baja_31_90", sem30, "3 · Soporte tardó más de 10 min"),
             fila("R-03", F, "R-03", "y_baja_31_90", sem30, "4 · Se atrasó en el pago"),
             fila("R-01", F, "R-01", "y_baja_31_90", sem30, "Además · Pidió cancelar"),
             fila("R-04", F, "R-04", "y_baja_31_90", sem30, "Pago sin recuperar en 7 días")]
        st.dataframe(pd.DataFrame(R), hide_index=True, width="stretch", column_config={"Si la cuenta…": st.column_config.TextColumn(width="large")})
        E.nota(f"Por semana = promedio de las semanas del filtro ({sem30} al día 30). Una cuenta puede tener varias señales. «Se fueron» mide la exposición del grupo, no la eficacia "
               "de la acción. Guardas: máximo un contacto KAM al mes; sin descuentos automáticos; el sentimiento automático no decide.")
    with der:
        E.encabezado("¿Cabe en la capacidad del equipo?", "esc", "Las alertas para el KAM caben con holgura.")
        cap = st.select_slider("Capacidad KAM supuesta (cuentas/semana)", [20, 30, 40], value=30)
        semk = F.groupby("semana_dia30").agg(kam=("alerta_kam", lambda s: int((s != "").sum()))).reset_index()
        fig = go.Figure(go.Bar(x=semk.semana_dia30, y=semk.kam, marker_color=PAL["morado"], hovertemplate="Semana del %{x|%d %b}: %{y} cuentas para el KAM<extra></extra>"))
        fig.add_hline(y=cap, line_dash="dash", line_color=PAL["ambar"], annotation_text=f"capacidad {cap}/sem", annotation_position="top left")
        fig.update_layout(height=280); fig.update_yaxes(range=[0, max(45, cap + 5)], title="cuentas por semana")
        mostrar(fig)
        E.nota(f"Mediana {semk.kam.median():.0f} y máximo {semk.kam.max()} cuentas por semana con alerta KAM (pidió cancelar, pago sin recuperar o uso bajo).")
        pil = M.piloto(F, F60)
        with st.container(border=True):
            st.markdown(f"**Siguiente paso: piloto de la sesión de acompañamiento** {E.chip('esc')}", unsafe_allow_html=True)
            if pil:
                st.markdown(f"Cuentas con uso bajo (día 30) o caída (día 60): mitad con sesión y mitad sin, **al azar**. Su baja de referencia es "
                            f"**{pct(pil['tasa'])}** ({pil['bajas']} de {pil['elegibles']}). Para detectar 15 puntos con 80% de potencia se necesitan "
                            f"**{pil['n_grupo']} cuentas por grupo**: con ~{pil['por_semana']:.1f} elegibles por semana, unas **{pil['semanas']:.0f} semanas**. Hoy no hay eficacia medida.")
            else:
                st.markdown("Con este filtro no hay suficientes cuentas elegibles para dimensionar el piloto.")


# =====================================================================
# 5 · MOTIVOS DE BAJA
# =====================================================================
elif pagina.startswith("5"):
    E.idea("Qué dicen los clientes que se van en sus primeros 90 días al cancelar. Es lo que <b>declaran</b> en el formulario, no necesariamente la causa; "
           "sirve para preparar la conversación, no para decidir a quién llamar.")
    m = B["motivos"][B["motivos"].calidad == "valid"].merge(A[["account_id", "fecha_inicio"]], on="account_id")
    m["dias"] = (m.fecha.dt.normalize() - m.fecha_inicio).dt.days
    m = m[m.dias.between(0, 90)]
    if len(m) < M.N_MIN:
        st.warning(f"Solo hay {len(m)} formularios de baja con estos filtros: no es suficiente para comparar motivos.")
        st.stop()
    m["tramo"] = pd.cut(m.dias, [-1, 30, 60, 90], labels=["días 0–30", "días 31–60", "días 61–90"])
    top = m.motivo_etiqueta.value_counts().head(6)
    a, b = st.columns([3, 2])
    with a:
        E.encabezado("Motivos más frecuentes", "obs", "«Otro motivo» es el más común: el formulario no está captando bien la causa.")
        fig = go.Figure(go.Bar(y=top.index[::-1], x=top.values[::-1] / len(m), orientation="h",
                               marker_color=[PAL["morado"] if i == len(top) - 1 else PAL["medio"] for i in range(len(top))],
                               text=[f"{v / len(m):.0%} ({v})" for v in top.values[::-1]], textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:.1%}<extra></extra>"))
        fig.update_layout(height=360); fig.update_xaxes(tickformat=".0%", title="% de los formularios", range=[0, top.max() / len(m) * 1.3])
        mostrar(fig); E.nota(f"Base: {len(m)} formularios válidos de cuentas que se fueron en ≤90 días. Sin comentarios escritos por clientes.")
    with b:
        E.encabezado("¿Cambia el motivo según el momento?", "obs", "Problemas técnicos pesan más en el 2.º mes; el precio, en el 3.º.")
        cruce = pd.crosstab(m.motivo_etiqueta, m.tramo, normalize="columns").reindex(top.index)
        fig = go.Figure(go.Heatmap(z=cruce.values, x=list(cruce.columns), y=[t[:34] + ("…" if len(t) > 34 else "") for t in cruce.index],
                                   colorscale=[[0, "#EEF0FF"], [1, PAL["morado"]]], text=[[f"{v:.0%}" for v in f_] for f_ in cruce.values], texttemplate="%{text}",
                                   hovertemplate="%{y} · %{x}: %{z:.0%}<extra></extra>", showscale=False))
        fig.update_layout(height=360); fig.update_yaxes(autorange="reversed")
        mostrar(fig); E.nota("% de los formularios de cada tramo.")


# =====================================================================
# 6 · REVISAR MIS CUENTAS (archivo subido por LeadSales)
# =====================================================================
elif pagina.startswith("6"):
    E.idea("Sube tus cuentas que cumplieron 30 días y el tablero arma la lista de la semana con el <b>mismo modelo ya entrenado</b> (no se vuelve a entrenar). "
           "Descarga la plantilla, llénala con una fila por cuenta y súbela.")
    plantilla = M.RAIZ / "data" / "plantilla" / "plantilla_cuentas_dia30.csv"
    c1, c2 = st.columns([1, 3])
    c1.download_button("⬇ Descargar plantilla (CSV)", plantilla.read_bytes(), "plantilla_cuentas_dia30.csv", "text/csv", type="primary")
    c2.caption("La plantilla trae 3 filas de ejemplo (EJEMPLO-…). Bórralas o déjalas para probar.")
    with st.expander("¿Cómo debe ir el archivo? (formato y columnas)", expanded=False):
        st.markdown("- **CSV** separado por comas, UTF-8, con la fila de encabezados tal cual.\n"
                    "- Una fila por cuenta. Fechas `AAAA-MM-DD`, decimales con punto.\n"
                    "- Columnas `si/no`: también se aceptan `1/0`, `sí`, `true/false`.\n"
                    "- Todos los conteos son de los **primeros 30 días** desde `fecha_inicio`. No pongas información posterior.")
        st.dataframe(pd.DataFrame([(c, "Sí" if ob else "No", t, d) for c, ob, t, d in M.COLUMNAS], columns=["Columna", "Obligatoria", "Tipo", "Qué poner"]),
                     hide_index=True, width="stretch")
        st.caption("Detalle de dónde sale cada columna en los sistemas de LeadSales: data/plantilla/LEEME.md")
    archivo = st.file_uploader("Sube tu archivo (CSV)", type=["csv"])
    if archivo is None:
        st.info("Esperando archivo. Puedes probar con la plantilla tal como se descarga.")
        st.stop()
    try:
        crudo = pd.read_csv(archivo, dtype=str, encoding="utf-8-sig")
    except Exception:
        st.error("No se pudo leer el archivo. Guárdalo como CSV UTF-8 separado por comas.")
        st.stop()
    limpio, errores, avisos = M.validar(crudo)
    if errores:
        st.error(f"El archivo tiene {len(errores)} problema(s). Corrígelos y vuelve a subirlo; no se calculó nada.")
        st.dataframe(pd.DataFrame(errores, columns=["Fila (como en Excel)", "Columna", "Problema"]).head(200), hide_index=True, width="stretch")
        st.stop()
    for a_ in avisos:
        st.warning(a_)
    N = M.calificar(limpio, MOD, PAR)
    st.success(f"✓ {len(N)} cuentas leídas y calificadas con el modelo entrenado el {META['fecha_entrenamiento']}.")
    K = st.slider("¿Cuántas cuentas puede revisar el KAM? (K)", 5, 40, 10, step=5)
    cola = M.lista_semana(N, K)
    m = st.columns(4)
    m[0].metric("Cuentas en el archivo", len(N))
    m[1].metric("Con alerta para el KAM", int((N.alerta_kam != "").sum()))
    m[2].metric("Con aviso a soporte o cobranza", int((N.avisar_tambien != "").sum()))
    m[3].metric("Horas KAM de la lista", f"{sum(M.ALERTAS[r][4] for r in cola.alerta_kam):.1f} h")
    E.encabezado("Lista priorizada de tus cuentas", "est", "Mismo orden que la pantalla 2: alerta más urgente → más señales → puntaje × MRR.")
    vista = pd.DataFrame({"#": range(1, len(cola) + 1), "Cuenta": cola.account_id.values,
                          "Factor principal (por qué está en la lista)": cola.alerta_kam.map(lambda r: M.ALERTAS[r][0]).values,
                          "Acción": cola.alerta_kam.map(lambda r: f"{M.ALERTAS[r][1]}: {M.ALERTAS[r][2]}").values,
                          "Avisar también a": cola.avisar_tambien.values, "Decisión": cola.decision.values,
                          "Riesgo en el archivo": cola.riesgo.values, "Perfil": cola.perfil.values, "Uso del primer mes": cola.F04_uso_rel.values})
    st.dataframe(vista, hide_index=True, width="stretch", column_config={
        "Factor principal (por qué está en la lista)": st.column_config.TextColumn(width="large"),
        "Uso del primer mes": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
    if cola.empty:
        st.info("Ninguna cuenta del archivo tiene una alerta para el KAM.")
    todas = N[["account_id", "perfil", "puntaje", "avisar_tambien", "decision"]].assign(
        riesgo=M.nivel_riesgo(N.puntaje), factor_principal=N.alerta_kam.map(lambda r: M.ALERTAS[r][0] if r else "Sin señal: revisar en el día 60"),
        accion=N.alerta_kam.map(lambda r: f"{M.ALERTAS[r][1]}: {M.ALERTAS[r][2]}" if r else "No intervenir"))
    c1, c2 = st.columns(2)
    c1.download_button("⬇ Descargar la lista (CSV)", vista.to_csv(index=False).encode("utf-8"), "lista_mis_cuentas.csv", "text/csv")
    c2.download_button("⬇ Descargar todas las cuentas calificadas (CSV)", todas.to_csv(index=False).encode("utf-8"), "cuentas_calificadas.csv", "text/csv")
    E.encabezado("Perfiles de tus cuentas", "est")
    pc = N.perfil.value_counts()
    fig = go.Figure(go.Bar(x=pc.index, y=pc.values, marker_color=PAL["medio"], text=pc.values, textposition="outside", hovertemplate="%{x}: %{y} cuentas<extra></extra>"))
    fig.update_layout(height=260); fig.update_yaxes(title="cuentas")
    mostrar(fig)


# =====================================================================
# 7 · CÓMO FUNCIONA EL MODELO (transparencia)
# =====================================================================
else:
    P_ = META["particion"]
    c = st.columns(3)
    c[0].metric("Unidad de análisis", "Cuenta"); c[0].caption("una fila por cuenta, sin repetir meses")
    c[1].metric("Momento de la decisión", "Día 30"); c[1].caption("desde el primer pago (T0 + 30)")
    c[2].metric("Horizonte de predicción", "Días 31–90"); c[2].caption("¿se da de baja en el segundo o tercer mes?")
    E.idea(f"<b>Por qué esta configuración:</b> LeadSales necesita decidir cada semana a quién revisar con 30–40 cuentas de capacidad. "
           f"Por eso usamos una <b>regresión logística regularizada (L2) para ordenar la lista (Top-K)</b>, no para dar una probabilidad: se explica variable por variable, "
           f"aguanta pocos datos ({P_['bajas_entrenamiento']} bajas para aprender) y se definió antes de ver resultados. El XGBoost capta combinaciones de señales, "
           "pero se limitó a 10 árboles para no memorizar ruido. Los perfiles (K-Means) dicen qué conversación tener.")
    a, b = st.columns([3, 2])
    with a:
        E.encabezado("¿Se puede predecir? Ningún modelo predice con confianza", "est", "Ordenan casi igual que una regla simple: las reglas deciden y el modelo solo desempata.")
        k10 = []
        for n_ in ["Regla simple (uso bajo)", "Nuestro modelo (logística)", "Modelo alternativo (XGBoost)"]:
            c10 = next(c for c in META["curvas_k"][n_] if c["K"] == 10); mt = next(m for m in META["metricas_eval"] if m["modelo"] == n_)
            k10.append({"Revisando 10 cuentas por semana (70 en total)": n_, f"Bajas encontradas de {P_['bajas_eval']}": f"{c10['capturadas']} ({c10['recall']:.0%})",
                        "Acierto": f"{c10['precision']:.0%}", "PR-AUC (IC95)": f"{mt['pr_auc']:.3f} ({mt['ic95'][0]:.3f}–{mt['ic95'][1]:.3f})",
                        "Calibración (pendiente)": "—" if mt["pendiente_calibracion"] is None else f"{mt['pendiente_calibracion']:.2f}"})
        st.dataframe(pd.DataFrame(k10), hide_index=True, width="stretch")
        mt = pd.DataFrame(META["metricas_eval"])
        fig = go.Figure(go.Scatter(x=mt.pr_auc, y=mt.modelo, mode="markers+text", text=[f"{v:.3f}" for v in mt.pr_auc], textposition="top center",
                                   marker=dict(size=14, color=[PAL["gris"], PAL["claro"], PAL["morado"], PAL["medio"]], symbol=["circle", "square", "diamond", "triangle-up"]),
                                   error_x=dict(type="data", symmetric=False, array=mt.ic95.str[1] - mt.pr_auc, arrayminus=mt.pr_auc - mt.ic95.str[0], color=PAL["gris"]),
                                   customdata=np.c_[mt.ic95.str[0], mt.ic95.str[1], mt.roc_auc],
                                   hovertemplate="%{y}<br>PR-AUC %{x:.3f} (IC95 %{customdata[0]:.3f}–%{customdata[1]:.3f})<br>ROC-AUC %{customdata[2]:.3f}<extra></extra>"))
        fig.update_layout(height=280); fig.update_yaxes(autorange="reversed"); fig.update_xaxes(range=[0.1, 0.6], title="PR-AUC (más alto = ordena mejor)")
        mostrar(fig)
        E.nota(f"Aprende con {P_['entrenamiento']} ({P_['n_entrenamiento']} cuentas, {P_['bajas_entrenamiento']} bajas) y se evalúa con {P_['evaluacion']} "
               f"({P_['n_eval']} cuentas, {P_['bajas_eval']} bajas). C de la logística elegido con validación cruzada 5 × 10 (C = {META['riesgo']['C']:.3g}). "
               "Pendiente de calibración > 1 = puntajes comprimidos: no se muestran como probabilidad. IC95 por bootstrap.")
    with b:
        E.encabezado("¿Qué señales pesan en el puntaje?", "est", "Coeficientes estandarizados de la logística.")
        co = pd.Series(META["riesgo"]["coeficientes_estandarizados"]).rename(M.ETIQUETA_VAR).sort_values()
        fig = go.Figure(go.Bar(x=co.values, y=co.index, orientation="h", marker_color=[PAL["morado"] if v > 0 else PAL["lila"] for v in co.values],
                               hovertemplate="%{y}: %{x:+.3f}<extra></extra>"))
        fig.update_layout(height=320); fig.update_xaxes(title="← baja el riesgo · sube el riesgo →", zeroline=True, zerolinecolor=PAL["gris"])
        mostrar(fig)
        E.nota(f"Asociación, no causa. Regularización fuerte (C = {META['riesgo']['C']:.3g}): los efectos son pequeños a propósito.")
    E.encabezado("Supuestos y limitaciones", "esc")
    st.markdown(f"""
- **Datos:** CSV v3 al {CORTE}; el texto de soporte y reuniones solo llega al 16-ago-2026, por eso el modelo usa altas del 1-mar al 17-jul ({PAR['n_dia30']} cuentas activas en el día 30, {PAR['bajas_31_90']} bajas).
- **Sin fuga:** solo información de los días 0–30. El MRR es el del primer mes, porque el del perfil vale 0 tras la baja. No se usan motivos de cancelación ni el corpus de conversaciones (es una muestra).
- **Cohorte chica:** 62 bajas en la evaluación; los intervalos son anchos.
- **El puntaje no es una probabilidad** (no está calibrado). Solo ordena.
- **Las acciones son candidatas:** no hay grupo de comparación en el registro de intervenciones, así que su efecto no está medido. Proponemos un piloto aleatorizado.
- **Sentimiento automático** de los tickets: etiqueta no validada; se usa con peso mínimo en el modelo y nunca como alerta.
- **Modelos serializados:** `models/*.joblib`, entrenados el {META['fecha_entrenamiento']} con scikit-learn {META['versiones']['scikit-learn']}; el tablero no los reentrena.
""")
