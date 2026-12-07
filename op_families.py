# Registry of machined-part "families" for OP (production order) generation.
#
# Each FamilyConfig bundles everything extractor_ops.py needs to go from raw
# extracted line items to a finished OP PDF for that part family: how to detect
# and process matching lines, which reference file to look up cut lengths from,
# and how the item table / operations checklist / copies ("vias") should look.

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

import pandas as pd

# ---------------------------------------------------------------------------
# FamilyConfig
# ---------------------------------------------------------------------------


@dataclass
class FamilyConfig:
    key: str
    label: str  # used in "Pedido X não tem <label>" skip messages
    match_keywords: list  # substrings used to build the shared order-estimate-line
    # regex in op_common.extract_data; process_fn does its own (often more
    # specific) filtering on the description, e.g. "PINO DE CENTRO" vs "PINO BALAN"
    reference_file: str  # filename under "Base de dados/"
    process_fn: Callable  # (data, excel_path) -> (DataFrame | None, int | None)
    columns: list  # (header_label, df_column, "cell"|"center", formatter|None)
    group_by: list  # df column names to group the item table sections by
    group_label: Callable  # (key_tuple) -> section header text
    table_col_widths: list
    operations: dict  # copy_key -> list of operation names
    copies: dict  # copy_key -> "VIA" display name
    output_prefix: str  # e.g. "OP Grampo"
    output_dir_name: str  # e.g. "OPs de Grampos"
    # Optional df column name; when set, each item row in the table gets an extra
    # full-width line below it with this column's text (e.g. a per-item process
    # list), instead of relying solely on the shared top-of-page checklist.
    item_detail_column: Optional[str] = None
    # When True, extractor_ops.py pools this family's matching lines across every
    # PDF in the run into a single consolidated OP (quantities summed per item)
    # plus a separate Pedido -> Cliente/Produto/Qtd report, instead of the default
    # one-OP-per-PDF behavior.
    consolidate_orders: bool = False
    # Filename (under "Base de dados/") of this family's running OP-number counter.
    # Only meaningful when consolidate_orders is True.
    op_counter_file: Optional[str] = None
    # Filename (under "Base de dados/") of this family's Pedido-number history —
    # every Pedido ever folded into a past consolidated OP, so a re-processed PDF
    # from weeks ago gets flagged instead of silently duplicating production.
    # Only meaningful when consolidate_orders is True.
    pedido_history_file: Optional[str] = None
    # When True, the OP page is landscape A4 instead of portrait — for families
    # whose item table has enough columns that portrait cramps them onto
    # multiple wrapped lines. table_col_widths must sum to 750 instead of 450.
    landscape: bool = False
    # When True, item table rows are vertically centered instead of top-aligned
    # — reads better once item_detail_column adds a taller checklist row under
    # each single-line item row.
    center_rows: bool = False
    # Optional fixed instructional note shown at the top of every via, right
    # under the header — unlike the dynamic "Avisos:" section, this always
    # shows (e.g. a tolerance reminder), regardless of whether anything
    # actually went wrong this run.
    top_note: Optional[str] = None


# ---------------------------------------------------------------------------
# Per-bitola lookup tables
#
# Small shop-floor tables keyed by Bitola (bar stock per u-bolt gauge, turning
# diameters per pin gauge) live as CSVs under "Base de dados/" next to each
# family's main reference file — same as every other dimension this pipeline
# uses — rather than hardcoded here.
# ---------------------------------------------------------------------------

GRAMPO_MATERIALS_FILE = "materiais_grampo.csv"
PINO_CENTRO_DIAMETERS_FILE = "diametros_pino_centro.csv"
PINO_BALANCA_DIAMETER_FILE = "diametro_corpo_pino_balanca.csv"


def _read_bitola_table(path, warnings, what):
    """Reads one per-bitola lookup CSV (every column as text, Bitola stripped).
    A missing file doesn't stop the run: returns None and records a console +
    OP warning, so the OP is still generated with `what` left blank.
    """
    if not path.exists():
        message = f"Tabela {path.name} não encontrada — {what} em branco nesta OP."
        print(f"[AVISO] {message}")
        warnings.append(message)
        return None
    table = pd.read_csv(path, encoding="utf-8-sig", dtype=str)
    table["Bitola"] = table["Bitola"].str.strip()
    return table


