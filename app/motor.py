"""
Lógica del tablero sin interfaz: carga de datos limpios y modelos serializados, alertas, perfiles, explicación por cuenta
y validación del archivo que sube LeadSales. Los modelos NO se entrenan aquí: solo se cargan con joblib y se predice.
"""
from pathlib import Path
import json
import sys

import joblib
import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
DATOS, MODELOS = RAIZ / "data" / "processed", RAIZ / "models"
sys.path.insert(0, str(MODELOS))
from variables import VARS_RIESGO, derivar, a_binaria   # noqa: E402

CAPACIDAD = (30, 40)   # cuentas KAM por semana [SOCIO]
N_MIN = 20             # con menos cuentas no se muestra una tasa

# ---------------------------------------------------------------- reglas del Decision Engine DE-v1.1 (lenguaje de LeadSales)
ALERTAS = {  # regla: (si la cuenta…, acción del Decision Engine, qué se hace, quién, horas estimadas)
    "R-01": ("Pidió cancelar en un ticket de soporte", "Escalar", "Llamada del líder KAM el mismo día", "Líder KAM", 1.0),
    "R-02": ("Soporte tardó más de 10 min en responderle", "Resolver", "Soporte revisa y cierra sus tickets", "Soporte", 0.5),
    "R-03": ("Se atrasó en el pago del primer mes", "Retener", "Recordatorio de pago, sin descuento", "Cobranza", 0.25),
    "R-04": ("Pago sin recuperar en 7 días", "Incentivar (en pausa)", "Solo caso por caso, con autorización", "KAM + quien autoriza", 0.5),
    "R-05": ("Usó la plataforma menos de la mitad de los días del primer mes", "Personalizar", "Sesión de acompañamiento (1 h)", "KAM", 1.0),
    "R-06": ("Al día 60 su uso cayó a la mitad o más", "Personalizar", "Plan de adopción", "KAM", 1.0),
    "R-07": ("Ya usaba LeadSales antes de pagar", "Personalizar", "Llamada de bienvenida", "KAM", 1.0),
}
PRIORIDAD_KAM = ["R-01", "R-04", "R-05"]          # lista KAM del día 30 (R-06 entra en el día 60; R-07 al alta)
SENALES = ["R-01", "R-02", "R-03", "R-04", "R-05"]   # para desempatar: más señales primero
ETIQUETA_VAR = {"F01_wapi": "Segmento WhatsApp API", "F02_arranque_pre": "Ya usaba LeadSales antes de pagar",
                "F03_dias_obs": "Días pagados en el mes del alta", "F04_uso_rel": "Uso del primer mes",
                "F06_log_msj_dia": "Mensajes por día", "F07_1": "Tuvo 1 reunión de acompañamiento",
                "F07_2mas": "Tuvo 2+ reuniones de acompañamiento", "log_tk": "Número de tickets",
                "F10_f": "% de tickets negativos (etiqueta automática)", "sin_tickets": "No abrió tickets"}

# ---------------------------------------------------------------- columnas de la plantilla (validación + ayuda en pantalla)
COLUMNAS = [  # nombre, obligatoria, tipo, descripción
    ("account_id", True, "texto", "Identificador único de la cuenta"),
    ("fecha_inicio", True, "fecha", "Primer día como cliente pagador (AAAA-MM-DD)"),
    ("segmento", True, "categoría", "WhatsApp API o Básico/Leads"),
    ("plan", True, "categoría", "Basic, Professional, Advanced o Legacy"),
    ("mrr_mes0_usd", True, "número", "MRR del primer mes en USD"),
    ("dias_activos_mes0", True, "entero", "Días con actividad en el mes calendario del alta"),
    ("mensajes_mes0", True, "entero", "Mensajes enviados y recibidos en ese mes"),
    ("uso_antes_de_pagar", True, "si/no", "¿Usó LeadSales antes de pagar (prueba, tickets, reuniones)?"),
    ("reuniones_acompanamiento", True, "entero", "Reuniones de configuración/capacitación en días 0–30"),
    ("tickets", True, "entero", "Tickets de soporte en días 0–30"),
    ("pct_tickets_negativos", False, "número 0–100", "% de tickets con sentimiento negativo (vacío si no hubo tickets)"),
    ("minutos_primera_respuesta_humana", False, "número", "Mediana de minutos a la primera respuesta de una persona (vacío si no hubo)"),
    ("tema_repetido", True, "si/no", "¿Abrió 2+ tickets por el mismo tema?"),
    ("ticket_escalado", True, "si/no", "¿Algún ticket escalado o sin resolver antes del día 23?"),
    ("pidio_cancelar", True, "si/no", "¿Pidió cancelar en algún ticket?"),
    ("pago_atrasado", True, "si/no", "¿Entró a morosidad en días 0–30?"),
    ("pago_sin_recuperar_7d", True, "si/no", "¿Pago atrasado antes del día 23 sin recuperar en 7 días?"),
    ("toques_kam", True, "entero", "Contactos del equipo KAM en días 0–30"),
    ("dias_hasta_conectar_whatsapp", False, "número", "Días desde el alta hasta conectar WhatsApp API (vacío si no conectó o es Básico/Leads)"),
]
SEGMENTOS, PLANES = {"WhatsApp API", "Básico/Leads"}, {"Basic", "Professional", "Advanced", "Legacy"}


