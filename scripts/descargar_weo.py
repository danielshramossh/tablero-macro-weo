"""
Descarga indicadores del WEO (FMI) desde la API DataMapper
y los guarda como CSV listos para Power BI.

Salida (carpeta data/):
  - hechos.csv        -> ISO, Indicador, Anio, Valor
  - dim_pais.csv      -> ISO, Pais   (solo países con datos)
  - dim_indicador.csv -> Indicador, Nombre, Unidad, Fuente, AnioProyeccion, UltimaModificacion
"""
import csv
import sys
import time
from pathlib import Path

import requests

# curl_cffi es opcional: se usa solo si el FMI responde 403 a requests
try:
    from curl_cffi import requests as cr
except ImportError:
    cr = None

BASE = "https://www.imf.org/external/datamapper/api/v1"
SALIDA = Path(__file__).resolve().parent.parent / "data"

# Códigos a descargar. El script valida que existan en el catálogo.
INDICADORES = [
    "NGDP_RPCH",    # Crecimiento del PIB real
    "PCPIPCH",      # Inflación (promedio)
    "GGXWDG_NGDP",  # Deuda bruta del gobierno, % del PIB
    "LUR",          # Tasa de desempleo
    "BCA_NGDPD",    # Cuenta corriente, % del PIB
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


def get_json(ruta, intentos=5):
    url = f"{BASE}/{ruta}"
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


def main():
    SALIDA.mkdir(exist_ok=True)

    print("Descargando catálogo de indicadores y países...")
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

    # dim_indicador.csv (la columna Fuente trae la edición del WEO)
    with open(SALIDA / "dim_indicador.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Indicador", "Nombre", "Unidad", "Fuente",
                    "AnioProyeccion", "UltimaModificacion"])
        for cod in validos:
            i = catalogo[cod]
            w.writerow([cod, i.get("label"), i.get("unit"), i.get("source"),
                        i.get("projection-year"), i.get("last-modified")])

    # hechos.csv (formato largo); anotamos qué países tienen datos
    isos_con_datos = set()
    filas = 0
    with open(SALIDA / "hechos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ISO", "Indicador", "Anio", "Valor"])
        for cod in validos:
            print(f"Descargando {cod}...")
            datos = get_json(cod)["values"][cod]
            for iso, serie in datos.items():
                if iso not in paises:      # descarta regiones y grupos
                    continue
                for anio, valor in serie.items():
                    if valor is not None:
                        w.writerow([iso, cod, int(anio), valor])
                        isos_con_datos.add(iso)
                        filas += 1
            time.sleep(0.5)                # evita ráfagas de peticiones

    # dim_pais.csv: solo países que tienen datos
    omitidos = sorted(set(paises) - isos_con_datos)
    with open(SALIDA / "dim_pais.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ISO", "Pais"])
        for iso in sorted(isos_con_datos):
            nombre = (paises[iso].get("label") or "").strip() or iso
            w.writerow([iso, nombre])

    print(f"Listo: {filas} filas en hechos.csv")
    print(f"Países en dim_pais: {len(isos_con_datos)}")
    print(f"Códigos omitidos por no tener datos: {omitidos}")


if __name__ == "__main__":
    main()