# ---------------------------------------------------------------------------
# GRAMPO (u-bolt) — moved verbatim from extractor_full_grampos_v3.2.py
# ---------------------------------------------------------------------------


def _load_grampo_materials(path, warnings):
    """Bitola -> bar stock diameter shown in the OP's MAT. column (kept as text,
    decimal comma included, exactly as the shop floor reads it)."""
    table = _read_bitola_table(path, warnings, "coluna MAT.")
    if table is None:
        return {}
    return dict(zip(table["Bitola"], table["Material"].str.strip()))


def _parse_grampo_description(desc):
    pattern = r'(M\s?\d+|\d+/\d+"?)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)(?:\s+([A-Z]+))?(.*)'
    try:
        if pd.isna(desc) or not isinstance(desc, str) or not desc.strip():
            return pd.Series([None, None, None, None])
        match = re.search(pattern, desc, re.IGNORECASE)
        if match:
            gauge = match.group(1).strip()
            width = match.group(2).strip()
            comp = match.group(3).strip()
            mod = (match.group(4) or '').strip().upper()
            rest = match.group(5) or ''
            if "UNC" in rest.upper() or "UNC" in mod:
                if "UNC" not in mod:
                    mod = f"{mod} UNC".strip()
                if not gauge.endswith("UNC"):
                    gauge = f"{gauge} UNC"
            return pd.Series([gauge, width, comp, mod])
        else:
            return pd.Series([None, None, None, None])
    except Exception:
        return pd.Series([None, None, None, None])


def _load_grampo_dimension_table(dimension_path):
    """Reads the Bitola/Abertura/Mod. -> mm "recipe" (cortes_grampo.csv)."""
    cut_sizes = pd.read_csv(dimension_path, encoding="utf-8-sig")
    cut_sizes[["Bitola", "Abertura", "Base", "Mod."]] = cut_sizes['Grampo'].str.split('x', expand=True)
    cut_sizes['mm'] = cut_sizes['mm'].astype(int)
    cut_sizes['Abertura'] = cut_sizes['Abertura'].astype(str).str.strip()
    cut_sizes['Bitola'] = cut_sizes['Bitola'].str.strip()
    cut_sizes['Mod.'] = cut_sizes['Mod.'].str.strip().str.upper()
    cut_sizes['Base'] = pd.to_numeric(cut_sizes['Base'], errors='coerce')
    return cut_sizes


_GRAMPO_CODE_KEYED_COLUMNS = ["Produto", "Descrição", "Bitola", "Abertura", "Mod.", "Corte", "status"]


def _auto_register_grampo(newly_resolved, code_keyed_path):
    """Appends newly-resolved Grampo codes to the code-keyed reference file
    (status="auto") and to a dated log, so a code parsed live on the shop
    floor doesn't need to be re-parsed on every future order. Returns the
    OP-facing warning text for each code registered this run.
    """
    if code_keyed_path.exists():
        reference = pd.read_csv(code_keyed_path, encoding="utf-8-sig", dtype={"Produto": str})
    else:
        reference = pd.DataFrame(columns=_GRAMPO_CODE_KEYED_COLUMNS)

    new_rows = newly_resolved.copy()
    new_rows["status"] = "auto"
    new_rows["Corte"] = new_rows["Corte"].astype(int)
    new_rows = new_rows[_GRAMPO_CODE_KEYED_COLUMNS]

    reference = pd.concat([reference, new_rows], ignore_index=True)
    reference = reference.drop_duplicates(subset="Produto", keep="last")
    reference.to_csv(code_keyed_path, index=False, encoding="utf-8-sig")

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_path = code_keyed_path.parent / "log_autocadastro_grampo.csv"
    log_rows = new_rows.assign(timestamp=timestamp)[["timestamp"] + _GRAMPO_CODE_KEYED_COLUMNS]
    log_rows.to_csv(log_path, mode="a", header=not log_path.exists(), index=False, encoding="utf-8-sig")

    messages = []
    for _, r in new_rows.iterrows():
        message = f"Código {r['Produto']} autocadastrado na base (Corte={int(r['Corte'])}mm, calculado a partir da descrição)."
        print(f"[INFO] Grampo: {message}")
        messages.append(message)
    return messages


