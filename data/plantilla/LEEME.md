# Plantilla para subir cuentas nuevas al tablero

El tablero puede revisar **cuentas que todavía no están en los datos históricos**. Llena `plantilla_cuentas_dia30.csv`
con **una fila por cuenta que cumplió 30 días como cliente pagador** y súbela en la pantalla **"6 · Revisar mis cuentas"**.
El tablero valida el archivo, calcula el puntaje con el modelo ya entrenado (no lo vuelve a entrenar), asigna el perfil
y propone la alerta y la acción de cada cuenta.

## Reglas generales
- Formato **CSV** separado por comas, codificación **UTF-8**, con la fila de encabezados tal cual.
- Fechas en formato `AAAA-MM-DD`. Decimales con punto (`189.50`).
- Las columnas `si`/`no` aceptan también `1`/`0`, `sí`, `true`/`false`.
- Todos los conteos son de los **primeros 30 días** desde `fecha_inicio` (días 0–30). No uses información posterior:
  el modelo se evaluó así y con datos de después daría resultados engañosos.
- Las filas de ejemplo (`EJEMPLO-…`) se pueden borrar.

## Columnas

| Columna | Obligatoria | Tipo / valores | Qué poner | De dónde sale en LeadSales |
|---|---|---|---|---|
| `account_id` | Sí | texto único | Identificador de la cuenta | CRM |
| `fecha_inicio` | Sí | fecha | Primer día como cliente pagador (T0) | `perfil_cuentas.fecha_inicio` |
| `segmento` | Sí | `WhatsApp API` o `Básico/Leads` | Segmento al contratar | `panel_mensual.segmento` (WAPI = WhatsApp API) |
| `plan` | Sí | `Basic`, `Professional`, `Advanced`, `Legacy` | Plan del primer mes | `panel_mensual.plan` |
| `mrr_mes0_usd` | Sí | número ≥ 0 | MRR del primer mes, en USD | `panel_mensual.mrr_usd` (mes 0) |
| `dias_activos_mes0` | Sí | entero ≥ 0 | Días con actividad en el mes calendario del alta | `panel_mensual.dias_activos` (mes 0) |
| `mensajes_mes0` | Sí | entero ≥ 0 | Mensajes enviados y recibidos en ese mes | `panel_mensual.n_mensajes` (mes 0) |
| `uso_antes_de_pagar` | Sí | si / no | ¿Usó LeadSales (prueba, tickets, reuniones o actividad) antes de T0? | panel, facturación (`convierte_de_prueba`), soporte |
| `reuniones_acompanamiento` | Sí | entero ≥ 0 | Reuniones de configuración, capacitación u onboarding en días 0–30 | Reuniones (Samu) |
| `tickets` | Sí | entero ≥ 0 | Tickets de soporte abiertos en días 0–30 | Intercom |
| `pct_tickets_negativos` | No | 0–100 | % de esos tickets con sentimiento negativo. Vacío si no hubo tickets | Intercom (etiqueta automática; solo como apoyo) |
| `minutos_primera_respuesta_humana` | No | número ≥ 0 | Mediana de minutos hasta la primera respuesta de una persona. Vacío si no hubo tickets | `tickets_tiempos` |
| `tema_repetido` | Sí | si / no | ¿Abrió 2+ tickets por el mismo tema? | Intercom |
| `ticket_escalado` | Sí | si / no | ¿Algún ticket quedó escalado, sin resolver o abandonado antes del día 23? | Intercom |
| `pidio_cancelar` | Sí | si / no | ¿Pidió cancelar en algún ticket? | Intercom |
| `pago_atrasado` | Sí | si / no | ¿Entró a morosidad en días 0–30? | `facturacion_eventos` |
| `pago_sin_recuperar_7d` | Sí | si / no | ¿Entró a morosidad antes del día 23 y no pagó en los 7 días siguientes? | `facturacion_eventos` |
| `toques_kam` | Sí | entero ≥ 0 | Contactos del equipo KAM en días 0–30 | `intervenciones_kam` |
| `dias_hasta_conectar_whatsapp` | No | entero (−30 a 30) | Días desde `fecha_inicio` hasta la primera conexión del canal WhatsApp API. Vacío si no conectó en la ventana o si es Básico/Leads | `historial_canales_eventos` (canal `whatsapp_api`, evento `conecta`) |

## Qué hace el tablero con el archivo
1. Revisa que estén todas las columnas obligatorias, que los tipos sean correctos y que no haya `account_id` repetidos.
   Si algo falla, dice **qué fila y qué columna** corregir y no calcula nada.
2. Avisa si una cuenta todavía no cumple 30 días (sus datos estarían incompletos).
3. Calcula el puntaje con `models/riesgo_logistica.joblib`, el nivel de riesgo (tercio de la lista) y el perfil con `models/perfiles_kmeans.joblib`.
4. Aplica las reglas del Decision Engine (DE-v1.1): Escalar, Resolver, Retener, Personalizar, Incentivar (en pausa) o No intervenir,
   y arma la lista priorizada, que se puede descargar en CSV.

> El puntaje **ordena** cuentas; no es una probabilidad calibrada. Las acciones sugeridas son candidatas: su efecto todavía no está medido.
