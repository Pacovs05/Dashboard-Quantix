"""
Convierte los datos crudos de LeadSales (data/raw/) en las tablas limpias que consume el tablero (data/processed/).

Reglas que se respetan (mismas de las Evidencias 3, 4 y 5):
- Unidad: una fila por cuenta. Corte de decisión t = T0 + 30 días (T0 = primer día como cliente pagador).
- Sin fuga: toda variable usa solo información de los días 0–30; el MRR es el del mes 0 (el del perfil vale 0 tras la baja).
- Privacidad: no se guarda texto de tickets, reuniones ni comentarios de cancelación; solo conteos y categorías.

La tabla `dia30.csv` tiene EXACTAMENTE las columnas de la plantilla (data/plantilla/plantilla_cuentas_dia30.csv)
más el desenlace histórico. Así, el modelo y el tablero tratan igual los datos históricos y los que suba LeadSales.

Uso:  python data/preparar_datos.py
"""
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from descargar_datos import ruta, faltantes, descargar   # noqa: E402

SALIDA = AQUI / "processed"
CORTE_DATOS, CORTE_TEXTO = pd.Timestamp("2026-10-31"), pd.Timestamp("2026-08-16")   # CSV v3 / JSON v2
INVALIDAS = ["WS-00112", "WS-03115", "WS-03234"]          # baja anterior al alta
NEG = ["frustrated", "urgent", "angry"]                    # etiquetas de sentimiento negativo (no validadas)
SEG = {1: "WhatsApp API", 0: "Básico/Leads"}
SI_NO = {1: "si", 0: "no"}

# Columnas de la plantilla, en orden (la misma lista se documenta en data/plantilla/LEEME.md)
PLANTILLA = ["account_id", "fecha_inicio", "segmento", "plan", "mrr_mes0_usd", "dias_activos_mes0", "mensajes_mes0",
             "uso_antes_de_pagar", "reuniones_acompanamiento", "tickets", "pct_tickets_negativos",
             "minutos_primera_respuesta_humana", "tema_repetido", "ticket_escalado", "pidio_cancelar",
             "pago_atrasado", "pago_sin_recuperar_7d", "toques_kam", "dias_hasta_conectar_whatsapp"]


def leer_crudos():
    if faltantes():
        print("Faltan datos crudos; se descargan de Drive…")
        if descargar():
            raise SystemExit("No se completaron los datos crudos.")
    perfil = pd.read_csv(ruta("perfil_cuentas.csv"), parse_dates=["fecha_inicio", "fecha_baja"])
    panel = pd.read_csv(ruta("panel_mensual.csv"))
    fact = pd.read_csv(ruta("facturacion_eventos.csv"), parse_dates=["fecha"])
    tt = pd.read_csv(ruta("tickets_tiempos.csv"))
    for c in ["abierto_utc", "primera_respuesta_persona_utc"]:
        tt[c] = pd.to_datetime(tt[c], utc=True).dt.tz_localize(None)
    kam = pd.read_csv(ruta("intervenciones_kam.csv"))
    kam["fecha"] = pd.to_datetime(kam["fecha_utc"], utc=True).dt.tz_localize(None).dt.normalize()
    can = pd.read_csv(ruta("cancelaciones.csv"), parse_dates=["fecha"])
    canales = pd.read_csv(ruta("historial_canales_eventos.csv"))
    canales["fecha"] = pd.to_datetime(canales["fecha_hora"], format="ISO8601", utc=True).dt.tz_localize(None)
    with open(ruta("soporte_intercom.json"), encoding="utf-8") as f:     # se descarta el texto de los mensajes
        sop = pd.DataFrame([{k: v for k, v in x.items() if k != "mensajes"} for x in json.load(f)["tickets"]])
    sop["fecha"] = pd.to_datetime(sop["fecha"])
    with open(ruta("reuniones_samu.json"), encoding="utf-8") as f:       # se descartan turnos y objeciones
        reu = pd.DataFrame([{k: v for k, v in x.items() if k not in ("turnos", "objeciones")} for x in json.load(f)["reuniones"]])
    reu["fecha"] = pd.to_datetime(reu["fecha"], utc=True).dt.tz_localize(None).dt.normalize()
    return perfil, panel, fact, tt, kam, can, sop, reu, canales


