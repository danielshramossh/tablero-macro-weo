"""
Descarga los indicadores del tablero y los guarda como CSV listos para Power BI.

Fuentes:
  - FMI, World Economic Outlook (API DataMapper): indicadores macroeconomicos
    y proyecciones.
  - Banco Mundial, World Development Indicators (estimaciones modeladas de la
    OIT): tasa de desempleo comparable entre paises. El WEO no la publica para
    Guatemala.

Salida (carpeta data/):
  - hechos.csv        -> ISO, Indicador, Anio, Valor
  - dim_pais.csv      -> ISO, Pais   (solo paises con datos)
  - dim_indicador.csv -> Indicador, Nombre, Unidad, Fuente, AnioProyeccion, UltimaModificacion
  - snapshots/hechos_AAAA-MM.csv -> copia de hechos.csv por edicion del WEO

Notas:
  - El catalogo de indicadores del FMI se lee de la API v2 (trae projection-year).
    Si la v2 falla, se usa la v1 y el anio de proyeccion se deriva de la edicion.
  - En los indicadores que NO son del WEO, AnioProyeccion guarda el ultimo anio
    con dato; no significa que la serie tenga proyecciones.
  - Si cualquier indicador falla, el script termina SIN escribir archivos, para
    que el flujo automatico no suba datos incompletos.
"""
import csv
import re
import shutil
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
BASE_V2 = "https://www.imf.org/external/datamapper/api/v2"
BASE_BM = "https://api.worldbank.org/v2"
SALIDA = Path(__file__).resolve().parent.parent / "data"

# Codigos del FMI a descargar. El script valida que existan en el catalogo.
INDICADORES = [
    "NGDP_RPCH",    # Crecimiento del PIB real
    "PCPIPCH",      # Inflacion (promedio)
    "GGXWDG_NGDP",  # Deuda bruta del gobierno, % del PIB
    "LUR",          # Tasa de desempleo (WEO; Guatemala no tiene dato)
    "BCA_NGDPD",    # Cuenta corriente, % del PIB
    "BCA",          # Cuenta corriente, miles de millones USD
    "NGDPD",        # PIB, precios corrientes (miles de millones USD)
    "LP",           # Poblacion (millones)
    "NGDPDPC",      # PIB per capita, precios corrientes (USD)
    "GGXCNL_NGDP",  # Balance fiscal (prestamo/endeudamiento neto), % del PIB
]

# Indicadores del Banco Mundial: codigo propio -> configuracion
INDICADORES_BM = {
    "LUR_OIT": {
        "codigo_bm": "SL.UEM.TOTL.ZS",
        "nombre": "Unemployment rate, ILO modeled estimate",
        "unidad": "Percent of labor force",
        "fuente": "World Bank, World Development Indicators (ILO modeled estimates)",
    },
}

# Codigos ISO que el Banco Mundial escribe distinto al FMI
ISO_BM_A_FMI = {"XKX": "UVK", "PSE": "WBG"}

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.imf.org/external/datamapper/",
}
HEADERS_BM = {"User-Agent": "tablero-macro-weo (proyecto academico)"}

SESION = requests.Session()
SESION.headers.update(HEADERS)

MESES = {"January": "01", "February": "02", "March": "03", "April": "04",
         "May": "05", "June": "06", "July": "07", "August": "08",
         "September": "09", "October": "10", "November": "11", "December": "12"}


