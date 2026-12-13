import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

with open(DATA / "hechos.csv", encoding="utf-8") as f:
    filas = list(csv.DictReader(f))

for iso in ("ATI", "ATL"):
    n = sum(1 for r in filas if r["ISO"] == iso)
    print(f"{iso}: {n} filas en hechos.csv")

with open(DATA / "dim_pais.csv", encoding="utf-8") as f:
    vacios = [r["ISO"] for r in csv.DictReader(f) if not r["Pais"].strip()]
print("Códigos sin nombre en dim_pais:", vacios)