def rel(df, col, ids, t0):
    """Filtra a las cuentas `ids` y agrega d = días desde su T0."""
    d = df[df.account_id.isin(ids)].copy()
    d["d"] = (d[col].dt.normalize() - d.account_id.map(t0)).dt.days
    return d


def variables_dia30(base, panel, fact, tt, kam, sop, reu, canales):
    """Columnas de la plantilla para cada cuenta de `base` (índice account_id, columna fecha_inicio), con datos ≤ T0+30."""
    ids, t0 = set(base.index), base.fecha_inicio
    V = pd.DataFrame(index=base.index)
    V["fecha_inicio"] = t0.dt.strftime("%Y-%m-%d")
    p0 = (panel[(panel.meses_desde_inicio == 0) & (panel.estado_en_mes != "previo_al_alta")]
          .drop_duplicates("account_id").set_index("account_id").reindex(V.index))
    V["segmento"] = p0.segmento.eq("WAPI").astype(int).map(SEG)
    V["plan"] = p0.plan
    V["mrr_mes0_usd"] = p0.mrr_usd.round(2)
    dias_obs = ((t0 + pd.offsets.MonthEnd(0)) - t0).dt.days + 1
    V["dias_activos_mes0"] = p0.dias_activos
    V["mensajes_mes0"] = p0.n_mensajes

    tk = rel(sop[~sop.es_ruido.fillna(False)], "fecha", ids, t0)
    rr = rel(reu, "fecha", ids, t0)
    fe = rel(fact, "fecha", ids, t0)
    # Uso antes de pagar: actividad, ticket, reunión o prueba antes de T0, o más días activos que días pagados
    pre = panel[panel.account_id.isin(ids) & ((panel.meses_desde_inicio < 0) | (panel.estado_en_mes == "previo_al_alta"))
                & (panel.dias_activos > 0)].account_id
    senal = (set(tk[tk.d < 0].account_id) | set(rr[rr.d < 0].account_id) | set(pre)
             | set(V.index[p0.dias_activos > dias_obs]) | set(fe[(fe.tipo_evento == "convierte_de_prueba") & (fe.d <= 0)].account_id))
    V["uso_antes_de_pagar"] = V.index.isin(senal).astype(int)

    acomp = rr[rr.d.between(0, 30) & rr.tipo.fillna("").str.lower().str.contains("setup|config|capacit|onboard")]
    V["reuniones_acompanamiento"] = acomp.groupby("account_id").size().reindex(V.index).fillna(0).astype(int)

    w = tk[tk.d.between(0, 30)].copy()
    V["tickets"] = w.groupby("account_id").size().reindex(V.index).fillna(0).astype(int)
    con_et = w[w.sentiment.notna() & (w.sentiment != "unknown")]
    V["pct_tickets_negativos"] = (con_et.sentiment.isin(NEG).groupby(con_et.account_id).mean() * 100).round(1).reindex(V.index)
    t2 = tt[tt.account_id.isin(ids)].copy()
    t2["d"] = (t2.abierto_utc.dt.normalize() - t2.account_id.map(t0)).dt.days
    t2 = t2[t2.d.between(0, 30)]
    t2["min"] = (t2.primera_respuesta_persona_utc - t2.abierto_utc).dt.total_seconds() / 60
    V["minutos_primera_respuesta_humana"] = t2.groupby("account_id")["min"].median().round(1).reindex(V.index)
    w["intents"] = w.intent.apply(lambda l: [i for i in (l or []) if i != "other"])
    ex = w[["account_id", "ticket_id", "intents"]].explode("intents").dropna()
    rep = ex.groupby(["account_id", "intents"]).ticket_id.nunique().ge(2).groupby("account_id").any()
    V["tema_repetido"] = rep.reindex(V.index).fillna(False).astype(int)
    V["ticket_escalado"] = V.index.isin(w[(w.d <= 23) & w.resolution_signal.isin(["escalated", "unresolved", "abandoned"])].account_id).astype(int)
    V["pidio_cancelar"] = V.index.isin(w[w.intent.apply(lambda l: "cancellation_intent" in (l or []))].account_id).astype(int)

    V["pago_atrasado"] = V.index.isin(fe[(fe.tipo_evento == "entra_a_morosidad") & fe.d.between(0, 30)].account_id).astype(int)
    m23 = fe[(fe.tipo_evento == "entra_a_morosidad") & fe.d.between(0, 23)][["account_id", "fecha"]]
    mm = m23.merge(fe[fe.tipo_evento == "recupera_el_pago"][["account_id", "fecha"]], on="account_id", how="left", suffixes=("", "_rec"))
    mm["rec7"] = (mm.fecha_rec >= mm.fecha) & (mm.fecha_rec <= mm.fecha + pd.Timedelta(days=7))
    sin_rec = mm.groupby(["account_id", "fecha"]).rec7.any().reset_index().query("~rec7").account_id
    V["pago_sin_recuperar_7d"] = V.index.isin(sin_rec).astype(int)
    V["toques_kam"] = rel(kam, "fecha", ids, t0).query("0 <= d <= 30").groupby("account_id").size().reindex(V.index).fillna(0).astype(int)
    # Días desde T0 hasta la primera conexión del canal WhatsApp API (ventana −30 a 30); vacío si no conectó en la ventana
    h = rel(canales, "fecha", ids, t0)
    V["dias_hasta_conectar_whatsapp"] = h[(h.canal == "whatsapp_api") & (h.evento == "conecta") & h.d.between(-30, 30)].groupby("account_id").d.min().reindex(V.index)

    for c in ["uso_antes_de_pagar", "tema_repetido", "ticket_escalado", "pidio_cancelar", "pago_atrasado", "pago_sin_recuperar_7d"]:
        V[c] = V[c].map(SI_NO)
    return V.reset_index()[PLANTILLA]


