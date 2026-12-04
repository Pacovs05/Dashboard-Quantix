# Dashboard Quantix · Churn en onboarding para LeadSales

**Del churn observado a la retención priorizada:** un tablero en Streamlit que ayuda a Customer Success / Health Maintenance de
LeadSales a decidir **a quién revisar cada semana, en qué momento y con qué acción**, dentro de la capacidad del equipo KAM.

**Reto:** Engine de Inteligencia Conversacional e Índice de Fricción (CFI) para la Prevención de Churn en LeadSales ·
TI3008C.601 · Tecnológico de Monterrey, Campus Querétaro · Diciembre 2026

**Equipo Quantix**

| Integrante | Matrícula | Aporte principal en este repositorio |
|---|---|---|
| María José Socci Daniells | A01276650 | `data/`: descarga de Drive, limpieza, variables sin fuga y plantilla de carga |
| Arlete Jovanna Bech Rusiles | A01068241 | Sistema visual: `docs/diseno/`, `app/estilos.py`, tema de Streamlit |
| Diego Karim Valenzuela Irigoyen | A01711543 | `models/`: entrenamiento, validación y modelos serializados |
| Arath Alberto Gonzalez Sacanelles | A01706761 | `notebooks/`, `README.md`, `requirements.txt` |
| Francisco Vázquez Segoviano | A01711916 | `app/`: pantallas, motor de reglas y carga de archivos |

---

## 1. Problema de negocio y alcance

- **Pregunta directiva:** ¿cómo anticipar y reducir el churn durante los primeros 90 días de onboarding?
- **Tamaño del problema** (datos v3 al 31-oct-2026):
  - 3 de cada 10 cuentas nuevas se dan de baja antes del día 90 (298 de 986).
  - El riesgo se concentra en el segundo mes: en los días 31–60 se va el 14.6% de las que seguían activas.
  - Las bajas de los días 31–90 tenían 33,816 USD/mes de MRR.
- **Baja** (definición de LeadSales): el cliente deja de pagar todo. Cancelar un workspace mientras paga otros, o dejar de usar la plataforma, no cuenta.
- **Alcance delimitado:**
  - Cuentas nuevas, revisadas en su **día 30** (y de nuevo en el día 60).
  - **Unidad de análisis:** cuenta.
  - **Horizonte:** baja en los 60 días siguientes (días 31–90).
  - **Capacidad del equipo KAM:** 30–40 cuentas por semana (dato de LeadSales).
- **Propuesta:** una lista semanal armada con cuatro señales simples, una acción distinta para cada señal (Decision Engine DE-v1.1) y un **piloto controlado** para medir si la sesión de acompañamiento reduce la baja.

## 2. Qué hace el tablero

| Pantalla | Para qué |
|---|---|
| 1 · Resumen | KPIs (baja a 30/60/90 días, MRR en riesgo, llegadas por semana), curva de permanencia y cohortes |
| 2 · Cuentas de esta semana | Lista priorizada con **factor principal en palabras**, acción, responsable, riesgo (tercio de la semana) y ficha con explicación por cuenta. Slider de capacidad K y descarga CSV |
| 3 · Señales tempranas | Las cuatro señales con IC95 (asociaciones, no causas) |
| 4 · Qué hacer con cada perfil | Perfiles K-Means, tabla señal → acción → quién → por semana, capacidad y tamaño del piloto |
| 5 · Motivos de baja | Lo que declaran las cuentas al cancelar (sin texto de clientes) |
| 6 · Revisar mis cuentas | **LeadSales sube su archivo** (plantilla en `data/plantilla/`), el tablero lo valida y lo califica con los modelos ya entrenados |
| 7 · Cómo funciona el modelo | Unidad, horizonte, justificación, métricas con IC95, señales que pesan y limitaciones |

Filtros globales: segmento, plan y mes de alta. Los grupos con menos de 20 cuentas se muestran como "no evaluable".

## 3. Enfoque de modelado

| Componente | Técnica | Por qué |
|---|---|---|
| Riesgo (Churn Engine) | **Regresión logística L2**, 10 variables, C elegido con validación cruzada estratificada repetida 5 × 10 | Se explica variable por variable, aguanta pocos datos (150 bajas para aprender) y se definió antes de ver resultados |
| Comparación | XGBoost (10 árboles, early stopping temporal) y una regla simple (uso bajo) | Comprobar si un modelo más flexible o una regla ordenan mejor |
| Perfiles | K-Means k = 4 sobre el comportamiento de los días 0–30 | Decir qué conversación tener; el desenlace no se usa para agrupar |
| Decisión | Reglas DE-v1.1: Escalar, Resolver, Retener, Personalizar, Incentivar (en pausa), No intervenir | Acciones auditables; el puntaje **solo desempata** |

**Validación temporal:** aprende con las altas de mar–may-2026 (577 cuentas, 150 bajas) y se evalúa con las de jun–jul-2026 (266 cuentas, 62 bajas).
Revisando 10 cuentas por semana, la regla encuentra 25 de 62 bajas, nuestro modelo 22 y el XGBoost 24. Ningún modelo predice
con confianza, así que **las reglas deciden y el modelo solo desempata**. El puntaje no es una probabilidad (pendiente de calibración 2.48),
por eso se muestra como tercio alto, medio o bajo dentro de la semana.

## 4. Justificación de tecnologías

