"""
Descarga los datos crudos de LeadSales desde la carpeta compartida de Google Drive del equipo.

Corrige el problema de la Evidencia 5: `gdown.download_folder` no bajaba todos los archivos
(límite de archivos por carpeta y subcarpetas v2/v3 con nombres repetidos), así que había que
bajar algunos a mano. Aquí cada archivo se descarga por su ID, se verifica su tamaño y, si ya
existe con el tamaño correcto, no se vuelve a bajar.

Uso:
    python data/descargar_datos.py            # baja lo que falte a data/raw/
    python data/descargar_datos.py --revisar  # solo dice qué falta, sin descargar

Carpeta de Drive (pública con el enlace):
https://drive.google.com/drive/folders/1OABVH8AO8Wy9qIjJbVESlBc5h8EBtoVF
"""
from pathlib import Path
import sys

RAIZ = Path(__file__).resolve().parent / "raw"

# nombre: (versión del paquete, ID de Google Drive, tamaño en bytes)
# v3 (corte 31-oct-2026) reemplaza a los CSV de la v2; los JSON de texto solo existen en la v2 (corte 16-ago-2026).
ARCHIVOS = {
    "perfil_cuentas.csv":                    ("v3", "10FCmgvKXDmdK3dYM1OFc6XYkqbL0BmHo", 485_513),
    "panel_mensual.csv":                     ("v3", "12DLnPkLAklU9CXXpfE2T4_cM1xX1IZam", 2_615_087),
    "facturacion_eventos.csv":               ("v3", "1r5e4V0s_wdDYsm3j8Z3EcUcVK5O95sHU", 1_112_730),
    "cancelaciones.csv":                     ("v3", "1Lj8TZoZpCo_nmzx9_Yfv3Nnw-R4q3Amn", 219_926),
    "cobros_partidas.csv":                   ("v3", "1tKkLlKAXYaSySo54fYxyqYJmVZXPX8Ao", 5_025_424),
    "tickets_tiempos.csv":                   ("v3", "1Iumhjuz9FrvvDfk_zczPCoLaorE7I6ED", 1_309_302),
    "intervenciones_kam.csv":                ("v3", "1wPDlezkeFrbyvx0vXeOHSKsOq0IGPmcs", 635_178),
    "resultado_intervencion_por_cuenta.csv": ("v3", "1TS7lwP58xNoPsSQr_JrOAwEYs2d50lZy", 178_245),
    "historial_canales_eventos.csv":         ("v3", "1aPCZPHCt9aFDa2kiRUvqot3oFuMBagkV", 4_505_690),
    "soporte_intercom.json":                 ("v2", "1y8DIT_fcN8JllSimcGfTVbZOaQfQlqQk", 26_409_265),
    "reuniones_samu.json":                   ("v2", "1PK45QiNy5JBuH9pTCc_Ucb3BBNwsBd2t", 105_698_297),
}


def ruta(nombre):
    """Ruta local de un archivo crudo: data/raw/<versión>/<nombre>."""
    return RAIZ / ARCHIVOS[nombre][0] / nombre


def completo(nombre):
    """True si el archivo existe y pesa exactamente lo mismo que en Drive."""
    p = ruta(nombre)
    return p.exists() and p.stat().st_size == ARCHIVOS[nombre][2]


def faltantes():
    return [n for n in ARCHIVOS if not completo(n)]


def descargar(reintentos=2):
    """Baja por ID cada archivo que falte o esté incompleto. Devuelve la lista de los que no se pudieron bajar."""
    try:
        import gdown
    except ImportError:
        raise SystemExit("Falta gdown: pip install -r requirements.txt")
    for nombre in faltantes():
        version, fid, tam = ARCHIVOS[nombre]
        destino = ruta(nombre)
        destino.parent.mkdir(parents=True, exist_ok=True)
        for intento in range(1, reintentos + 2):
            print(f"Descargando {version}/{nombre} ({tam / 1e6:.1f} MB), intento {intento}…")
            gdown.download(id=fid, output=str(destino), quiet=True)
            if completo(nombre):
                break
    pendientes = faltantes()
    for n in pendientes:
        print(f"✗ {n}: no se pudo descargar completo. Bájalo a mano de "
              f"https://drive.google.com/file/d/{ARCHIVOS[n][1]} y ponlo en {ruta(n)}")
    if not pendientes:
        print(f"✓ Los {len(ARCHIVOS)} archivos crudos están completos en data/raw/")
    return pendientes


if __name__ == "__main__":
    if "--revisar" in sys.argv:
        f = faltantes()
        print("Todo completo." if not f else "Faltan: " + ", ".join(f))
    else:
        sys.exit(1 if descargar() else 0)
