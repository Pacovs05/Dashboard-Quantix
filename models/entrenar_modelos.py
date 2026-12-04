"""
Entrena UNA vez los modelos y los guarda serializados para que el tablero solo los cargue.
(Atiende el comentario del Prof. Francisco: "Serialicen los modelos para evitar tener que entrenarlos en cada ejecución".)

Modelos (los mismos de la presentación final, lámina 8):
- riesgo_logistica.joblib · Pipeline(StandardScaler → LogisticRegressionCV L2), 10 variables (contrato del Churn Engine, HO5).
                            C elegido con validación cruzada estratificada repetida (5 × 10) en el entrenamiento, métrica PR-AUC.
                            Es "nuestro modelo": ordena la lista semanal, solo desempata.
- alternativo_xgb.joblib  · XGBoost de 14 variables (Evidencia 4) con early stopping temporal. Referencia; mala calibración.
- perfiles_kmeans.joblib  · StandardScaler + K-Means k = 4 sobre el comportamiento de los días 0–30, más el nombre de cada perfil.
- metadata.json           · variables, hiperparámetros, versiones, métricas con IC95, calibración y curvas por capacidad K.

Validación temporal: entrenamiento = altas mar–may-2026; evaluación = altas jun–jul-2026 (fuera de muestra).

Uso:  python models/entrenar_modelos.py
"""
from pathlib import Path
import json
import sys
import warnings
from datetime import date

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost as xgb
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression, LogisticRegressionCV
from sklearn.metrics import average_precision_score, roc_auc_score, brier_score_loss
from sklearn.model_selection import RepeatedStratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore", category=FutureWarning)
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))
from variables import VARS_RIESGO, VARS_EXPLORATORIO, VARS_PERFIL, derivar   # noqa: E402

SEED = 42
REJILLA_C = np.logspace(-3, 2, 12)
PARAMS_XGB = dict(objective="binary:logistic", eval_metric="aucpr", tree_method="hist", random_state=SEED, n_jobs=1, subsample=0.9,
                  scale_pos_weight=2.85, reg_lambda=1, reg_alpha=0, min_child_weight=5, max_depth=3, learning_rate=0.1, colsample_bytree=0.8)
NOMBRES = {"prev": "Prevalencia (sin modelo)", "regla": "Regla simple (uso bajo)", "lr": "Nuestro modelo (logística)", "xgb": "Modelo alternativo (XGBoost)"}


# ---------------------------------------------------------------- pasos (el notebook 02 los llama uno por uno)
def cargar_datos():
    par = json.loads((RAIZ / "data/processed/parametros.json").read_text(encoding="utf-8"))
    D = derivar(pd.read_csv(RAIZ / "data/processed/dia30.csv"), par["umbral_respuesta_lenta_min"], par["tope_tickets_p99"])
    D["y"] = D.y_baja_31_90
    tr, te = D[D.particion == "entrenamiento"].copy(), D[D.particion == "evaluacion"].copy()
    assert pd.to_datetime(tr.fecha_inicio).max() < pd.to_datetime(te.fecha_inicio).min(), "la partición debe ser temporal"
    assert D[VARS_EXPLORATORIO + VARS_PERFIL].isna().sum().sum() == 0, "hay faltantes en las variables del modelo"
    return par, D, tr, te


def entrenar_logistica(tr):
    """Logística L2; C se elige con validación cruzada estratificada repetida (5 × 10) maximizando PR-AUC, solo en entrenamiento."""
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=SEED)
    sel = LogisticRegressionCV(Cs=REJILLA_C, cv=cv, scoring="average_precision", penalty="l2", max_iter=5000)
    modelo = Pipeline([("escala", StandardScaler()), ("logistica", sel)]).fit(tr[VARS_RIESGO], tr.y)
    C = float(modelo.named_steps["logistica"].C_[0])
    cv_ap = cross_val_score(Pipeline([("escala", StandardScaler()), ("logistica", LogisticRegression(C=C, max_iter=5000))]),
                            tr[VARS_RIESGO], tr.y, cv=cv, scoring="average_precision")
    return modelo, C, cv_ap


