import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

with open(DATA / "dim_pais.csv", encoding="utf-8") as f:
    en_dim = {r["ISO"] for r in csv.DictReader(f)}
with open(DATA / "hechos.csv", encoding="utf-8") as f:
    con_datos = {r["ISO"] for r in csv.DictReader(f)}

print("Países en dim_pais.csv:", len(en_dim))
print("Países con datos en hechos.csv:", len(con_datos))
print("En dim_pais pero sin datos:", sorted(en_dim - con_datos))