def _pedir(url):
    """Peticion al FMI; si hay 403, reintenta imitando un navegador real."""
    r = SESION.get(url, timeout=30)
    if r.status_code == 403:
        if cr is None:
            raise PermissionError(
                "El FMI respondio 403. Instala curl_cffi: pip install curl_cffi"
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


def get_json_bm(url, params, intentos=5):
    """Peticion al Banco Mundial (no necesita encabezados de navegador)."""
    for i in range(intentos):
        try:
            r = requests.get(url, params=params, headers=HEADERS_BM, timeout=120)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            espera = 2 ** i
            print(f"Error en {url}: {e}. Reintento en {espera}s", file=sys.stderr)
            time.sleep(espera)
    raise RuntimeError(f"No se pudo descargar {url}")


def descargar_bm(codigo_bm, paises):
    """Descarga un indicador del Banco Mundial para todos los paises.

    Devuelve (filas, ultima_actualizacion) con filas = [(iso_fmi, anio, valor)].
    Solo se conservan los paises que existen en la lista del FMI.
    """
    url = f"{BASE_BM}/country/all/indicator/{codigo_bm}"
    filas = []
    ultima = None
    pagina = 1
    while True:
        params = {"format": "json", "per_page": 5000, "page": pagina,
                  "date": "1980:2031"}
        datos = get_json_bm(url, params)
        if not isinstance(datos, list) or len(datos) < 2 or not datos[1]:
            raise RuntimeError(
                f"Respuesta inesperada del Banco Mundial para {codigo_bm}: "
                f"{str(datos)[:200]}"
            )
        cabecera, registros = datos[0], datos[1]
        ultima = cabecera.get("lastupdated") or ultima
        for r in registros:
            valor = r.get("value")
            if valor is None:
                continue
            iso = r.get("countryiso3code") or ""
            iso = ISO_BM_A_FMI.get(iso, iso)
            if iso in paises:              # descarta agregados y paises ajenos al FMI
                filas.append((iso, int(r["date"]), round(valor, 4)))
        if pagina >= int(cabecera.get("pages", 1)):
            break
        pagina += 1
    if not filas:
        raise RuntimeError(
            f"El Banco Mundial no devolvio datos utilizables para {codigo_bm}"
        )
    return sorted(filas), ultima


def anio_edicion(fuente):
    """'World Economic Outlook (October 2026)' -> 2026."""
    m = re.search(r"(\d{4})", fuente or "")
    return int(m.group(1)) if m else None


def etiqueta_edicion(fuente):
    """'World Economic Outlook (October 2026)' -> '2026-10'."""
    m = re.search(r"\((\w+) (\d{4})\)", fuente or "")
    if not m:
        return None
    return f"{m.group(2)}-{MESES.get(m.group(1), '00')}"


def limpiar(texto):
    """Quita saltos de linea y espacios repetidos."""
    return " ".join((texto or "").split())


def main():
    SALIDA.mkdir(exist_ok=True)

    print("Descargando catalogo de indicadores y paises del FMI...")
    try:
        catalogo = get_json("indicators", base=BASE_V2)["indicators"]
    except PermissionError:
        raise
    except Exception:
        print("AVISO: la v2 no esta disponible, se usa la v1 "
              "(AnioProyeccion se deriva de la edicion).", file=sys.stderr)
        catalogo = get_json("indicators")["indicators"]
    paises = get_json("countries")["countries"]

    # Validar codigos del FMI
    faltantes = [c for c in INDICADORES if c not in catalogo]
    if faltantes:
        print(f"AVISO: estos codigos NO existen en el catalogo: {faltantes}",
              file=sys.stderr)
    validos = [c for c in INDICADORES if c in catalogo]
    if not validos:
        raise SystemExit("Ningun indicador valido. Revisa la lista INDICADORES.")

    # Descargar todo en memoria antes de escribir nada
    series = {}       # FMI: codigo -> {iso: {anio: valor}}
    series_bm = {}    # Banco Mundial: codigo propio -> (filas, ultima_actualizacion)
    fallidos = []

    for cod in validos:
        print(f"Descargando {cod}...")
        try:
            series[cod] = get_json(cod)["values"][cod]
        except PermissionError:
            raise
        except Exception as e:
            print(f"AVISO: no se pudo obtener {cod}: {e!r}", file=sys.stderr)
            fallidos.append(cod)
        time.sleep(0.5)                    # evita rafagas de peticiones

    # Paises con datos del FMI: el Banco Mundial solo se agrega a esos, para que
    # el selector de paises no incluya territorios que solo tienen desempleo
    isos_fmi = {iso for cod in series for iso, serie in series[cod].items()
                if iso in paises and any(v is not None for v in serie.values())}

    for cod, cfg in INDICADORES_BM.items():
        print(f"Descargando {cod} (Banco Mundial: {cfg['codigo_bm']})...")
        try:
            series_bm[cod] = descargar_bm(cfg["codigo_bm"], isos_fmi)
        except Exception as e:
            print(f"AVISO: no se pudo obtener {cod}: {e!r}", file=sys.stderr)
            fallidos.append(cod)

    if fallidos:
        raise SystemExit(
            f"Fallaron estos indicadores: {fallidos}. No se escribio ningun "
            "archivo, para no dejar datos incompletos."
        )

    descargados = [c for c in validos if c in series]

    # dim_indicador.csv (la columna Fuente trae la edicion del WEO)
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
        for cod, cfg in INDICADORES_BM.items():
            filas_bm, ultima_bm = series_bm[cod]
            ultimo_anio = max(anio for _, anio, _ in filas_bm)
            w.writerow([cod, cfg["nombre"], cfg["unidad"], cfg["fuente"],
                        ultimo_anio, ultima_bm])

    # hechos.csv (formato largo); anotamos que paises tienen datos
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
        for cod in INDICADORES_BM:
            for iso, anio, valor in series_bm[cod][0]:
                w.writerow([iso, cod, anio, valor])
                isos_con_datos.add(iso)
                filas += 1

    # dim_pais.csv: solo paises que tienen datos
    omitidos = sorted(set(paises) - isos_con_datos)
    with open(SALIDA / "dim_pais.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["ISO", "Pais"])
        for iso in sorted(isos_con_datos):
            nombre = limpiar(paises[iso].get("label")) or iso
            w.writerow([iso, nombre])

    # Copia por edicion del WEO (para comparar proyecciones en el futuro)
    etiqueta = etiqueta_edicion(limpiar(catalogo[descargados[0]].get("source")))
    if etiqueta:
        destino = SALIDA / "snapshots" / f"hechos_{etiqueta}.csv"
        destino.parent.mkdir(exist_ok=True)
        if not destino.exists():
            shutil.copyfile(SALIDA / "hechos.csv", destino)
            print(f"Copia guardada: {destino.name}")

    print()
    print(f"Indicadores del FMI descargados ({len(descargados)}): {descargados}")
    for cod in INDICADORES_BM:
        n_paises = len({iso for iso, _, _ in series_bm[cod][0]})
        print(f"Indicador del Banco Mundial: {cod} ({n_paises} paises)")
    print(f"Filas en hechos.csv: {filas}")
    print(f"Paises en dim_pais: {len(isos_con_datos)}")
    print(f"Codigos omitidos por no tener datos: {omitidos}")


if __name__ == "__main__":
    main()