def entrenar_xgb(tr):
    """XGBoost: número de árboles con early stopping en el último 20% (temporal) del entrenamiento; después se reentrena completo."""
    orden = pd.to_datetime(tr.fecha_inicio).argsort(kind="mergesort").values
    c = int(0.8 * len(orden))
    es = xgb.XGBClassifier(**PARAMS_XGB, n_estimators=500, early_stopping_rounds=30)
    es.fit(tr[VARS_EXPLORATORIO].iloc[orden[:c]], tr.y.values[orden[:c]],
           eval_set=[(tr[VARS_EXPLORATORIO].iloc[orden[c:]], tr.y.values[orden[c:]])], verbose=False)
    n_arboles = max(int(es.best_iteration) + 1, 10)
    return xgb.XGBClassifier(**PARAMS_XGB, n_estimators=n_arboles).fit(tr[VARS_EXPLORATORIO], tr.y), n_arboles


def entrenar_perfiles(D):
    """K-Means k = 4 sobre todas las cuentas (no usa el desenlace). El nombre se asigna por el perfil de cada grupo."""
    esc = StandardScaler().fit(D[VARS_PERFIL])
    km = KMeans(n_clusters=4, n_init=20, random_state=SEED).fit(esc.transform(D[VARS_PERFIL]))
    cl = pd.Series(km.labels_, index=D.index)
    perf = D.assign(cl=cl).groupby("cl")[["F04_uso_rel", "F07_c", "K12", "F02_arranque_pre"]].mean()
    nombres = {int(perf.F04_uso_rel.idxmin()): "Sin activación", int(perf.K12.idxmax()): "Fricción de soporte"}
    resto = [k for k in perf.index if k not in nombres]
    nombres[int(perf.loc[resto, "F07_c"].idxmax())] = "Activas acompañadas"
    nombres[int([k for k in resto if k not in nombres][0])] = "Autónomas con pre-actividad"
    return {"escalador": esc, "kmeans": km, "nombres": nombres, "variables": VARS_PERFIL}, cl.map(nombres)


def bootstrap(y, s, fn, B=2000):
    r = np.random.default_rng(SEED); v = []
    for _ in range(B):
        i = r.integers(0, len(y), len(y))
        if 0 < y[i].sum() < len(i):
            v.append(fn(y[i], s[i]))
    return [round(float(x), 4) for x in np.percentile(v, [2.5, 97.5])]


def pendiente_calibracion(y, p):
    """Pendiente de la recta logit(p) → y. 1 = calibrado; > 1 = puntajes comprimidos."""
    lp = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    if np.std(lp) < 1e-9:
        return None
    return round(float(LogisticRegression(C=1e6, max_iter=5000).fit(lp.reshape(-1, 1), y).coef_[0][0]), 2)


def curva_k(te, score, Ks=range(1, 41)):
    """Bajas capturadas, % de las bajas (recall) y acierto (precisión) si el KAM revisa las K cuentas de mayor puntaje por semana."""
    d = te.assign(s=score, semana=(pd.to_datetime(te.fecha_inicio) + pd.Timedelta(days=30)).dt.to_period("W"))
    filas = []
    for K in Ks:
        sel = d.sort_values("s", ascending=False, kind="mergesort").groupby("semana").head(K)
        filas.append({"K": K, "revisadas": int(len(sel)), "capturadas": int(sel.y.sum()),
                      "recall": round(float(sel.y.sum() / d.y.sum()), 4), "precision": round(float(sel.y.mean()), 4)})
    return filas


def evaluar(tr, te, lr, xg):
    y = te.y.values
    puntajes = {NOMBRES["prev"]: np.full(len(te), tr.y.mean()), NOMBRES["regla"]: te.PE01_baja_activ.values.astype(float),
                NOMBRES["lr"]: lr.predict_proba(te[VARS_RIESGO])[:, 1], NOMBRES["xgb"]: xg.predict_proba(te[VARS_EXPLORATORIO])[:, 1]}
    metricas = []
    for nombre, s in puntajes.items():
        metricas.append({"modelo": nombre, "pr_auc": round(float(average_precision_score(y, s)), 4), "ic95": bootstrap(y, s, average_precision_score),
                         "roc_auc": round(float(roc_auc_score(y, s)), 4), "brier": round(float(brier_score_loss(y, s)), 4),
                         "pendiente_calibracion": None if "Regla" in nombre or "Prevalencia" in nombre else pendiente_calibracion(y, s)})
    curvas = {n: curva_k(te, puntajes[n]) for n in (NOMBRES["regla"], NOMBRES["lr"], NOMBRES["xgb"])}
    return metricas, curvas, puntajes


