# Shared, family-agnostic building blocks for OP (production order) generation.
# Moved out of extractor_full_grampos_v3.2.py / extractor_pino_centro.py, which had
# byte-identical copies of everything in this file.

import re
from datetime import datetime

import pandas as pd
import pdfplumber
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

# HEADERS (MUST SUM 450) — portrait A4 content width
HEADER_COL_WIDTHS = [60, 50, 220, 60, 60]
CONFERENCE_COL_WIDTHS = [150, 150, 150]
# Same header, proportionally widened for landscape A4 (MUST SUM 750)
LANDSCAPE_HEADER_COL_WIDTHS = [100, 80, 370, 100, 100]
LANDSCAPE_CONFERENCE_COL_WIDTHS = [250, 250, 250]


def round_to_5(x):
    return x - (x % 5)


def clean_client_name(name):
    # Remove anything in parentheses
    name = re.sub(r'\s*\(.*?\)', '', name)
    # Remove "Cód.:" and following numbers
    name = re.sub(r'Cód\.:?\s*\d+', '', name, flags=re.IGNORECASE)
    # Remove forbidden filename characters and punctuation (commas, dots)
    name = re.sub(r'[\\/*?:"<>|,\.]', '', name)
    # Remove extra spaces
    name = name.strip()
    return name


_QTY = r'(\d{1,3}(?:,\d{1,4})?)'
_MONEY_OR_WEIGHT = r'\d[\d.]*,\d+'
# Any line shaped like an item row in either layout: "<item> <8-digit code> ..."
# (order estimate) or "<pedido> <seq> <8-digit code> ..." (packing list).
_ITEM_LIKE_RE = re.compile(r'^\d+\s+(?:\d+\s+)?\d{8}\s')


def _item_regexes(family_keywords):
    """Line-item regexes, in the order they're tried.

    Order-estimate rows end in four numeric columns (Quantidade, Pr.Unitário,
    Peso em Kg, Vlr. Total), and the primary regex anchors on those instead of
    on the unit column: pdfplumber sometimes interleaves the unit ("PC") into
    the end of a long description ("CEMENTAPDCO", "SUSPPCENSYS",
    "CEMENTADOPC"), and some items use "UN" instead of "PC" — both used to make
    the row silently disappear. The description may therefore carry those
    stray letters; the product code and quantity are unaffected. The original
    "... PC <qty>" regex stays as a fallback for rows without the trailing
    columns.
    """
    keyword_alt = "|".join(re.escape(k) for k in family_keywords)
    packing_list = re.compile(rf'^\d+\s+\d+\s+(\d+)\s+(.*?)\s+{_QTY}$')
    order_estimate = re.compile(
        rf'^\d+\s+(\d+)\s+((?:{keyword_alt}).*?)(?:\s+(?:PC|UN))?\s+{_QTY}'
        rf'\s+{_MONEY_OR_WEIGHT}\s+{_MONEY_OR_WEIGHT}\s+{_MONEY_OR_WEIGHT}\s*$'
    )
    order_estimate_legacy = re.compile(rf'^\d+\s+(\d+)\s+((?:{keyword_alt}).*?)\s+PC\s+{_QTY}(?:\s+.*)?$')
    return [packing_list, order_estimate, order_estimate_legacy]


def _match_item(line, regexes):
    for regex in regexes:
        if match := regex.search(line):
            return match
    return None


