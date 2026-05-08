#!/usr/bin/env python3
"""
pez_gordo.py — Reto OSINT SECOP II

Identifica al contratista persona natural (Cédula de Ciudadanía) que cumple
simultáneamente:
  1) tiene contratos firmados con >= 10 entidades públicas distintas,
  2) posee el mayor monto total acumulado entre los que cumplen (1),
  3) su dirección domiciliaria está publicada en el dataset.

Imprime: nombre, cédula, dirección, # entidades, # contratos, monto total,
supervisores (nombre + cédula) y entidades contratantes.

Uso:
    python3 pez_gordo.py <ruta_al_csv>
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

CHUNK_SIZE = 250_000

# Placeholders que SECOP usa cuando un campo no está publicado.
PLACEHOLDERS = {
    "no definido", "no definida", "no aplica", "n/a", "na",
    "null", "none", "ninguno", "ninguna", "sin definir",
    "sin direccion", "sin dirección", "x", "-", "...",
}

USECOLS = [
    "TipoDocProveedor",
    "Documento Proveedor",
    "Proveedor Adjudicado",
    "Nombre Entidad",
    "Valor del Contrato",
    "Domicilio Representante Legal",
    "Nombre supervisor",
    "Número de documento supervisor",
    "Tipo de documento supervisor",
]


def to_num(s: pd.Series) -> pd.Series:
    """Convierte strings tipo '$40,825,000' a float."""
    return pd.to_numeric(
        s.astype("string").str.replace(r"[\$,\s]", "", regex=True),
        errors="coerce",
    ).fillna(0.0)


def clean(s: pd.Series) -> pd.Series:
    """Strip + colapsa cadenas vacías a NA."""
    s = s.astype("string").str.strip()
    return s.where(s.str.len() > 0)


def is_valid_address(s: pd.Series) -> pd.Series:
    """True cuando hay una dirección real publicada (no placeholder)."""
    base = s.astype("string").str.strip()
    low = base.str.lower()
    return base.notna() & (base.str.len() >= 5) & ~low.isin(PLACEHOLDERS)


def is_valid_cedula(s: pd.Series) -> pd.Series:
    """True cuando el documento es una cédula real: solo dígitos, 5–10 caracteres."""
    base = s.astype("string").str.strip()
    return base.notna() & base.str.fullmatch(r"\d{5,10}")


def main(csv_path: str) -> None:
    path = Path(csv_path)
    if not path.exists():
        sys.exit(f"ERROR: archivo no encontrado: {csv_path}")

    print(f"[1/3] Leyendo {path.name}  (~{path.stat().st_size/1e9:.2f} GB) en chunks de {CHUNK_SIZE:,} filas...", flush=True)

    sum_val: dict[str, float] = defaultdict(float)
    cnt_contratos: dict[str, int] = defaultdict(int)
    set_entidades: dict[str, set[str]] = defaultdict(set)
    cnt_nombre: dict[str, Counter] = defaultdict(Counter)
    cnt_dir: dict[str, Counter] = defaultdict(Counter)
    set_supervisores: dict[str, set[tuple[str, str, str]]] = defaultdict(set)

    n_total = 0
    n_pn = 0

    for i, chunk in enumerate(
        pd.read_csv(path, chunksize=CHUNK_SIZE, low_memory=False, dtype=str, usecols=USECOLS)
    ):
        n_total += len(chunk)

        tipo = clean(chunk["TipoDocProveedor"])
        mask = tipo == "Cédula de Ciudadanía"
        sub = chunk.loc[mask].copy()
        if sub.empty:
            continue

        sub["ced"] = clean(sub["Documento Proveedor"])
        sub = sub[is_valid_cedula(sub["ced"])]
        if sub.empty:
            continue

        sub["val"] = to_num(sub["Valor del Contrato"])
        sub["ent"] = clean(sub["Nombre Entidad"])
        # Solo direcciones reales (excluye "No Definido", vacíos, placeholders)
        dom_raw = sub["Domicilio Representante Legal"]
        sub["dom"] = dom_raw.where(is_valid_address(dom_raw))
        sub["name"] = clean(sub["Proveedor Adjudicado"])
        sub["sup_n"] = clean(sub["Nombre supervisor"])
        sub["sup_d"] = clean(sub["Número de documento supervisor"])
        sub["sup_t"] = clean(sub["Tipo de documento supervisor"])

        n_pn += len(sub)

        # Sumas y conteos por cédula
        for ced, v in sub.groupby("ced")["val"].sum().items():
            sum_val[ced] += float(v)
        for ced, c in sub.groupby("ced").size().items():
            cnt_contratos[ced] += int(c)

        # Entidades distintas por cédula
        ent_pairs = sub[["ced", "ent"]].dropna().drop_duplicates()
        for ced, ent in ent_pairs.itertuples(index=False, name=None):
            set_entidades[ced].add(ent)

        # Nombres del proveedor (frecuencia)
        for (ced, name), c in sub[["ced", "name"]].dropna().value_counts().items():
            cnt_nombre[ced][name] += int(c)

        # Direcciones publicadas (frecuencia)
        for (ced, dom), c in sub[["ced", "dom"]].dropna().value_counts().items():
            cnt_dir[ced][dom] += int(c)

        # Supervisores únicos (tipo, nombre, doc)
        sup_df = sub[["ced", "sup_n", "sup_d", "sup_t"]].dropna(subset=["sup_n"])
        for ced, sn, sd, st in sup_df.drop_duplicates().itertuples(index=False, name=None):
            set_supervisores[ced].add((sn, sd if pd.notna(sd) else "", st if pd.notna(st) else ""))

        if i % 2 == 0:
            print(
                f"   chunk {i:>3} | filas={n_total:,} | "
                f"personas naturales={n_pn:,} | cédulas únicas={len(sum_val):,}",
                flush=True,
            )

    print(f"\n[2/3] Total filas leídas: {n_total:,}", flush=True)
    print(f"     Contratos con persona natural (CC): {n_pn:,}", flush=True)
    print(f"     Cédulas únicas: {len(sum_val):,}", flush=True)

    # Aplicar filtros: >=10 entidades distintas Y dirección publicada
    candidatos = [
        c for c in sum_val
        if len(set_entidades[c]) >= 10 and len(cnt_dir[c]) > 0
    ]
    print(f"     Candidatos (>=10 entidades + dirección publicada): {len(candidatos):,}", flush=True)
    if not candidatos:
        sys.exit("No se encontró contratista que cumpla las 3 condiciones.")

    candidatos.sort(key=lambda c: sum_val[c], reverse=True)
    ganador = candidatos[0]

    nombre = cnt_nombre[ganador].most_common(1)[0][0]
    direccion = cnt_dir[ganador].most_common(1)[0][0]

    print("\n" + "=" * 90)
    print(" PERFIL DEL CONTRATISTA — Pez Gordo SECOP II")
    print("=" * 90)
    print(f" Nombre completo            : {nombre}")
    print(f" Cédula de Ciudadanía       : {ganador}")
    print(f" Dirección domiciliaria     : {direccion}")
    print(f" Número de entidades        : {len(set_entidades[ganador])}")
    print(f" Número de contratos        : {cnt_contratos[ganador]:,}")
    print(f" Monto total acumulado COP  : ${sum_val[ganador]:,.0f}")

    # Top 3 candidatos para auditoría
    print("\n Top 5 candidatos por monto (auditoría):")
    print(f" {'#':<3} {'Cédula':<14} {'Entidades':>10} {'Contratos':>10} {'Monto COP':>22}  Nombre")
    for rk, ced in enumerate(candidatos[:5], 1):
        nm = cnt_nombre[ced].most_common(1)[0][0] if cnt_nombre[ced] else ""
        print(f" {rk:<3} {ced:<14} {len(set_entidades[ced]):>10} {cnt_contratos[ced]:>10,} ${sum_val[ced]:>20,.0f}  {nm}")

    # Supervisores
    sups = sorted(set_supervisores[ganador])
    print(f"\n Supervisores únicos: {len(sups)}  (mostrando hasta 5)")
    for j, (sn, sd, st) in enumerate(sups[:5], 1):
        tipo_doc = st if st else "Doc"
        print(f"   {j}. {sn}  ({tipo_doc} {sd})")

    # Entidades contratantes
    ents = sorted(set_entidades[ganador])
    print(f"\n Entidades contratantes únicas: {len(ents)}  (mostrando hasta 10)")
    for j, e in enumerate(ents[:10], 1):
        print(f"   {j}. {e}")

    # Otras direcciones publicadas (si más de una)
    if len(cnt_dir[ganador]) > 1:
        print(f"\n Otras direcciones publicadas para esta cédula ({len(cnt_dir[ganador])} en total):")
        for d, c in cnt_dir[ganador].most_common(5):
            print(f"   - {d}  ({c} contratos)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"Uso: python3 {sys.argv[0]} <ruta_al_csv>")
    main(sys.argv[1])