# ---------------------------------------------------------------- carga (una vez; app.py la envuelve en st.cache_resource)
def cargar():
    par = json.loads((DATOS / "parametros.json").read_text(encoding="utf-8"))
    meta = json.loads((MODELOS / "metadata.json").read_text(encoding="utf-8"))
    modelos = {"riesgo": joblib.load(MODELOS / "riesgo_logistica.joblib"), "perfiles": joblib.load(MODELOS / "perfiles_kmeans.joblib")}
    altas = pd.read_csv(DATOS / "altas.csv", parse_dates=["fecha_inicio"])
    d30 = calificar(pd.read_csv(DATOS / "dia30.csv"), modelos, par)
    d30 = d30.merge(altas[["account_id", "cohorte"]], on="account_id", how="left")
    d60 = pd.read_csv(DATOS / "dia60.csv").merge(altas[["account_id", "segmento", "plan", "cohorte", "fecha_inicio"]], on="account_id")
    motivos = pd.read_csv(DATOS / "motivos_baja.csv", parse_dates=["fecha"])
    return {"par": par, "meta": meta, "modelos": modelos, "altas": altas, "d30": d30, "d60": d60, "motivos": motivos}


def calificar(df, modelos, par):
    """Formato plantilla → variables + puntaje + perfil + alertas. Igual para datos históricos y archivos subidos."""
    D = derivar(df, par["umbral_respuesta_lenta_min"], par["tope_tickets_p99"])
    D["fecha_inicio"] = pd.to_datetime(D.fecha_inicio)
    D["puntaje"] = modelos["riesgo"].predict_proba(D[VARS_RIESGO])[:, 1]
    p = modelos["perfiles"]
    D["perfil"] = pd.Series(p["kmeans"].predict(p["escalador"].transform(D[p["variables"]]))).map(p["nombres"]).values
    D["R-01"], D["R-02"], D["R-03"] = D.F12_intencion_cancelar, D.F22_lenta, D.F13_mora
    D["R-04"], D["R-05"], D["R-07"] = D.PE04_mora_sin_rec, D.PE01_baja_activ, D.F02_arranque_pre
    D["n_senales"] = D[SENALES].sum(axis=1)
    D["alerta_kam"] = np.select([D[r] == 1 for r in PRIORIDAD_KAM], PRIORIDAD_KAM, "")
    D["avisar_tambien"] = [" y ".join(n for n, c in [("Soporte", a), ("Cobranza", b)] if c) for a, b in zip(D["R-02"], D["R-03"])]
    D["decision"] = np.select(
        [D.alerta_kam == "R-01", D.alerta_kam == "R-04", (D.alerta_kam == "R-05") & (D.toques_kam > 0), D.alerta_kam == "R-05"],
        ["Revisión humana: líder KAM", "En pausa: solo con autorización", "Revisar: ya tuvo contacto KAM (máx. 1 al mes)",
         "Requiere aprobación (modo piloto)"], "")
    D["prioridad"] = D.alerta_kam.map({r: i for i, r in enumerate(PRIORIDAD_KAM)}).fillna(9)
    D["severidad_usd"] = (D.puntaje * D.mrr_mes0_usd).round(1)
    D["semana_dia30"] = (D.fecha_inicio + pd.Timedelta(days=30)).dt.to_period("W").dt.start_time
    return D


