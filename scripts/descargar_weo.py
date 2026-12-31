"""
Descarga indicadores del WEO (FMI) desde la API DataMapper
y los guarda como CSV listos para Power BI.

Salida (carpeta data/):
  - hechos.csv        -> ISO, Indicador, Anio, Valor
  - dim_pais.csv      -> ISO, Pais   (solo países con datos)
  - dim_indicador.csv -> Indicador, Nombre, Unidad, Fuente, AnioProyeccion, UltimaModificacion

Notas:
  - El catálogo de indicadores se lee de la API v2 (trae projection-year).
    Si la v2 falla, se usa la v1 y el año de proyección se deriva de la edición.
  - Los datos se leen de la API v1.
"""
import csv
import re
import sys
import time
import shutil
from pathlib import Path

import requests

# curl_cffi es opcional: se usa solo si el FMI responde 403 a requests
try:
    from curl_cffi import requests as cr
except ImportError:
    cr = None

BASE = "https://www.imf.org/external/datamapper/api/v1"
BASE_V2 = "https://www.imf.org/external/datamapper/api/v2"
SALIDA = Path(__file__).resolve().parent.parent / "data"

# Códigos a descargar. El script valida que existan en el catálogo.
INDICADORES = [
    "NGDP_RPCH",    # Crecimiento del PIB real
    "PCPIPCH",      # Inflación (promedio)
    "GGXWDG_NGDP",  # Deuda bruta del gobierno, % del PIB
    "LUR",          # Tasa de desempleo
    "BCA_NGDPD",    # Cuenta corriente, % del PIB
    "BCA",          # Cuenta corriente, miles de millones USD
    "NGDPD",        # PIB, precios corrientes (miles de millones USD)
    "LP",           # Población (millones)
    "NGDPDPC",      # PIB per cápita, precios corrientes (USD)
    "GGXCNL_NGDP",  # Balance fiscal (préstamo/endeudamiento neto), % del PIB
]

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.imf.org/external/datamapper/",
}

SESION = requests.Session()
SESION.headers.update(HEADERS)


def _pedir(url):
    """Hace la petición; si hay 403, reintenta imitando un navegador real."""
    r = SESION.get(url, timeout=30)
    if r.status_code == 403:
        if cr is None:
            raise PermissionError(
                "El FMI respondió 403. Instala curl_cffi: pip install curl_cffi"
            )
        r = cr.get(url, impersonate="chrome", timeout=30)
    r.raise_for_status()
    return r.json()


def get_json(ruta, intentos=5, base=BASE):
    url = f"{base}/{ruta}"
    for i in range(intentos):
        try:
            return _pedir(url)
        except PermissionError:
            raise  # reintentar no sirve de nada: hay que instalar curl_cffi
        except Exception as e:
            espera = 2 ** i
            print(f"Error en {url}: {e}. Reintento en {espera}s", file=sys.stderr)
            time.sleep(espera)
    raise RuntimeError(f"No se pudo descargar {url}")


def anio_edicion(fuente):
    """Extrae el año de la edición, p. ej. 'World Economic Outlook (October 2026)' -> 2026."""
    m = re.search(r"(\d{4})", fuente or "")
    return int(m.group(1)) if m else None


def limpiar(texto):
    """Quita saltos de línea y espacios repetidos."""
    return " ".join((texto or "").split())

MESES = {"January": "01", "February": "02", "March": "03", "April": "04",
         "May": "05", "June": "06", "July": "07", "August": "08",
         "September": "09", "October": "10", "November": "11", "December": "12"}


def etiqueta_edicion(fuente):
    """'World Economic Outlook (October 2026)' -> '2026-10'."""
    m = re.search(r"\((\w+) (\d{4})\)", fuente or "")
    if not m:
        return None
    return f"{m.group(2)}-{MESES.get(m.group(1), '00')}"

def main():
    SALIDA.mkdir(exist_ok=True)

    print("Descargando catálogo de indicadores y países...")
    try:
        catalogo = get_json("indicators", base=BASE_V2)["indicators"]
    except PermissionError:
        raise
    except Exception:
        print("AVISO: la v2 no está disponible, se usa la v1 "
              "(AnioProyeccion se deriva de la edición).", file=sys.stderr)
        catalogo = get_json("indicators")["indicators"]
    paises = get_json("countries")["countries"]

    # Validar códigos
    faltantes = [c for c in INDICADORES if c not in catalogo]
    if faltantes:
        print(f"AVISO: estos códigos NO existen en el catálogo: {faltantes}",
              file=sys.stderr)
    validos = [c for c in INDICADORES if c in catalogo]
    if not validos:
        raise SystemExit("Ningún indicador válido. Revisa la lista INDICADORES.")

    # Descargar las series en memoria; si un indicador falla, se reporta y se sigue
    series = {}      # codigo -> {iso: {anio: valor}}
    fallidos = []
    for cod in validos:
        print(f"Descargando {cod}...")
        try:
            datos = get_json(cod)["values"][cod]
        except PermissionError:
            raise
        except Exception as e:
            print(f"AVISO: no se pudo obtener {cod}: {e!r}", file=sys.stderr)
            fallidos.append(cod)
            continue
        series[cod] = datos
        time.sleep(0.5)                    # evita ráfagas de peticiones

    if not series:
        raise SystemExit("No se descargó ningún indicador.")

    descargados = [c for c in validos if c in series]

    # dim_indicador.csv (la columna Fuente trae la edición del WEO)
    with open(SALIDA / "dim_indicador.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Indicador", "Nombre", "Unidad", "Fuente",
                    "AnioProyeccion", "UltimaModificacion"])
        for cod in descargados:
            i = catalogo[cod]
            w.writerow([
                cod,
                limpiar(i.get("label")),
                limpiar(i.get("unit")),
                limpiar(i.get("source")),
                i.get("projection-year") or anio_edicion(i.get("source")),
                i.get("last-modified"),
            ])

    # hechos.csv (formato largo); anotamos qué países tienen datos
    isos_con_datos = set()
    filas = 0
    with open(SALIDA / "hechos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["ISO", "Indicador", "Anio", "Valor"])
        for cod in descargados:
            for iso, serie in series[cod].items():
                if iso not in paises:      # descarta regiones y grupos
                    continue
                for anio, valor in serie.items():
                    if valor is not None:
                        w.writerow([iso, cod, int(anio), valor])
                        isos_con_datos.add(iso)
                        filas += 1

    # dim_pais.csv: solo países que tienen datos
    omitidos = sorted(set(paises) - isos_con_datos)
    with open(SALIDA / "dim_pais.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["ISO", "Pais"])
        for iso in sorted(isos_con_datos):
            nombre = limpiar(paises[iso].get("label")) or iso
            w.writerow([iso, nombre])

    # Copia por edición del WEO (para comparar proyecciones en el futuro)
    etiqueta = etiqueta_edicion(limpiar(catalogo[descargados[0]].get("source")))
    if etiqueta:
        destino = SALIDA / "snapshots" / f"hechos_{etiqueta}.csv"
        destino.parent.mkdir(exist_ok=True)
        if not destino.exists():
            shutil.copyfile(SALIDA / "hechos.csv", destino)
            print(f"Copia guardada: {destino.name}")

    print()
    print(f"Indicadores descargados ({len(descargados)}): {descargados}")
    if fallidos:
        print(f"Indicadores que fallaron: {fallidos}")
    print(f"Filas en hechos.csv: {filas}")
    print(f"Países en dim_pais: {len(isos_con_datos)}")
    print(f"Códigos omitidos por no tener datos: {omitidos}")


if __name__ == "__main__":
    main()