def process_grampo(data, reference_path):
    """Looks Grampo codes up by Produto against the code-keyed reference
    first (fast, no parsing). A code not found there falls back to parsing
    its description and merging against cortes_grampo.csv (the Bitola/
    Abertura/Mod -> mm "recipe") — same approach this family always used.
    Anything the fallback resolves gets auto-registered back into the
    code-keyed reference (status="auto") so it's a straight lookup next time.
    A code that fails both (unparseable description, or a genuinely new
    Bitola/Abertura/Mod combo not yet in cortes_grampo.csv) prints the usual
    warning and is dropped, same as before.
    """
    from op_common import round_to_5

    code_keyed_path = reference_path
    dimension_path = reference_path.parent / "cortes_grampo.csv"

    if code_keyed_path.exists():
        reference = pd.read_csv(code_keyed_path, encoding="utf-8-sig", dtype={"Produto": str, "Abertura": str})
        reference["Produto"] = reference["Produto"].str.strip()
        reference["Bitola"] = reference["Bitola"].str.strip()
        reference["Abertura"] = reference["Abertura"].str.strip()
        reference["Mod."] = reference["Mod."].str.strip().str.upper()
    else:
        reference = pd.DataFrame(columns=_GRAMPO_CODE_KEYED_COLUMNS)

    warnings = []

    production_order = pd.DataFrame(data, columns=["Produto", "Descrição", "Qtd."])
    production_order["Produto"] = production_order["Produto"].astype(str).str.strip()
    ubolts = production_order[production_order['Descrição'].str.contains('GRAMPO', case=False, na=False)].copy()
    if ubolts.empty:
        return None, None, warnings

    ubolts = ubolts.merge(
        reference[["Produto", "Bitola", "Abertura", "Mod.", "Corte"]],
        on="Produto",
        how="left",
    )

    unresolved_mask = ubolts["Corte"].isna()
    if unresolved_mask.any() and dimension_path.exists():
        cut_sizes = _load_grampo_dimension_table(dimension_path)

        unresolved = ubolts[unresolved_mask].copy()
        unresolved["_row_id"] = unresolved.index
        unresolved[['Bitola', 'Abertura', 'Comp.', 'Mod.']] = unresolved['Descrição'].apply(_parse_grampo_description)
        unresolved['Comp.'] = pd.to_numeric(unresolved['Comp.'], errors='coerce')
        unresolved = unresolved.merge(
            cut_sizes[["Bitola", "Abertura", "Base", "Mod.", "mm"]],
            on=["Bitola", "Abertura", "Mod."],
            how="left",
        )

        computable = unresolved[["mm", "Base", "Comp."]].notna().all(axis=1)
        unresolved.loc[computable, "Corte"] = (
            unresolved.loc[computable, "mm"] + 2 * (unresolved.loc[computable, "Comp."] - unresolved.loc[computable, "Base"])
        ).apply(round_to_5)

        unresolved = unresolved.set_index("_row_id")
        for col in ["Bitola", "Abertura", "Mod.", "Corte"]:
            ubolts.loc[unresolved.index, col] = unresolved[col]

        newly_resolved = unresolved.loc[unresolved["Corte"].notna(), ["Produto", "Descrição", "Bitola", "Abertura", "Mod.", "Corte"]]
        newly_resolved = newly_resolved.drop_duplicates(subset="Produto")
        if not newly_resolved.empty:
            warnings.extend(_auto_register_grampo(newly_resolved, code_keyed_path))

    missing = ubolts[ubolts["Corte"].isna()]
    if not missing.empty:
        missing_codes = missing["Produto"].unique()
        print(f"[AVISO] Códigos de Grampo sem referência em {code_keyed_path.name} (nem por código, nem por descrição/dimensão): {', '.join(missing_codes)}")
        for code in missing_codes:
            warnings.append(f"Código {code} sem referência (nem por código, nem por descrição/dimensão) — item não incluído nesta OP.")

    ubolts = ubolts.dropna(subset=["Corte"])
    if ubolts.empty:
        return None, None, warnings

    materials = _load_grampo_materials(reference_path.parent / GRAMPO_MATERIALS_FILE, warnings)
    ubolts["Mat."] = ubolts["Bitola"].map(materials).fillna("")
    ubolts["Corte"] = ubolts["Corte"].astype(int)

    output_columns = ["Produto", "Mat.", "Descrição", "Qtd.", "Corte", "Bitola", "Abertura", "Mod."]
    ubolts = ubolts[output_columns]
    ubolts = ubolts.assign(Produzido="")
    ubolts = ubolts.sort_values(by="Corte", ascending=False)
    total_planned = int(ubolts["Qtd."].sum())
    return ubolts, total_planned, warnings