def nivel_riesgo(puntajes):
    """El puntaje no es probabilidad: se muestra como tercio dentro del grupo comparable (la semana o el archivo)."""
    r = puntajes.rank(pct=True)
    return np.select([r > 2 / 3, r > 1 / 3], ["Alto", "Medio"], "Bajo")
    return D


def lista_semana(S, K):
    """Lista priorizada (DE-v1.1): alerta más urgente → más señales → mayor puntaje × MRR. El puntaje solo desempata."""
    S = S.assign(riesgo=nivel_riesgo(S.puntaje))
    return S[S.alerta_kam != ""].sort_values(["prioridad", "n_senales", "severidad_usd"], ascending=[True, False, False], kind="mergesort").head(K)


def piloto(d30, d60, reduccion=0.15):
    """Elegibles únicos del piloto: uso bajo al día 30 (R-05) o caída al día 60 sin R-05 (R-06). Tasa de referencia y tamaño."""
    r5 = d30[d30.PE01_baja_activ == 1]
    r6 = d60[d60.velocidad.isin(["Caída ≥50%", "Sin base (mes 0 sin actividad)"]) & ~d60.account_id.isin(d30.account_id[d30.PE01_baja_activ == 1])]
    n, k = len(r5) + len(r6), int(r5.y_baja_31_90.sum() + r6.y_baja_61_120.sum())
    if n < N_MIN or k / n <= reduccion:
        return None
    sem30 = max(d30.semana_dia30.nunique(), 1)
    sem60 = max((pd.to_datetime(d60.fecha_inicio) + pd.Timedelta(days=60)).dt.to_period("W").nunique(), 1)
    por_sem = len(r5) / sem30 + len(r6) / sem60
    m = n_piloto(k / n, reduccion)
    return {"elegibles": n, "bajas": k, "tasa": k / n, "n_grupo": m, "por_semana": por_sem, "semanas": 2 * m / por_sem}


def explicar(fila, modelo_riesgo, n=3):
    """Explicabilidad básica: aporte de cada variable al puntaje (coeficiente estandarizado × valor estandarizado de la cuenta)."""
    esc, lr = modelo_riesgo.named_steps["escala"], modelo_riesgo.named_steps["logistica"]
    x = fila[VARS_RIESGO].astype(float)
    aporte = pd.Series(lr.coef_[0] * (x.values - esc.mean_) / esc.scale_, index=VARS_RIESGO)
    aporte.index = [describir(v, x[v]) for v in VARS_RIESGO]
    return aporte.sort_values(ascending=False).head(n), aporte.sort_values().head(n)


def describir(var, valor):
    """Texto en palabras del valor de la cuenta en cada variable (para la ficha)."""
    if var == "F04_uso_rel": return f"Uso del primer mes: {valor:.0%} de los días"
    if var == "F06_log_msj_dia": return f"Mensajes por día: {np.expm1(valor):,.0f}"
    if var == "F03_dias_obs": return f"Días pagados en el mes del alta: {valor:.0f}"
    if var == "log_tk": return f"Tickets en días 0–30: {np.expm1(valor):.0f}"
    if var == "F10_f": return f"Tickets negativos (etiqueta automática): {valor:.0%}"
    si = {"F01_wapi": ("Segmento WhatsApp API", "Segmento Básico/Leads"),
          "F02_arranque_pre": ("Ya usaba LeadSales antes de pagar", "No usaba LeadSales antes de pagar"),
          "F07_1": ("Tuvo 1 reunión de acompañamiento", "No tuvo una sola reunión (0 o 2+)"),
          "F07_2mas": ("Tuvo 2+ reuniones de acompañamiento", "Tuvo menos de 2 reuniones de acompañamiento"),
          "sin_tickets": ("No abrió tickets", "Abrió tickets")}[var]
    return si[0] if valor == 1 else si[1]


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n; d = 1 + z**2 / n; c = (p + z**2 / (2 * n)) / d; m = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / d
    return (c - m, c + m)


def tasa(df, col):
    """Tasa con IC95 de Wilson; None si hay menos de N_MIN cuentas."""
    k, n = int(df[col].sum()), len(df)
    if n < N_MIN:
        return None
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "t": k / n, "lo": lo, "hi": hi}