def extract_data(pdf_path, family_keywords):
    """Returns (client_name, order, data, unrecognized).

    `unrecognized` lists lines that look like an item row and mention a
    family keyword but matched no item regex — reported instead of silently
    dropped, since they're most likely a new layout/garbling variant.
    """
    client_name = None
    order = None
    order_values = set()
    data = []
    unrecognized = []
    regexes = _item_regexes(family_keywords)
    keyword_re = re.compile("|".join(re.escape(k) for k in family_keywords))

    with pdfplumber.open(pdf_path) as pdf:
        all_text = ""
        lines_by_page = []
        for page_num, page in enumerate(pdf.pages, 1):
            page_text = page.extract_text()
            if page_text:
                page_lines = page_text.split('\n')
                lines_by_page.append((page_num, page_lines))
                all_text += page_text + "\n"

    lines = all_text.split('\n')

    for line in lines:
        if match := re.search(r'Cliente:\s*(.+?)(?:\s*\(\d+\)|$)', line):
            client_name = match.group(1).strip()
        if match := re.search(r'(?i)pedido\s*nº:\s*(\d+)\s*data:', line, re.IGNORECASE):
            order = match.group(1)
        elif _match_item(line, regexes):
            order_values.add(line.split()[0])

    if not order:
        order = list(order_values)[0] if order_values else "Unknown"

    for page_num, page_lines in lines_by_page:
        for line in page_lines:
            if match := _match_item(line, regexes):
                product = match.group(1)
                description = match.group(2).strip()
                quantity = match.group(3).replace(',', '.')
                data.append([product, description, float(quantity)])
            elif _ITEM_LIKE_RE.match(line) and keyword_re.search(line):
                unrecognized.append(line.strip())

    return client_name, order, data, unrecognized


def draw_checkbox(size=8):
    return Table(
        [[""]],
        colWidths=[size],
        rowHeights=[size],
        style=TableStyle([
            ('GRID', (0, 0), (-1, -1), 0.75, colors.black),
        ])
    )


def split_operations(operations, min_cols=3):
    total = len(operations)

    # If it fits in a line
    if total <= min_cols:
        return [operations], min_cols

    # Needs two lines
    cols = max(min_cols, (total + 1) // 2)
    row1 = operations[:cols]
    row2 = operations[cols:]

    return [row1, row2], cols


def build_styles():
    styles = getSampleStyleSheet()

    return {
        "header": ParagraphStyle(
            name="Header",
            parent=styles["Normal"],
            fontSize=8,
            leading=12,
            fontName="Helvetica-Bold"
        ),
        "group": ParagraphStyle(
            name="Group",
            parent=styles["Normal"],
            fontSize=8,
            leading=12,
            fontName="Helvetica-Bold"
        ),
        "cell": ParagraphStyle(
            name="Cell",
            parent=styles["Normal"],
            fontSize=8,
            leading=12
        ),
        "center": ParagraphStyle(
            name="Center",
            parent=styles["Normal"],
            fontSize=8,
            leading=12,
            alignment=1
        ),
        "detail": ParagraphStyle(
            name="Detail",
            parent=styles["Normal"],
            fontSize=7,
            leading=9
        )
    }


def build_op_header(client_name: str, order: str, copy_name: str, header_style: ParagraphStyle, col_widhts: list):

    via_style = ParagraphStyle(name="ViaStyle", parent=header_style, fontName="Helvetica-Bold", fontSize=9, alignment=1)
    current_date = datetime.now().strftime("%d/%m/%y")

    header_data = [
        [
            Paragraph(current_date, header_style),
            Paragraph("Cliente:", header_style),
            Paragraph(client_name or "Unknown", header_style),
            Paragraph("OP/Pedido:", header_style),
            Paragraph(order or "Unknown", header_style),
        ],
        [
            Paragraph(f"VIA: {copy_name}", via_style),
            "", "", "", ""
        ]
    ]

    header_table = Table(header_data, colWidths=col_widhts)
    header_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        # VIA is a whole line
        ('SPAN', (0, 1), (-1, 1)),
        ('ALIGN', (0, 1), (-1, 1), 'CENTER'),
    ]))

    return header_table