GRAMPO_CONFIG = FamilyConfig(
    key="grampo",
    label="GRAMPO",
    match_keywords=["GRAMPO"],
    reference_file="cortes_grampo_por_codigo.csv",
    process_fn=process_grampo,
    columns=[
        ("PROD.", "Produto", "cell", None),
        ("MAT.", "Mat.", "center", None),
        ("DESCRIÇÃO", "Descrição", "cell", None),
        ("QTD.", "Qtd.", "center", None),
        ("CORTE", "Corte", "center", None),
        ("PRODUZ.", "Produzido", "center", None),
    ],
    group_by=["Bitola", "Abertura", "Mod."],
    group_label=lambda k: f"{k[0]} X {k[1]} X {k[2]}",
    table_col_widths=[60, 50, 200, 45, 45, 50],
    operations={
        "preparacao": ["Corte", "Chanfro", "Laminação"],
        "dobra": ["Amassamento (Mod. A)", "Dobra", "Marcação / Enegrecimento"],
        "conferencia": ["Corte", "Chanfro", "Laminação", "Amassamento (Mod. A)", "Dobra", "Marcação / Enegrecimento"],
    },
    copies={
        "preparacao": "CORTE - CHANFRO - LAMINAÇÃO",
        "dobra": "AMASSADO - DOBRA - MARCAÇÃO",
        "conferencia": "CONFERÊNCIA",
    },
    output_prefix="OP Grampo",
    output_dir_name="OPs de Grampos",
)


# ---------------------------------------------------------------------------
# PINO DE CENTRO — like PINO BALANÇA, looked up by product code rather than
# parsed from the description. The reference (Base de dados/pino_de_centro_
# para_producao.csv) is code-keyed and already carries Bitola/Cabeça (split
# from its "tipo_rosca_cabeca" column), Corte (its "comprimento_bruto_mm"),
# and the machining specs the shop floor actually needs (head height/diameter,
# body diameter, thread diameter/length), each cross-checked by hand against a
# separate technical table — a "status" column of "confirmado"/"pendente"
# marks which codes are actually usable yet.
# ---------------------------------------------------------------------------


def _mm_format(v):
    return "" if pd.isna(v) else f"{v:.2f}".replace(".", ",")


# Diâmetro Corpo/Rosca tolerance windows (diametros_pino_centro.csv), confirmed
# by hand per Bitola (not per code — every code sharing a Bitola shares these).
# NOTE: pino_de_centro_para_producao.csv's own
# "diametro_rosca_mm" column is actually the nominal Corpo diameter (its
# values match this table's Corpo midpoints almost exactly), not a real
# thread-turning diameter — don't reuse it for "Diâmetro Rosca".
#
# Diâmetro Rosca here is smaller than Corpo because these threads are
# laminadas (rolled), not cut: the shaft is squeezed between roller dies
# shaped like the thread profile, which extrudes material both outward and
# inward to form the crests/roots. So the pre-rolling ("primitivo") diameter
# is deliberately below the finished major diameter — this isn't a
# measurement of the finished thread, it's the target turning diameter
# *before* rolling.


