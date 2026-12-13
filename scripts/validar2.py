import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
with open(DATA / "hechos.csv", encoding="utf-8") as f:
    filas = list(csv.DictReader(f))

anios = ["2007", "2008", "2009", "2010", "2015", "2020", "2025", "2026", "2027"]
for ind in ("NGDP_RPCH", "PCPIPCH", "GGXWDG_NGDP"):
    for iso in ("USA", "GTM"):
        d = {r["Anio"]: r["Valor"] for r in filas
             if r["Indicador"] == ind and r["ISO"] == iso}
        print(f"{ind:12} {iso}:", {a: d.get(a, "-") for a in anios})