def exportar(lr, C, cv_ap, xg, n_arboles, perfiles, D, tr, te, metricas, curvas, par):
    joblib.dump(lr, AQUI / "riesgo_logistica.joblib")
    joblib.dump(xg, AQUI / "alternativo_xgb.joblib")
    joblib.dump(perfiles, AQUI / "perfiles_kmeans.joblib")
    coef = lr.named_steps["logistica"].coef_[0]
    meta = {
        "fecha_entrenamiento": str(date.today()), "semilla": SEED,
        "versiones": {"python": sys.version.split()[0], "scikit-learn": sklearn.__version__, "xgboost": xgb.__version__, "pandas": pd.__version__},
        "unidad": "cuenta", "corte": "día 30 desde el alta (T0 + 30)", "horizonte": "baja en los 60 días siguientes (días 31–90)",
        "particion": {"entrenamiento": "altas 1-mar a 31-may-2026", "evaluacion": "altas 1-jun a 17-jul-2026",
                      "n_entrenamiento": int(len(tr)), "bajas_entrenamiento": int(tr.y.sum()), "n_eval": int(len(te)), "bajas_eval": int(te.y.sum())},
        "riesgo": {"archivo": "riesgo_logistica.joblib", "tipo": "Regresión logística L2 (HO5, contrato del Churn Engine)", "variables": VARS_RIESGO,
                   "C": C, "rejilla_C": [float(c) for c in REJILLA_C], "validacion_cruzada": "estratificada repetida 5 × 10, PR-AUC",
                   "pr_auc_cv": [round(float(cv_ap.mean()), 4), round(float(cv_ap.std()), 4)],
                   "coeficientes_estandarizados": dict(zip(VARS_RIESGO, np.round(coef, 4).tolist()))},
        "alternativo": {"archivo": "alternativo_xgb.joblib", "tipo": "XGBoost (E4)", "variables": VARS_EXPLORATORIO, "n_arboles": n_arboles},
        "perfiles": {"archivo": "perfiles_kmeans.joblib", "variables": VARS_PERFIL, "k": 4,
                     "tasa_baja": D.groupby("perfil").y.agg(cuentas="size", bajas="sum").reset_index().to_dict("records")},
        "metricas_eval": metricas, "curvas_k": curvas,
        "umbral_respuesta_lenta_min": par["umbral_respuesta_lenta_min"], "tope_tickets_p99": par["tope_tickets_p99"],
    }
    (AQUI / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def main():
    par, D, tr, te = cargar_datos()
    lr, C, cv_ap = entrenar_logistica(tr)
    xg, n_arboles = entrenar_xgb(tr)
    perfiles, D["perfil"] = entrenar_perfiles(D)
    metricas, curvas, _ = evaluar(tr, te, lr, xg)
    exportar(lr, C, cv_ap, xg, n_arboles, perfiles, D, tr, te, metricas, curvas, par)
    print(f"✓ Modelos guardados en models/ · logística C = {C:.3g} (PR-AUC CV {cv_ap.mean():.3f} ± {cv_ap.std():.3f}) · XGBoost {n_arboles} árboles")
    for m in metricas:
        k10 = next((c for c in curvas.get(m["modelo"], []) if c["K"] == 10), None)
        print(f"  {m['modelo']:<32} PR-AUC {m['pr_auc']:.3f} (IC95 {m['ic95'][0]:.3f}–{m['ic95'][1]:.3f})"
              + (f" · K=10: {k10['capturadas']} de {te.y.sum()} bajas ({k10['recall']:.0%}), acierto {k10['precision']:.0%}" if k10 else ""))


if __name__ == "__main__":
    main()