def _load_pino_centro_diameters(path, warnings):
    """Bitola -> {"corpo": (min, max), "rosca": (min, max)} in mm."""
    table = _read_bitola_table(path, warnings, "colunas DIÂM. CORPO/DIÂM. ROSCA")
    if table is None:
        return {}
    return {
        r["Bitola"]: {
            "corpo": (float(r["Corpo Mín"]), float(r["Corpo Máx"])),
            "rosca": (float(r["Rosca Mín"]), float(r["Rosca Máx"])),
        }
        for _, r in table.iterrows()
    }


def _corpo_rosca_range(diameters, bitola, key):
    spec = diameters.get(bitola)
    if not spec:
        return ""
    low, high = spec[key]
    return f"{_mm_format(low)}-{_mm_format(high)}"


def process_pino_centro(data, reference_path):
    reference = pd.read_csv(reference_path, encoding="utf-8-sig", dtype={"codigo": str})
    reference["Produto"] = reference["codigo"].str.zfill(8)
    reference[["Bitola", "Cabeça"]] = reference["tipo_rosca_cabeca"].str.rsplit(" ", n=1, expand=True)
    reference = reference.rename(columns={
        "comprimento_bruto_mm": "Corte",
        "altura_cabeca_mm": "Altura Cabeça",
        "diametro_cabeca_mm": "Diâmetro Cabeça",
        "comprimento_rosca_mm": "Comprimento Rosca",
    })

    warnings = []

    production_order = pd.DataFrame(data, columns=["Produto", "Descrição", "Qtd."])
    production_order["Produto"] = production_order["Produto"].astype(str).str.strip()
    pinos = production_order[
        production_order['Descrição'].str.contains('PINO DE CENTRO', case=False, na=False)
    ].copy()
    if pinos.empty:
        return None, None, warnings

    pinos = pinos.merge(
        reference[[
            "Produto", "Bitola", "Cabeça", "Corte", "status",
            "Altura Cabeça", "Diâmetro Cabeça", "Comprimento Rosca",
        ]],
        on="Produto",
        how="left",
    )

    not_in_reference = pinos.loc[pinos["status"].isna(), "Produto"].unique()
    if len(not_in_reference):
        print(f"[AVISO] Códigos de Pino de Centro sem referência em {reference_path.name}: {', '.join(not_in_reference)}")
        for code in not_in_reference:
            warnings.append(f"Código {code} sem referência — item não incluído nesta OP.")

    pendentes = pinos.loc[pinos["status"] == "pendente", "Produto"].unique()
    if len(pendentes):
        print(f"[AVISO] Códigos de Pino de Centro pendentes de confirmação em {reference_path.name}: {', '.join(pendentes)}")
        for code in pendentes:
            warnings.append(f"Código {code} pendente de confirmação na base — item não incluído nesta OP.")

    pinos = pinos.dropna(subset=["Bitola", "Cabeça", "Corte"])
    if pinos.empty:
        return None, None, warnings

    pinos["Corte"] = pinos["Corte"].round().astype(int)
    diameters = _load_pino_centro_diameters(reference_path.parent / PINO_CENTRO_DIAMETERS_FILE, warnings)
    pinos["Diâmetro Corpo"] = pinos["Bitola"].apply(lambda b: _corpo_rosca_range(diameters, b, "corpo"))
    pinos["Diâmetro Rosca"] = pinos["Bitola"].apply(lambda b: _corpo_rosca_range(diameters, b, "rosca"))

    output_columns = [
        "Produto", "Descrição", "Qtd.", "Corte", "Bitola", "Cabeça",
        "Altura Cabeça", "Diâmetro Cabeça", "Diâmetro Corpo", "Diâmetro Rosca", "Comprimento Rosca",
    ]
    pinos = pinos[output_columns]
    pinos = pinos.assign(Produzido="")
    pinos = pinos.sort_values(by="Corte", ascending=False)

    total_planned = int(pinos["Qtd."].sum())
    return pinos, total_planned, warnings