def build_checklist_row(items, styles, total_width, cols=None, grid=False):
    """A single row of checkbox+label cells, evenly spaced across total_width.

    Shared by the top-of-page operations checklist and the per-item process
    checklist (Pino Balança's item_detail_column) — same visual language,
    different context.
    """
    cols = cols or len(items)
    padded = list(items) + [""] * (cols - len(items))
    row_cells = []

    for item in padded:
        if item:
            cell = Table(
                [[
                    draw_checkbox(8),
                    Paragraph(item, styles["cell"])
                ]],
                colWidths=[14, None],
                style=TableStyle([
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('LEFTPADDING', (0, 0), (-1, -1), 4),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                    ('TOPPADDING', (0, 0), (-1, -1), 2),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                ])
            )
            row_cells.append(cell)
        else:
            row_cells.append("")

    col_widths = [total_width / cols] * cols

    style_cmds = [('VALIGN', (0, 0), (-1, -1), 'MIDDLE')]
    if grid:
        style_cmds.append(('GRID', (0, 0), (-1, -1), 0.5, colors.black))

    table = Table([row_cells], colWidths=col_widths)
    table.setStyle(TableStyle(style_cmds))
    return table


def build_note_box(note, styles, total_width):
    """Fixed instructional note at the top of an OP (e.g. a tolerance
    reminder) — unlike build_warnings_section, this always shows when the
    family sets FamilyConfig.top_note, regardless of whether anything went
    wrong this run.
    """
    note_style = ParagraphStyle(
        name="Note",
        parent=styles["cell"],
        fontName="Helvetica-Bold",
    )
    table = Table([[Paragraph(note, note_style)]], colWidths=[total_width])
    table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    return [table, Spacer(1, 3 * mm)]


def build_operations_table(operations, styles, total_width=450, min_cols=3):
    elements = []

    rows, cols = split_operations(operations, min_cols=min_cols)

    for row in rows:
        elements.append(build_checklist_row(row, styles, total_width, cols=cols, grid=True))

    elements.append(Spacer(1, 4 * mm))

    return elements


_NUMBERED_ITEM_RE = re.compile(r'^\d+\.\s')


def _split_numbered_list(text, sep=", "):
    """Splits a "1. Foo, 2. Bar" string into ["1. Foo", "2. Bar"] for
    checklist rendering — returns None if it doesn't look like a numbered
    list (e.g. a free-text PENDENTE note), so callers can fall back to
    plain text instead of garbling it.
    """
    parts = [p.strip() for p in text.split(sep)]
    if parts and all(_NUMBERED_ITEM_RE.match(p) for p in parts):
        return parts
    return None


def _default_format(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def build_items_tables(items_df, styles, table_col_widths, columns, group_by, group_label, item_detail_column=None, row_valign="TOP"):
    """Generic, family-agnostic item table builder.

    columns: ordered list of (header_label, df_column_name, align, formatter)
        align is "cell" or "center"; formatter is an optional callable(value) -> str,
        defaults to _default_format when None.
    group_by: list of column names to group rows under a section header.
    group_label: callable(key_tuple) -> str, formats the section header text.
    item_detail_column: optional df column name; when given and non-empty for a row,
        an extra full-width row is inserted below that item (e.g. a per-item process
        list for families where operations aren't uniform across the whole order,
        unlike the shared top-of-page checklist). Rendered as its own checkbox
        checklist when the text looks like a "1. Foo, 2. Bar" numbered list;
        otherwise falls back to plain text (e.g. a free-text PENDENTE note).
    row_valign: vertical alignment for every cell in the item table ("TOP" or
        "MIDDLE") — MIDDLE reads better once a taller checklist detail row sits
        under a single-line item row.
    """
    elements = []

    grouped = items_df.groupby(group_by)

    for key, group in grouped:
        key_tuple = key if isinstance(key, tuple) else (key,)
        header_text = group_label(key_tuple)

        group_header = [[
            Paragraph(
                header_text,
                ParagraphStyle(
                    name='GroupCenter',
                    parent=styles["group"],
                    alignment=1
                )
            )
        ]]
        group_header_table = Table(
            group_header,
            colWidths=[sum(table_col_widths)]
        )
        group_header_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ]))

        table_data = [[Paragraph(label, styles["group"]) for label, _, _, _ in columns]]
        detail_row_indices = []

        for _, row in group.iterrows():
            cells = []
            for _, col, align, formatter in columns:
                fmt = formatter or _default_format
                cells.append(Paragraph(fmt(row[col]), styles[align]))
            table_data.append(cells)

            if item_detail_column:
                detail_value = row.get(item_detail_column)
                if pd.notna(detail_value) and str(detail_value).strip():
                    detail_row_indices.append(len(table_data))
                    items = _split_numbered_list(str(detail_value))
                    if items:
                        detail_content = build_checklist_row(items, styles, sum(table_col_widths), cols=len(items))
                    else:
                        detail_content = Paragraph(f"Processos: {detail_value}", styles["detail"])
                    detail_cells = [detail_content] + [""] * (len(columns) - 1)
                    table_data.append(detail_cells) #type: ignore

        group_table = Table(table_data, colWidths=table_col_widths)
        table_style = [
            ('VALIGN', (0, 0), (-1, -1), row_valign),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ]
        for idx, (_, _, align, _) in enumerate(columns):
            if align == "center":
                table_style.append(('ALIGN', (idx, 1), (idx, -1), 'CENTER'))
        for r in detail_row_indices:
            table_style.append(('SPAN', (0, r), (-1, r)))
            # Deliberate breathing room around the detail row — with short
            # checklist labels there's no more text wrap forcing extra height,
            # so this padding is what gives it visual separation instead.
            table_style.append(('TOPPADDING', (0, r), (-1, r), 6))
            table_style.append(('BOTTOMPADDING', (0, r), (-1, r), 8))
        group_table.setStyle(TableStyle(table_style))

        elements.extend([
            group_header_table,
            group_table,
            Spacer(1, 6 * mm)
        ])

    return elements


