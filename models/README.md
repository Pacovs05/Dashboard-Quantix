# models/ · Modelos serializados

El tablero **no entrena modelos**: carga estos archivos con `joblib` y solo calcula predicciones.
Se generan una vez con `python models/entrenar_modelos.py` (unos 10 s) o paso a paso en `notebooks/02_entrenamiento_y_validacion.ipynb`.

| Archivo | Qué es | Uso en el tablero |
|---|---|---|
| `variables.py` | Convierte las columnas de la plantilla en las variables de los modelos. | Misma transformación para datos históricos y archivos subidos |
| `entrenar_modelos.py` | Entrenamiento, validación y exportación de los artefactos. | — |
| `riesgo_logistica.joblib` | **Nuestro modelo:** `Pipeline(StandardScaler → LogisticRegressionCV)` L2 con 10 variables (contrato del Churn Engine, HO5). | Ordena la lista semanal (solo desempata) y da el nivel de riesgo por tercio |
| `alternativo_xgb.joblib` | XGBoost de 14 variables (Evidencia 4), 10 árboles. | Comparación en la pantalla 7 |
| `perfiles_kmeans.joblib` | `StandardScaler` + K-Means k = 4 y el nombre de cada perfil. | Perfil de cada cuenta (qué conversación tener) |
| `metadata.json` | Variables, hiperparámetros, versiones, partición, métricas con IC95, calibración y curvas por capacidad K. | Pantallas 2 y 7 |

## Configuración y validación
- **Unidad:** cuenta. **Corte:** día 30 desde el alta. **Horizonte:** baja en los 60 días siguientes (días 31–90).
- **Validación temporal:** entrenamiento con altas mar–may-2026 (577 cuentas, 150 bajas) y evaluación fuera de muestra con altas jun–jul-2026 (266 cuentas, 62 bajas).
- **Validación cruzada:** el C de la logística se elige con validación cruzada estratificada repetida (5 × 10) **solo en entrenamiento**, maximizando PR-AUC. Resultado: C = 0.001 (regularización fuerte); PR-AUC en CV 0.368 ± 0.064.
- **XGBoost:** el número de árboles se elige con early stopping en el último 20% (temporal) del entrenamiento. Se quedó en 10 árboles para no memorizar ruido.

## Resultados (evaluación fuera de muestra, altas jun–jul; = lámina 8 de la presentación)

| Revisando 10 cuentas por semana (70 en total) | Bajas encontradas de 62 | Acierto | PR-AUC (IC95) | Pendiente de calibración |
|---|---|---|---|---|
| Regla simple (uso bajo) | 25 (40%) | 36% | 0.278 (0.214–0.354) | — |
| **Nuestro modelo (logística)** | **22 (35%)** | **31%** | **0.274 (0.207–0.381)** | 2.48 |
| Modelo alternativo (XGBoost) | 24 (39%) | 34% | 0.365 (0.273–0.494) | 1.61 |
| Prevalencia (sin modelo) | — | 23% | 0.233 | — |

**Decisión:** ningún modelo predice con confianza; ordenan casi igual que la regla simple. Por eso **las reglas deciden y el
modelo solo desempata** dentro de la lista semanal. El puntaje no es una probabilidad: la pendiente de calibración de 2.48
indica que los puntajes están comprimidos. Por eso el tablero muestra el riesgo como "tercio alto, medio o bajo de su semana".

**Por qué la logística es "nuestro modelo" aunque el XGBoost tenga más PR-AUC:**
- Se explica variable por variable.
- Aguanta pocos datos (150 bajas para aprender).
- Se definió antes de ver los resultados; la familia XGBoost se eligió viendo jun–jul, lo que sesga su resultado a favor.

## Perfiles (K-Means k = 4; el desenlace no se usa para agrupar)
| Perfil | Cuentas | Se van en días 31–90 |
|---|---|---|
| Sin activación | 138 | 35.5% |
| Autónomas con pre-actividad | 282 | 24.5% |
| Fricción de soporte | 184 | 23.9% |
| Activas acompañadas | 239 | 20.9% |

## Compatibilidad
Los `.joblib` dependen de las versiones de scikit-learn y xgboost con que se entrenaron (ver `metadata.json`).
`requirements.txt` fija esas versiones. Si cambias de versión, vuelve a correr `entrenar_modelos.py`.
