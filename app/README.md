# app/ · Tablero en Streamlit

```bash
streamlit run app/app.py
```

| Archivo | Qué hace |
|---|---|
| `app.py` | Interfaz: menú, filtros y las 7 pantallas. |
| `motor.py` | Lógica sin interfaz: carga datos limpios y modelos `.joblib` (con caché), califica cuentas, arma alertas y lista priorizada, explica el puntaje por cuenta y valida el archivo subido. |
| `estilos.py` | Sistema visual: paleta, CSS, rótulos de evidencia y plantilla de Plotly (ver `docs/diseno/sistema_visual.md`). |

## Pantallas y decisión que apoyan

| Pantalla | Pregunta | Controles |
|---|---|---|
| 1 · Resumen | ¿Cuántas cuentas nuevas perdemos y cuándo? | Horizonte 30/60/90 días + filtros globales |
| 2 · Cuentas de esta semana | ¿A quién revisar esta semana y con qué acción? | Semana, capacidad K, clic en fila → ficha con explicación, descarga CSV |
| 3 · Señales tempranas | ¿Qué señales antes del día 30/60 van con más bajas? | Filtros globales |
| 4 · Qué hacer con cada perfil | ¿Qué conversación tener y cabe en la capacidad? | Capacidad supuesta 20/30/40 |
| 5 · Motivos de baja | ¿Qué declaran al cancelar? | Filtros globales |
| 6 · Revisar mis cuentas | Lista priorizada de cuentas nuevas subidas por LeadSales | Plantilla, carga de CSV, validación, K, descargas |
| 7 · Cómo funciona el modelo | Horizonte, unidad, justificación, métricas, señales y limitaciones | — |

Filtros globales (pantallas 1–5): segmento, plan y mes de alta. Los grupos con menos de 20 cuentas se muestran como "no evaluable".

**La pantalla 2 simula sobre cuentas que el modelo no vio** (altas de jun–jul-2026), para no presentar resultados de entrenamiento como si fueran desempeño real.