PINO_CENTRO_CONFIG = FamilyConfig(
    key="pino_centro",
    label="PINO DE CENTRO",
    match_keywords=["PINO"],
    reference_file="pino_de_centro_para_producao.csv",
    process_fn=process_pino_centro,
    columns=[
        ("PROD.", "Produto", "cell", None),
        ("DESCRIÇÃO", "Descrição", "cell", None),
        ("ALT. CABEÇA", "Altura Cabeça", "center", _mm_format),
        ("DIÂM. CABEÇA", "Diâmetro Cabeça", "center", _mm_format),
        ("DIÂM. CORPO", "Diâmetro Corpo", "center", None),
        ("DIÂM. ROSCA", "Diâmetro Rosca", "center", None),
        ("COMP. ROSCA", "Comprimento Rosca", "center", _mm_format),
        ("QTD.", "Qtd.", "center", None),
        ("CORTE", "Corte", "center", None),
        ("PRODUZ.", "Produzido", "center", None),
    ],
    group_by=["Bitola", "Cabeça"],
    group_label=lambda k: f"{k[0]} {k[1]}",
    table_col_widths=[65, 155, 65, 65, 95, 95, 65, 45, 50, 50],
    landscape=True,
    operations={
        "producao": ["Corte", "Torneamento", "Laminação", "Enegrecimento"],
        "conferencia": ["Corte", "Torneamento", "Laminação", "Enegrecimento"],
    },
    copies={
        "producao": "CORTE - TORNEAMENTO - LAMINAÇÃO - ENEGRECIMENTO",
        "conferencia": "CONFERÊNCIA",
    },
    output_prefix="OP Pino de Centro",
    output_dir_name="OPs de Pinos de Centro",
    top_note="ATENÇÃO: rosca laminada — manter o diâmetro o mais próximo possível do limite SUPERIOR da faixa indicada em DIÂM. ROSCA, evitando o limite inferior.",
)


# ---------------------------------------------------------------------------
# PINO BALANÇA (new) — looked up by product code, not by parsing the
# description. Pino Balança descriptions are too inconsistent (brand tokens,
# optional units, "(2 CAVA)"/"CEMENTADO" suffixes in varying positions) to
# regex-parse reliably at runtime. Dimensions and cut length instead come from
# Base de dados/cortes_pino_balanca.csv, keyed on the product code ("Produto"),
# which is already extracted reliably by op_common.extract_data.
# ---------------------------------------------------------------------------


def _bitola_format(v):
    if pd.isna(v):
        return ""
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _diametro_corpo_format(v):
    return "PENDENTE" if pd.isna(v) else f"{v:.1f}".replace(".", ",")


# "Bitola" is just whatever number the ERP's own description text uses (e.g. "50 MM") —
# it is NOT the real turned diameter. The real one comes from
# diametro_corpo_pino_balanca.csv, confirmed by hand per bitola — deliberately NOT a
# fixed offset formula (e.g. "nominal - 0.2mm"): some bitolas carry a machining
# allowance and some don't, so a new bitola must be confirmed individually rather
# than assumed to follow the others.
def _load_pino_balanca_diameters(path, warnings):
    """Nominal Bitola (float, 1 decimal) -> real turned body diameter in mm."""
    table = _read_bitola_table(path, warnings, "coluna DIÂM. CORPO")
    if table is None:
        return {}
    return {
        round(float(b), 1): float(d)
        for b, d in zip(table["Bitola"], table["Diâmetro Corpo"])
    }


