import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

with open(DATA / "hechos.csv", encoding="utf-8") as f:
    filas = list(csv.DictReader(f))

print("Filas totales:", len(filas))
print("Indicadores:", sorted({r["Indicador"] for r in filas}))
print("Países:", len({r["ISO"] for r in filas}))

print("\nValores 2026:")
for ind in sorted({r["Indicador"] for r in filas}):
    for iso in ("GTM", "USA"):
        v = [r["Valor"] for r in filas

             if r["Indicador"] == ind and r["ISO"] == iso and r["Anio"] == "2026"]
        print(f"  {ind:12} {iso}: {v[0] if v else 'sin dato'}")

print("\nFuente de cada indicador:")
with open(DATA / "dim_indicador.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        print(f"  {r['Indicador']:12} {r['Fuente']}")