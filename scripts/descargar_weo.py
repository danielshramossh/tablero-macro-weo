import csv
import sys
import time
from pathlib import Path

import requests

BASE = "https://www.imf.org/external/datamapper/api/v1"
HEADERS = {"User-Agent": "Mozilla/5.0 (tablero-macro-weo; proyecto academico)"}
SALIDA = Path(__file__).resolve().parent.parent / "data"

# Códigos a descargar. El script valida que existan en el catálogo.
INDICADORES = [
    "NGDP_RPCH",    # Crecimiento del PIB real
    "PCPIPCH",      # Inflación (promedio)
    "GGXWDG_NGDP",  # Deuda bruta del gobierno, % del PIB
    "LUR",          # Tasa de desempleo
    "BCA_NGDPD",    # Cuenta corriente, % del PIB (verificar que exista)
]


def get_json(ruta, intentos=5):
    url = f"{BASE}/{ruta}"
    for i in range(intentos):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            espera = 2 ** i
            print(f"Error en {url}: {e}. Reintento en {espera}s", file=sys.stderr)
            time.sleep(espera)
    raise RuntimeError(f"No se pudo descargar {url}")


def main():
    SALIDA.mkdir(exist_ok=True)

    catalogo = get_json("indicators")["indicators"]
    paises = get_json("countries")["countries"]

    # Validar códigos
    faltantes = [c for c in INDICADORES if c not in catalogo]
    if faltantes:
        print(f"Códigos que NO existen en el catálogo: {faltantes}", file=sys.stderr)
    validos = [c for c in INDICADORES if c in catalogo]

    # dim_pais.csv
    with open(SALIDA / "dim_pais.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ISO", "Pais"])
        for iso, info in sorted(paises.items()):
            w.writerow([iso, info.get("label", iso)])

    # dim_indicador.csv (incluye la fuente: trae la edición del WEO)
    with open(SALIDA / "dim_indicador.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Indicador", "Nombre", "Unidad", "Fuente", "AnioProyeccion", "UltimaModificacion"])
        for cod in validos:
            i = catalogo[cod]
            w.writerow([cod, i.get("label"), i.get("unit"), i.get("source"),
                        i.get("projection-year"), i.get("last-modified")])

    # hechos.csv (formato largo)
    filas = 0
    with open(SALIDA / "hechos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ISO", "Indicador", "Anio", "Valor"])
        for cod in validos:
            datos = get_json(cod)["values"][cod]
            for iso, serie in datos.items():
                if iso not in paises:      # descarta regiones y grupos
                    continue
                for anio, valor in serie.items():
                    if valor is not None:
                        w.writerow([iso, cod, int(anio), valor])
                        filas += 1
            time.sleep(0.5)                # el FMI es sensible a ráfagas
    print(f"Listo: {filas} filas en hechos.csv")


if __name__ == "__main__":
    main()
