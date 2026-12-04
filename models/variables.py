"""
Convierte las columnas de la plantilla (data/processed/dia30.csv o el archivo que sube LeadSales) en las variables
que usan los modelos. La usan tanto el entrenamiento (models/entrenar_modelos.py) como el tablero (app/), así que
los datos históricos y los nuevos se transforman exactamente igual.
"""
import numpy as np
import pandas as pd

SI_NO = {"si": 1, "sí": 1, "1": 1, "true": 1, "yes": 1, "no": 0, "0": 0, "false": 0}

# Variables del modelo de riesgo (logística L2 de 10 variables; contrato del Churn Engine, HO5)
VARS_RIESGO = ["F01_wapi", "F02_arranque_pre", "F03_dias_obs", "F04_uso_rel", "F06_log_msj_dia",
               "F07_1", "F07_2mas", "log_tk", "F10_f", "sin_tickets"]
# Variables del XGBoost alternativo (14 variables; Evidencia 4)
VARS_EXPLORATORIO = VARS_RIESGO + ["F13_mora", "F22_lenta", "F23_sin_conex14", "log_mrr"]
# Variables de los perfiles (K-Means k = 4; Evidencia 4)
VARS_PERFIL = ["F04_uso_rel", "F06_log_msj_dia", "F02_arranque_pre", "F07_c", "log_tk", "K12", "F13_mora"]


def a_binaria(s):
    """'si'/'no' (y variantes) → 1/0. Lo que no se reconoce queda como NaN para que la validación lo detecte."""
    return s.astype(str).str.strip().str.lower().map(SI_NO)


def derivar(df, umbral_lenta_min, tope_tickets):
    """Agrega al DataFrame (formato plantilla) las variables de los modelos y de las alertas. No modifica el original."""
    D = df.copy()
    t0 = pd.to_datetime(D.fecha_inicio)
    D["F01_wapi"] = D.segmento.eq("WhatsApp API").astype(int)
    D["F03_dias_obs"] = ((t0 + pd.offsets.MonthEnd(0)) - t0).dt.days + 1          # días pagados en el mes del alta
    D["F04_uso_rel"] = (D.dias_activos_mes0 / D.F03_dias_obs).clip(upper=1)
    D["F05_m0_sin_act"] = D.dias_activos_mes0.eq(0).astype(int)
    D["F06_log_msj_dia"] = np.log1p(D.mensajes_mes0 / D.F03_dias_obs)
    for col, nueva in [("uso_antes_de_pagar", "F02_arranque_pre"), ("tema_repetido", "F11_recurrencia"),
                       ("ticket_escalado", "F21_escalamiento"), ("pidio_cancelar", "F12_intencion_cancelar"),
                       ("pago_atrasado", "F13_mora"), ("pago_sin_recuperar_7d", "PE04_mora_sin_rec")]:
        D[nueva] = a_binaria(D[col])
    D["F07_1"] = D.reuniones_acompanamiento.eq(1).astype(int)
    D["F07_2mas"] = D.reuniones_acompanamiento.ge(2).astype(int)
    D["F07_c"] = D.reuniones_acompanamiento.clip(upper=3)
    D["sin_tickets"] = D.tickets.eq(0).astype(int)
    D["log_tk"] = np.log1p(D.tickets.clip(upper=tope_tickets))
    D["F10_f"] = (D.pct_tickets_negativos / 100).fillna(0)
    D["F22_lenta"] = (D.minutos_primera_respuesta_humana > umbral_lenta_min).astype(int)   # faltante = sin dato, no lenta
    D["K12"] = D[["F11_recurrencia", "F21_escalamiento", "F22_lenta"]].sum(axis=1)
    D["log_mrr"] = np.log1p(D.mrr_mes0_usd)
    dc = pd.to_numeric(D.get("dias_hasta_conectar_whatsapp"), errors="coerce") if "dias_hasta_conectar_whatsapp" in D else pd.Series(np.nan, index=D.index)
    D["F23_sin_conex14"] = ((D.F01_wapi == 1) & (dc.isna() | (dc > 14))).astype(int)   # WhatsApp API sin conectar al día 14
    D["PE01_baja_activ"] = ((D.F04_uso_rel < 0.5) | (D.F05_m0_sin_act == 1)).astype(int)
    return D