def process_pino_balanca(data, excel_path):
    reference = pd.read_csv(excel_path, encoding="utf-8-sig", dtype={"Produto": str})
    reference["Produto"] = reference["Produto"].astype(str).str.strip()

    warnings = []

    production_order = pd.DataFrame(data, columns=["Produto", "Descrição", "Qtd."])
    production_order["Produto"] = production_order["Produto"].astype(str).str.strip()
    pinos = production_order[
        production_order['Descrição'].str.contains('PINO BALAN', case=False, na=False)
    ].copy()
    if pinos.empty:
        return None, None, warnings

    pinos = pinos.merge(
        reference[["Produto", "Bitola", "Comprimento", "Corte", "Processos"]],
        on="Produto",
        how="left",
    )

    missing = pinos.loc[pinos["Corte"].isna(), "Produto"].unique()
    if len(missing):
        print(f"[AVISO] Códigos de Pino Balança sem referência em {excel_path.name}: {', '.join(missing)}")
        for code in missing:
            warnings.append(f"Código {code} sem referência — item não incluído nesta OP.")

    pinos = pinos.dropna(subset=["Bitola", "Comprimento", "Corte"])
    if pinos.empty:
        return None, None, warnings

    diameters = _load_pino_balanca_diameters(excel_path.parent / PINO_BALANCA_DIAMETER_FILE, warnings)
    pinos["Diâmetro Corpo"] = pinos["Bitola"].round(1).map(diameters)
    sem_diametro = pinos.loc[pinos["Diâmetro Corpo"].isna(), "Bitola"].unique()
    if len(sem_diametro):
        bitolas_str = ", ".join(_bitola_format(b) for b in sem_diametro)
        print(f"[AVISO] Bitolas de Pino Balança sem diâmetro real de corpo confirmado: {bitolas_str} mm")
        for b in sem_diametro:
            warnings.append(f"Bitola {_bitola_format(b)} mm sem diâmetro real de corpo confirmado — confira antes de tornear.")

    output_columns = ["Produto", "Descrição", "Qtd.", "Corte", "Diâmetro Corpo", "Bitola", "Comprimento", "Processos"]
    pinos = pinos[output_columns]
    pinos = pinos.assign(Produzido="")
    pinos = pinos.sort_values(by="Corte", ascending=False)

    total_planned = int(pinos["Qtd."].sum())
    return pinos, total_planned, warnings


# Unlike GRAMPO/PINO DE CENTRO, machining processes for Pino Balança aren't
# uniform across an order — they depend on per-code features (2 CAVA needs
# fresamento de rasgo, C/MANCAL needs solda, CEMENTADO needs cementação, etc).
# So there's no shared top-of-page checklist here: each item's process list
# comes from the "Processos" column in cortes_pino_balanca.csv (a first-draft
# guess based on description keywords, flagged "(REVISAR)" where unclear —
# confirm/correct by hand in the CSV) and is rendered per-row via
# item_detail_column instead.
PINO_BALANCA_CONFIG = FamilyConfig(
    key="pino_balanca",
    label="PINO BALANÇA",
    match_keywords=["PINO BALAN"],
    reference_file="cortes_pino_balanca.csv",
    process_fn=process_pino_balanca,
    columns=[
        ("PROD.", "Produto", "cell", None),
        ("DESCRIÇÃO", "Descrição", "cell", None),
        ("QTD.", "Qtd.", "center", None),
        ("CORTE", "Corte", "center", None),
        ("DIÂM. CORPO", "Diâmetro Corpo", "center", _diametro_corpo_format),
        ("PRODUZ.", "Produzido", "center", None),
    ],
    group_by=["Bitola"],
    group_label=lambda k: f"PINO BALANÇA {_bitola_format(k[0])} MM (NOMINAL)",
    table_col_widths=[50, 220, 40, 45, 45, 50],
    operations={},
    copies={
        "producao": "PRODUÇÃO",
    },
    output_prefix="OP Pino Balança",
    output_dir_name="OPs de Pinos Balança",
    item_detail_column="Processos",
    center_rows=True,
    consolidate_orders=True,
    op_counter_file="proximo_numero_op_pino_balanca.txt",
    pedido_history_file="pedidos_processados_pino_balanca.txt",
)


FAMILY_CONFIGS = [GRAMPO_CONFIG, PINO_CENTRO_CONFIG, PINO_BALANCA_CONFIG]
