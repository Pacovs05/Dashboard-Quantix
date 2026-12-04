# data/ · Datos del tablero

| Carpeta / archivo | Qué es | ¿Se sube a GitHub? |
|---|---|---|
| `descargar_datos.py` | Baja los 11 archivos crudos de Drive **por ID** y verifica su tamaño. Si ya están completos, no los vuelve a bajar. | Sí |
| `preparar_datos.py` | Convierte los crudos en tablas limpias, sin fuga y sin texto de clientes. | Sí |
| `raw/v3/`, `raw/v2/` | Datos crudos de LeadSales (CSV v3 al 31-oct-2026 y JSON v2 al 16-ago-2026). | **No** (pesan ~150 MB y son del socio) |
| `processed/altas.csv` | 986 altas desde el 1-mar-2026: fecha de alta, días hasta la baja, segmento, plan y cohorte. | Sí |
| `processed/dia30.csv` | 843 cuentas activas en su día 30, con las columnas de la plantilla, más la baja en días 31–90 y la partición temporal. | Sí |
| `processed/dia60.csv` | 590 cuentas activas en su día 60: uso del mes 0 y del mes 1, cambio de uso y baja en días 61–120. | Sí |
| `processed/motivos_baja.csv` | Categoría del motivo de cancelación (sin comentarios escritos). | Sí |
| `processed/parametros.json` | Cortes de datos, umbral de respuesta lenta (P75 de tickets antes del 1-jun) y conteos. | Sí |
| `plantilla/` | Plantilla CSV para que LeadSales suba cuentas nuevas y su explicación (`LEEME.md`). | Sí |

## Cómo regenerar
```bash
python data/descargar_datos.py      # baja lo que falte (requiere internet)
python data/preparar_datos.py       # escribe data/processed/
```

## Decisiones de limpieza
- Se excluyen 3 cuentas con la baja registrada antes del alta.
- Población de modelación: altas del 1-mar al 17-jul-2026, activas en el día 30. El texto de soporte y reuniones llega solo al 16-ago.
- Variables medidas en los días 0–30. El MRR es el del mes 0, porque el del perfil vale 0 tras la baja.
- Los faltantes de `pct_tickets_negativos` y `minutos_primera_respuesta_humana` son **estructurales**: la cuenta no abrió tickets o no recibió respuesta humana. No significan riesgo cero.
- No se guarda texto de tickets, reuniones ni formularios de cancelación.