| Tecnología | Para qué | Por qué esta y no otra |
|---|---|---|
| **Streamlit** | Interfaz web | El equipo y LeadSales necesitan iterar rápido sobre pantallas de análisis. Streamlit da filtros, tablas seleccionables, ventanas emergentes, carga de archivos y caché (`st.cache_resource`) con poco código y sin callbacks. Dash da más control del layout, pero sus callbacks duplicaban la lógica (lo probamos en los labs) |
| **Plotly** | Gráficas | Interactivas (tooltips con denominador, zoom), con una plantilla propia con la paleta de LeadSales. Fueron las gráficas mejor evaluadas en la Evidencia 5 |
| **pandas / numpy** | Datos | Uniones por cuenta y agregaciones por ventana de días |
| **scikit-learn** | Logística, validación cruzada, K-Means, escalado | Estándar, con `Pipeline` para que el escalado viaje con el modelo |
| **xgboost** | Modelo alternativo | Capta interacciones no lineales; se usa solo como comparación |
| **joblib** | Serialización | Guarda los pipelines entrenados; el tablero los carga sin reentrenar |
| **gdown** | Descarga de datos crudos | Baja los archivos de la carpeta compartida de Drive por ID |
| **pyarrow** | Motor de pandas / Streamlit | Tablas rápidas en la interfaz |
| **Jupyter** | Notebooks del proceso analítico | Documentan y reproducen el flujo completo |

## 5. Estructura del repositorio

```
Dashboard-Quantix/
├── README.md
├── requirements.txt
├── .gitignore
├── .streamlit/config.toml           tema de Streamlit (paleta de LeadSales)
├── app/
│   ├── app.py                       tablero (7 pantallas)
│   ├── motor.py                     carga de modelos, reglas DE-v1.1, explicación y validación de archivos
│   ├── estilos.py                   sistema visual en código
│   └── README.md
├── data/
│   ├── descargar_datos.py           descarga por ID desde Drive (con verificación de tamaño)
│   ├── preparar_datos.py            limpieza y variables sin fuga
│   ├── processed/                   tablas limpias que consume el tablero
│   ├── plantilla/                   plantilla CSV para LeadSales + LEEME.md
│   └── raw/                         datos crudos (no se suben; se descargan)
├── models/
│   ├── variables.py                 transformación común (histórico y archivos subidos)
│   ├── entrenar_modelos.py          entrenamiento, validación y exportación
│   ├── riesgo_logistica.joblib      nuestro modelo
│   ├── alternativo_xgb.joblib       modelo de comparación
│   ├── perfiles_kmeans.joblib       perfiles
│   └── metadata.json                métricas, versiones y curvas por K
├── notebooks/
│   ├── 01_limpieza_y_variables.ipynb
│   ├── 02_entrenamiento_y_validacion.ipynb
│   └── 03_reglas_capacidad_y_piloto.ipynb
└── docs/diseno/sistema_visual.md    paleta, tipografía y reglas visuales
```

## 6. Instalación y ejecución local

```bash
git clone https://github.com/Pacovs05/Dashboard-Quantix.git
cd Dashboard-Quantix
python -m venv .venv
# Windows: .venv\Scripts\activate    ·    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/app.py
```

El tablero abre en `http://localhost:8501` y funciona **sin descargar nada más**: usa `data/processed/` y `models/*.joblib`.

**Para reproducir todo el proceso analítico desde los datos crudos** (opcional, necesita internet):
```bash
python data/descargar_datos.py        # ~150 MB a data/raw/
python data/preparar_datos.py         # data/processed/
python models/entrenar_modelos.py     # models/*.joblib y metadata.json
```
También se puede correr paso a paso en los notebooks `01` → `02` → `03`, en VS Code, Jupyter o Colab.

**Para revisar cuentas nuevas:** pantalla 6 → descargar la plantilla → llenarla (ver `data/plantilla/LEEME.md`) → subirla.

## 7. Limitaciones y supuestos

- **Datos:** los CSV v3 llegan al 31-oct-2026, pero el texto de soporte y reuniones solo al 16-ago-2026. Por eso la población de modelación son las altas del 1-mar al 17-jul (843 cuentas activas en su día 30, 212 bajas).
- **Sin fuga de información:**
  - Las variables usan solo los días 0–30.
  - El MRR es el del primer mes.
  - Se excluyen la configuración que queda vacía en las bajas, los motivos de cancelación y el corpus de conversaciones, que es una muestra.
- **Cohorte chica:** hay 62 bajas en la evaluación, así que los intervalos son anchos.
- **El puntaje no es una probabilidad** y no dispara acciones.
- **Las acciones son candidatas:** el registro de intervenciones no tiene grupo de comparación y solo el 52.5% de las cuentas WAPI tiene sesión registrada, así que su efecto no está medido. Proponemos un piloto de 142 cuentas por grupo (~29 semanas) para detectar 15 puntos.
- **Sentimiento automático:** es una etiqueta no validada; no activa acciones.
- **CLV y CAC:** no se pueden calcular sin margen ni costo de adquisición.
- **Privacidad:** no se sube ningún dato crudo de LeadSales ni texto escrito por clientes. Las tablas procesadas usan el identificador de cuenta del paquete del reto. No hay credenciales en el repositorio.

## 8. Retroalimentación de la Evidencia 5 atendida

| Comentario | Qué cambió |
|---|---|
| Documentar paleta y tipografía (Prof. Gustavo Romero) | `docs/diseno/sistema_visual.md`, `app/estilos.py` y una página "Sistema visual" en el prototipo de Figma |
| La carga desde Drive no traía todos los archivos (Prof. Francisco) | `data/descargar_datos.py` baja cada archivo por ID y verifica su tamaño |
| Serializar los modelos (Prof. Francisco) | `models/*.joblib`; el tablero y el archivo subido solo usan `joblib.load` |
| La gráfica "¿A quién revisar esta semana y con qué acción?" no se veía bien (Prof. Francisco) | Ahora es una tabla legible con columnas ajustables, filas seleccionables que abren la ficha y descarga CSV |