CONSOLIDATED_HEADER_COL_WIDTHS = [55, 70, 325]
ORDER_REPORT_ITEM_COL_WIDTHS = [70, 300, 80]


def load_pedido_history(history_path):
    """{Pedido: OP number} for every Pedido already folded into a past
    consolidated OP — the OP number lets a lost/deleted OP PDF be regenerated
    under its original number instead of a fresh one.
    """
    if not history_path.exists():
        return {}
    history = {}
    for line in history_path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        order, _, op_number = line.partition(",")
        if op_number:
            history[order] = op_number
    return history


def save_pedido_history(history_path, orders, op_number):
    history = load_pedido_history(history_path)
    history.update({str(order): str(op_number) for order in orders})
    lines = [f"{order},{number}" for order, number in sorted(history.items())]
    history_path.write_text("\n".join(lines) + "\n")


def peek_next_op_number(counter_path):
    """Reads the next OP number without consuming it.

    Doesn't touch the file — call advance_op_counter after the OP has
    actually been generated successfully, so a crash mid-generation (e.g. the
    output PDF being open elsewhere) doesn't burn a number that never
    produced a real OP. Starts at 1 if the counter file doesn't exist yet.
    """
    if counter_path.exists():
        return int(counter_path.read_text().strip() or "1")
    return 1


def advance_op_counter(counter_path, used_number):
    """Persists that `used_number` was consumed; next peek returns used_number + 1."""
    counter_path.write_text(str(int(used_number) + 1))


def build_consolidated_op_header(orders: list, op_number, copy_name: str, header_style: ParagraphStyle, col_widths: list):
    via_style = ParagraphStyle(name="ViaStyle", parent=header_style, fontName="Helvetica-Bold", fontSize=9, alignment=1)
    current_date = datetime.now().strftime("%d/%m/%y")
    orders_text = ", ".join(orders) if orders else "Nenhum"

    header_data = [
        [
            Paragraph(current_date, header_style),
            Paragraph(f"OP Nº: {op_number}", header_style),
            Paragraph(f"Pedidos: {orders_text}", header_style),
        ],
        [
            Paragraph(f"VIA: {copy_name}", via_style),
            "", ""
        ]
    ]

    header_table = Table(header_data, colWidths=col_widths)
    header_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('SPAN', (0, 1), (-1, 1)),
        ('ALIGN', (0, 1), (-1, 1), 'CENTER'),
    ]))

    return header_table