def main():
    perfil, panel, fact, tt, kam, can, sop, reu, canales = leer_crudos()
    SALIDA.mkdir(exist_ok=True)

    # --- poblaciones (mismo puente que E3/E4/E5)
    p = perfil[~perfil.account_id.isin(INVALIDAS)].copy()
    p["dur"] = (p.fecha_baja - p.fecha_inicio).dt.days                # días hasta la baja (NaN si sigue activa)
    alt = p[p.fecha_inicio >= "2026-03-01"]                            # altas con 90 días de seguimiento completo
    assert (alt.fecha_inicio.max() + pd.Timedelta(days=90)) <= CORTE_DATOS, "hay altas sin 90 días de seguimiento"
    coh = alt[alt.fecha_inicio <= CORTE_TEXTO - pd.Timedelta(days=30)]   # su día 30 cae antes del corte del texto
    ml = coh[~(coh.dur <= 30)].set_index("account_id")                   # activas en el día 30

    # 1) altas.csv: todas las altas desde el 1-mar (curva de permanencia, tramos y cohortes)
    A = alt.set_index("account_id")[["fecha_inicio", "dur"]]
    p0 = panel[(panel.meses_desde_inicio == 0) & (panel.estado_en_mes != "previo_al_alta")].drop_duplicates("account_id").set_index("account_id")
    A["segmento"] = p0.segmento.reindex(A.index).eq("WAPI").astype(int).map(SEG)
    A["plan"] = p0.plan.reindex(A.index)
    A["cohorte"] = A.fecha_inicio.dt.strftime("%Y-%m")
    A.reset_index().to_csv(SALIDA / "altas.csv", index=False)

    # 2) dia30.csv: formato de la plantilla + desenlace histórico (y) + partición temporal usada en E4
    D = variables_dia30(ml, panel, fact, tt, kam, sop, reu, canales)
    D["y_baja_31_90"] = D.account_id.map(((ml.dur > 30) & (ml.dur <= 90)).astype(int))
    D["particion"] = np.where(pd.to_datetime(D.fecha_inicio) < "2026-06-01", "entrenamiento", "evaluacion")
    D.to_csv(SALIDA / "dia30.csv", index=False)

    # 3) dia60.csv: activas al día 60 (altas ≤ 17-jun), cambio de uso del mes 0 al mes 1 y baja en días 61–120
    l60 = alt[alt.fecha_inicio <= CORTE_TEXTO - pd.Timedelta(days=60)].set_index("account_id")
    a60 = l60[~(l60.dur <= 60)].copy()
    a60["y_baja_61_120"] = ((a60.dur > 60) & (a60.dur <= 120)).astype(int)
    dias_obs = ((a60.fecha_inicio + pd.offsets.MonthEnd(0)) - a60.fecha_inicio).dt.days + 1
    uso0 = (p0.dias_activos.reindex(a60.index) / dias_obs).clip(upper=1)
    p1 = panel[(panel.meses_desde_inicio == 1) & panel.account_id.isin(a60.index)].drop_duplicates("account_id").set_index("account_id")
    uso1 = (p1.dias_activos / pd.to_datetime(p1.mes + "-01").dt.days_in_month).clip(upper=1).reindex(a60.index)
    cambio = (uso1 - uso0) / uso0.where(uso0 > 0)
    a60["uso_mes0"], a60["uso_mes1"] = uso0.round(3), uso1.round(3)
    a60["velocidad"] = np.select([uso1.isna(), uso0.eq(0), cambio <= -0.5, cambio < 0],
                                 ["Sin dato mes 1", "Sin base (mes 0 sin actividad)", "Caída ≥50%", "Caída <50%"], "Estable o al alza")
    a60.reset_index()[["account_id", "uso_mes0", "uso_mes1", "velocidad", "y_baja_61_120"]].to_csv(SALIDA / "dia60.csv", index=False)

    # 4) motivos_baja.csv: solo la categoría del motivo (sin comentarios escritos por clientes)
    can[["account_id", "fecha", "motivo_etiqueta", "calidad"]].to_csv(SALIDA / "motivos_baja.csv", index=False)

    # 5) parametros.json: valores fijados con datos de entrenamiento (sin ver el periodo de evaluación)
    frt_h = (tt.primera_respuesta_persona_utc - tt.abierto_utc).dt.total_seconds() / 3600
    entr = D[D.particion == "entrenamiento"]
    par = {"corte_datos": str(CORTE_DATOS.date()), "corte_texto": str(CORTE_TEXTO.date()),
           "umbral_respuesta_lenta_min": round(float(frt_h[tt.abierto_utc < "2026-06-01"].quantile(0.75) * 60), 2),
           "tope_tickets_p99": float(entr.tickets.quantile(0.99)),
           "n_altas": int(len(A)), "n_dia30": int(len(D)), "bajas_31_90": int(D.y_baja_31_90.sum()),
           "n_dia60": int(len(a60)), "bajas_61_120": int(a60.y_baja_61_120.sum())}
    (SALIDA / "parametros.json").write_text(json.dumps(par, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"✓ altas.csv: {len(A)} altas | dia30.csv: {len(D)} cuentas activas al día 30 ({par['bajas_31_90']} bajas en días 31–90)")
    print(f"✓ dia60.csv: {len(a60)} activas al día 60 | motivos_baja.csv: {len(can)} formularios | parametros.json")
    print(f"  Umbral de respuesta humana lenta: {par['umbral_respuesta_lenta_min']} min (P75 de tickets antes del 1-jun)")


if __name__ == "__main__":
    main()