def n_piloto(p0, reduccion=0.15, z_a=1.959964, z_b=0.841621):
    """Cuentas por grupo para detectar `reduccion` puntos con 80% de potencia y α = 0.05 (h de Cohen, aproximación normal)."""
    h = abs(2 * np.arcsin(np.sqrt(p0)) - 2 * np.arcsin(np.sqrt(p0 - reduccion)))
    return int(np.ceil(2 * ((z_a + z_b) / h) ** 2))   # var(2·arcsen√p) = 1/n por grupo → diferencia 2/n (igual que statsmodels)


# ---------------------------------------------------------------- validación del archivo subido
def validar(df):
    """Devuelve (DataFrame limpio o None, lista de errores [fila, columna, problema], lista de avisos)."""
    errores, avisos = [], []
    df = df.copy()
    df.columns = [c.strip() for c in df.columns]
    faltan = [c for c, ob, _, _ in COLUMNAS if ob and c not in df.columns]
    if faltan:
        return None, [("—", c, "Falta la columna (revisa el encabezado de la plantilla)") for c in faltan], avisos
    for c, ob, _, _ in COLUMNAS:
        if c not in df.columns:
            df[c] = np.nan
    df = df[[c for c, *_ in COLUMNAS]]
    if df.empty:
        return None, [("—", "—", "El archivo no tiene filas")], avisos

    def err(mask, col, msg):
        for i in df.index[mask]:
            errores.append((int(i) + 2, col, msg))   # +2: encabezado y numeración desde 1, como en Excel

    df["account_id"] = df.account_id.astype(str).str.strip()
    err(df.account_id.isin(["", "nan"]), "account_id", "Vacío")
    err(df.account_id.duplicated(keep=False) & ~df.account_id.isin(["", "nan"]), "account_id", "Repetido")
    f = pd.to_datetime(df.fecha_inicio, format="%Y-%m-%d", errors="coerce")
    err(f.isna(), "fecha_inicio", "Fecha inválida (usa AAAA-MM-DD)")
    df["fecha_inicio"] = f.dt.strftime("%Y-%m-%d")
    df["segmento"] = df.segmento.astype(str).str.strip()
    err(~df.segmento.isin(SEGMENTOS), "segmento", "Debe ser «WhatsApp API» o «Básico/Leads»")
    df["plan"] = df.plan.astype(str).str.strip()
    err(~df.plan.isin(PLANES), "plan", "Debe ser Basic, Professional, Advanced o Legacy")
    for c, ob, tipo, _ in COLUMNAS:
        if tipo in ("número", "entero", "número 0–100"):
            v = pd.to_numeric(df[c], errors="coerce")
            err(v.isna() & df[c].notna() & (df[c].astype(str).str.strip() != ""), c, "No es un número")
            if ob:
                err(v.isna() & (df[c].isna() | (df[c].astype(str).str.strip() == "")), c, "Vacío (es obligatoria)")
            if c != "dias_hasta_conectar_whatsapp":       # este sí puede ser negativo (conectó antes de pagar)
                err(v < 0, c, "No puede ser negativo")
            if tipo == "número 0–100":
                err(v > 100, c, "Debe estar entre 0 y 100")
            df[c] = v
        elif tipo == "si/no":
            v = a_binaria(df[c])
            err(v.isna(), c, "Usa si o no")
    if errores:
        return None, errores, avisos
    dias_mes = (pd.to_datetime(df.fecha_inicio) + pd.offsets.MonthEnd(0) - pd.to_datetime(df.fecha_inicio)).dt.days + 1
    if (df.dias_activos_mes0 > dias_mes).any():
        avisos.append(f"{int((df.dias_activos_mes0 > dias_mes).sum())} cuentas tienen más días activos que días pagados en su primer mes: "
                      "se toma como 100% de uso (suele indicar uso antes de pagar).")
    recientes = pd.to_datetime(df.fecha_inicio) + pd.Timedelta(days=30) > pd.Timestamp.today().normalize()
    if recientes.any():
        avisos.append(f"{int(recientes.sum())} cuentas todavía no cumplen 30 días: sus datos de los días 0–30 están incompletos y su puntaje puede cambiar.")
    sin_tk = (df.tickets == 0) & (df.minutos_primera_respuesta_humana.notna() | df.pct_tickets_negativos.notna())
    if sin_tk.any():
        avisos.append(f"{int(sin_tk.sum())} cuentas tienen 0 tickets pero traen minutos o % de negativos: se usaron tal cual.")
    return df, errores, avisos