def consolidate_items(items_with_source, qty_column="Qtd.", description_column="Descrição"):
    """Sums qty_column across pedidos for otherwise-identical item rows.

    items_with_source must already carry the extra "Pedido"/"Cliente" columns
    (see extractor_ops.py's consolidated flow); every other column except
    description_column is treated as part of the item's identity and used as
    the group-by key. The description is left out of the key because the same
    product code can arrive with slightly different text from different PDFs
    (e.g. stray unit letters pdfplumber interleaves into a long description —
    see _item_regexes), which would otherwise split one item into two rows.
    The shortest variant is shown, since that interleaving only adds letters.
    """
    columns = [c for c in items_with_source.columns if c not in ("Pedido", "Cliente")]
    id_columns = [c for c in columns if c not in (qty_column, description_column)]
    consolidated = items_with_source.groupby(id_columns, as_index=False, dropna=False).agg(
        **{
            qty_column: (qty_column, "sum"),
            description_column: (description_column, lambda s: min(s, key=len)),
        }
    )
    return consolidated[columns].sort_values(by="Corte", ascending=False)


def generate_consolidated_pdf(orders, op_number, items_df, total_planned, output_dir, family_config, warnings=None):
    styles = build_styles()
    elements = []
    content_width = 750 if family_config.landscape else 450

    for copy_key, copy_name in family_config.copies.items():
        elements.append(build_consolidated_op_header(orders, op_number, copy_name, styles["header"], CONSOLIDATED_HEADER_COL_WIDTHS))
        if family_config.top_note:
            elements.extend(build_note_box(family_config.top_note, styles, content_width))
        operations = family_config.operations.get(copy_key)
        if operations:
            elements.extend(build_operations_table(
                operations, styles,
                total_width=content_width,
                min_cols=4 if family_config.landscape else 3,
            ))
        elements.extend(build_items_tables(
            items_df, styles, family_config.table_col_widths,
            family_config.columns, family_config.group_by, family_config.group_label,
            item_detail_column=family_config.item_detail_column,
            row_valign="MIDDLE" if family_config.center_rows else "TOP"
        ))
        elements.extend(build_conference_summary(total_planned, styles, CONFERENCE_COL_WIDTHS))
        elements.extend(build_warnings_section(warnings, styles, content_width))
        elements.append(PageBreak())

    current_date = datetime.now().strftime("%Y-%m-%d")
    output_pdf_path = output_dir / f"{family_config.output_prefix} - OP {op_number} - {current_date}.pdf"
    pagesize = landscape(A4) if family_config.landscape else A4
    pdf = SimpleDocTemplate(str(output_pdf_path), pagesize=pagesize, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    pdf.build(elements)
    return output_pdf_path


def generate_order_report(items_with_source, op_number, output_dir, family_config):
    """Pedido-by-pedido manifest for a consolidated OP, so produced pieces can
    be traced back to the orders they'll be split across. One header block
    per pedido (Cliente/Data/OP Nº) followed by that pedido's own items.
    """
    styles = build_styles()
    elements = []

    current_date = datetime.now().strftime("%d/%m/%y")
    elements.append(Paragraph(f"Relatório de Pedidos — {family_config.label} — OP Nº {op_number} — {current_date}", styles["header"]))
    elements.append(Spacer(1, 4 * mm))

    item_columns = ["Produto", "Descrição", "Qtd."]
    report_df = items_with_source.sort_values(by=["Pedido", "Produto"])

    for (pedido, cliente), group in report_df.groupby(["Pedido", "Cliente"], sort=False):
        session_header = Table(
            [[Paragraph(
                f"<b>Pedido:</b> {pedido}&nbsp;&nbsp;&nbsp;<b>Cliente:</b> {cliente}&nbsp;&nbsp;&nbsp;"
                f"<b>Data:</b> {current_date}&nbsp;&nbsp;&nbsp;<b>OP Nº:</b> {op_number}",
                styles["cell"]
            )]],
            colWidths=[sum(ORDER_REPORT_ITEM_COL_WIDTHS)]
        )
        session_header.setStyle(TableStyle([
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('BACKGROUND', (0, 0), (-1, -1), colors.whitesmoke),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))

        table_data = [[Paragraph(label, styles["group"]) for label in item_columns]]
        for _, row in group[item_columns].iterrows():
            table_data.append([
                Paragraph(str(row["Produto"]), styles["cell"]),
                Paragraph(str(row["Descrição"]), styles["cell"]),
                Paragraph(_default_format(row["Qtd."]), styles["center"]),
            ])

        item_table = Table(table_data, colWidths=ORDER_REPORT_ITEM_COL_WIDTHS)
        item_table.setStyle(TableStyle([
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))

        elements.extend([session_header, item_table, Spacer(1, 6 * mm)])

    output_pdf_path = output_dir / f"Relatório de Pedidos - {family_config.label} - OP {op_number} - {datetime.now().strftime('%Y-%m-%d')}.pdf"
    pdf = SimpleDocTemplate(str(output_pdf_path), pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    pdf.build(elements)
    return output_pdf_path


def build_conference_summary(total_planned, styles, col_widths):
    table_data = [[
        Paragraph(f"<b>Planejado:</b> {total_planned}", styles["cell"]),
        Paragraph("<b>Produzido:</b> ____________", styles["cell"]),
        Paragraph("<b>Refugado:</b> ____________", styles["cell"]),
    ]]

    table = Table(table_data, colWidths=col_widths)
    table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))

    return [Spacer(1, 6 * mm), table]


def build_warnings_section(warnings, styles, total_width):
    """"Avisos:" box at the bottom of an OP — items that got dropped (missing/
    pendente reference) or Grampo codes auto-registered this run. Empty list
    means no section at all, not an empty box.
    """
    if not warnings:
        return []

    elements = [Spacer(1, 4 * mm)]

    header = Table([[Paragraph("Avisos:", styles["header"])]], colWidths=[total_width])
    header.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('BACKGROUND', (0, 0), (-1, -1), colors.whitesmoke),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(header)

    rows = [[Paragraph(f"- {warning}", styles["cell"])] for warning in warnings]
    body = Table(rows, colWidths=[total_width])
    body.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(body)

    return elements


def generate_pdf(client_name, order, items_df, total_planned, output_dir, family_config, warnings=None):
    styles = build_styles()
    elements = []

    header_widths = LANDSCAPE_HEADER_COL_WIDTHS if family_config.landscape else HEADER_COL_WIDTHS
    conference_widths = LANDSCAPE_CONFERENCE_COL_WIDTHS if family_config.landscape else CONFERENCE_COL_WIDTHS
    content_width = 750 if family_config.landscape else 450
    min_cols = 4 if family_config.landscape else 3

    for copy_key, copy_name in family_config.copies.items():
        elements.append(build_op_header(client_name, order, copy_name, styles["header"], header_widths))
        if family_config.top_note:
            elements.extend(build_note_box(family_config.top_note, styles, content_width))
        operations = family_config.operations.get(copy_key)
        if operations:
            elements.extend(build_operations_table(operations, styles, total_width=content_width, min_cols=min_cols))
        elements.extend(build_items_tables(
            items_df, styles, family_config.table_col_widths,
            family_config.columns, family_config.group_by, family_config.group_label,
            item_detail_column=family_config.item_detail_column,
            row_valign="MIDDLE" if family_config.center_rows else "TOP"
        ))
        elements.extend(build_conference_summary(total_planned, styles, conference_widths))
        elements.extend(build_warnings_section(warnings, styles, content_width))
        elements.append(PageBreak())

    safe_client_name = clean_client_name(client_name or "Unknown")
    output_pdf_path = output_dir / f"{family_config.output_prefix} - {order} - {safe_client_name}.pdf"
    pagesize = landscape(A4) if family_config.landscape else A4
    pdf = SimpleDocTemplate(str(output_pdf_path), pagesize=pagesize, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    pdf.build(elements)
    return output_pdf_path
