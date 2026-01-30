# version 3.0 - stable

import sys
import pdfplumber
import pandas as pd
import re
import logging
from pathlib import Path
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

def round_to_5(x):
    return x - (x % 5)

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

    # Cabe tudo em uma linha
    if total <= min_cols:
        return [operations], min_cols

    # Precisa de duas linhas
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
        )
    }

def build_op_header(client_name: str, order: str, copie_name: str, header_style: ParagraphStyle, col_Widths: list):
 
    copie_style = ParagraphStyle(name="CopieStyle", parent=header_style, fontName="Helvetica-Bold", fontSize=9, alignment=1)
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
            Paragraph(f"VIA: {copie_name}", copie_style),
            "", "", "", ""
        ]
    ]

    header_table = Table(header_data, colWidths=col_Widths)
    header_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        # COPIE is a whole line
        ('SPAN', (0, 1), (-1, 1)),
        ('ALIGN', (0, 1), (-1, 1), 'CENTER'),
    ]))

    return header_table

def build_operations_table(operations, styles):
    elements = []

    rows, cols = split_operations(operations, min_cols=3)

    table_data = []

    for row in rows:
        padded = row + [""] * (cols - len(row))
        row_cells = []

        for op in padded:
            if op:
                cell = Table(
                    [[
                        draw_checkbox(8),
                        Paragraph(op, styles["cell"])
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

        table_data.append(row_cells)

    col_widths = [450 / cols] * cols

    table = Table(table_data, colWidths=col_widths)
    table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))

    elements.append(table)
    elements.append(Spacer(1, 4 * mm))

    return elements

def build_items_tables(u_bolts, styles, table_col_widths):
    elements = []

    grouped = u_bolts.groupby(['Gauge', 'Width', 'Mod'])

    for (gauge, width, mod), group in grouped:
        group_header = [[
            Paragraph(
                f"{gauge} X {width} X {mod}",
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

        table_data = [[
            Paragraph("PROD.", styles["group"]),
            Paragraph("MAT.", styles["group"]),
            Paragraph("DESCRIÇÃO", styles["group"]),
            Paragraph("QTD.", styles["group"]),
            Paragraph("CORTE", styles["group"]),
            Paragraph("PRODUZ.", styles["group"]),
        ]]

        for _, row in group[["Product", "Mat", "Description", "Qty", "Cut Size", "Produced"]].iterrows():
            table_data.append([
                Paragraph(str(row["Product"]), styles["cell"]),
                Paragraph(str(row["Mat"]), styles["center"]),
                Paragraph(str(row["Description"]), styles["cell"]),
                Paragraph(str(int(row["Qty"])), styles["center"]),
                Paragraph(str(int(row["Cut Size"])), styles["center"]),
                Paragraph("", styles["center"]),
            ])

        group_table = Table(table_data, colWidths=table_col_widths)
        group_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('ALIGN', (1, 1), (1, -1), 'CENTER'),
            ('ALIGN', (3, 1), (3, -1), 'CENTER'),
            ('ALIGN', (4, 1), (4, -1), 'CENTER'),
            ('ALIGN', (5, 1), (5, -1), 'CENTER'),
        ]))

        elements.extend([
            group_header_table,
            group_table,
            Spacer(1, 6 * mm)
        ])

    return elements

def build_conference_summary(total_planned, styles, col_widths):
    table_data = [[
        Paragraph(f"<b>Planejado:</b> {total_planned}", styles["cell"]),
        Paragraph("<b>Produced:</b> ____________", styles["cell"]),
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

def parse_description(desc):
    pattern = r'(M\s?\d+|\d+/\d+"?)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)(?:\s+([A-Z]+))?(.*)'

    # Default return (always 4 values)
    empty = (None, None, None, None)

    if pd.isna(desc) or not isinstance(desc, str) or not desc.strip():
        logging.warning(f"Empty or invalid description: {desc!r}")
        return empty

    match = re.search(pattern, desc, re.IGNORECASE)
    if not match:
        logging.warning(f"Failed to parse description: {desc}")
        return empty

    try:
        gauge = match.group(1).strip()
        width = match.group(2).strip()
        length = match.group(3).strip()
        mod = (match.group(4) or "").strip().upper()
        rest = match.group(5) or ""

        # UNC normalization
        if "UNC" in rest.upper() or "UNC" in mod:
            if "UNC" not in mod:
                mod = f"{mod} UNC".strip()
            if not gauge.endswith("UNC"):
                gauge = f"{gauge} UNC"

        return gauge, width, length, mod

    except Exception as e:
        logging.error(f"Exception parsing description [{desc}]: {e}")
        return empty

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

packing_list_reg = r'^\d+\s+\d+\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'
order_print_reg = r'^\d+\s+(\d+)\s+(GRAMPO.*?)\s+PC\s+(\d{1,3}(?:,\d{1,4})?)(?:\s+.*)?$'

materials  = {
    "M 30": "?", "M 27": "?", "M 24": "?", "7/8\"": "?", "M 22": "?",
    "M 20": "?", "3/4\"": "?", "M 18": "?", "5/8\"": "?", "5/8\" UNC": "?", "9/16\"": "?",
    "1/2\"": "?"
}

operations_ubolt = {
    "preparacao": [
        "Corte",
        "Chanfro",
        "Laminação"
    ],
    "dobra": [
        "Amassamento (Mod A)",
        "Dobra",
        "Marcação / Enegrecimento"
    ],
    "conferencia": [
        "Corte",
        "Chanfro",
        "Laminação",
        "Amassamento (Mod A)",
        "Dobra",
        "Marcação / Enegrecimento"
    ]
}

COPIES = {
    "preparacao": "CORTE - CHANFRO - LAMINAÇÃO",
    "dobra": "AMASSADO - DOBRA - MARCAÇÃO",
    "conferencia": "CONFERÊNCIA"
}

if getattr(sys, 'frozen', False):
    # Running as a bundled executable
    base_path = Path(sys._MEIPASS)
    script_dir = Path(sys.executable).parent
else:
    # Running as a script
    base_path = Path(__file__).parent
    script_dir = Path(__file__).parent

pdf_files = list(script_dir.glob("*.pdf"))
excel_path = base_path / "cortes_grampo.xlsx"
if not pdf_files:
    raise FileNotFoundError("No PDF file found in the application folder.")

output_dir = script_dir / "OPs de Grampos"
output_dir.mkdir(exist_ok=True)

for input_file in pdf_files:
    packing_list = input_file.stem

    with pdfplumber.open(input_file) as pdf:
        all_text = ""
        lines_by_page = []
        for page_num, page in enumerate(pdf.pages, 1):
            page_text = page.extract_text()
            if page_text:
                page_lines = page_text.split('\n')
                lines_by_page.append((page_num, page_lines))
                all_text += page_text + "\n"

    lines = all_text.split('\n')

    client_name = None
    order = None
    order_values = set()

    for line in lines:
        if match := re.search(r'Cliente:\s*(.+?)(?:\s*\(\d+\)|$)', line):
            client_name = match.group(1).strip()
        if match := re.search(r'(?i)pedido\s*nº:\s*(\d+)\s*data:', line, re.IGNORECASE):
            order = match.group(1)
        elif match := re.search(packing_list_reg, line):
            order_values.add(line.split()[0])
        elif match := re.search(order_print_reg, line):
            order_values.add(line.split()[0])

    if not order:
        order = list(order_values)[0] if order_values else "Unknown"

    data = []
    for page_num, page_lines in lines_by_page:
        for line in page_lines:
            if match := re.search(packing_list_reg, line):
                product = match.group(1)
                description = match.group(2).strip()
                quantity = match.group(3).replace(',', '.')
                data.append([product, description, float(quantity)])
            elif match := re.search(order_print_reg, line):
                product = match.group(1)
                description = match.group(2).strip()
                quantity = match.group(3).replace(',', '.')
                data.append([product, description, float(quantity)])

    print(f"Gerando OP {order} - Cliente: {client_name}")
    production_order = pd.DataFrame(data, columns=["Product", "Description", "Qty"])

    cut_sizes = pd.read_excel(excel_path)
    cut_sizes[["Gauge", "Width", "Base", "Mod"]] = cut_sizes['Grampo'].str.split('x', expand=True)
    cut_sizes.drop(columns='Grampo', inplace=True)
    cut_sizes['mm'] = cut_sizes['mm'].astype(int)
    cut_sizes['Width'] = cut_sizes['Width'].astype(str).str.strip()
    cut_sizes['Gauge'] = cut_sizes['Gauge'].str.strip()
    cut_sizes['Mod'] = cut_sizes['Mod'].str.strip().str.upper()
    cols = [col for col in cut_sizes.columns if col != 'mm'] + ['mm']
    cut_sizes = cut_sizes[cols]

    u_bolts = production_order[production_order['Description'].str.contains('GRAMPO', case=False, na=False)].copy()
    parsed = u_bolts['Description'].apply(parse_description)
    print(type(parsed))
    print(parsed)
    parsed = pd.DataFrame(parsed.tolist(), columns=["Gauge", "Width", "Lenght", "Mod"])
    u_bolts = pd.concat([u_bolts, parsed], axis=1)

    bad_rows = u_bolts[u_bolts["Gauge"].isna()]

    if not bad_rows.empty:
        logging.warning("Dropping %d rows due to unparsed descriptions:\n%s", len(bad_rows), bad_rows["Description"].to_string(index=False))
        u_bolts = u_bolts.dropna(subset=["Gauge", "Width", "Lenght", "Mod"])

    u_bolts['Mat'] = u_bolts['Gauge'].map(materials)
    missing_mat = u_bolts[u_bolts["Mat"].isna()]
    if not missing_mat.empty:
        logging.warning("Material not found for %d items:\n%s", len(missing_mat), missing_mat["Gauge"].unique())
    u_bolts = u_bolts.merge(cut_sizes[["Gauge", "Width", "Base", "Mod", "mm"]], on=["Gauge", "Width", "Mod"], how="left")
    print(u_bolts.head())
    u_bolts["Lenght"] = pd.to_numeric(u_bolts["Lenght"], errors="coerce")
    u_bolts["Base"] = pd.to_numeric(u_bolts["Base"], errors="coerce")
    u_bolts = u_bolts.dropna(subset=['mm', 'Base', 'Lenght'])
    u_bolts["Cut Size"] = u_bolts["mm"] + 2 * (u_bolts["Lenght"] - u_bolts["Base"])
    u_bolts["Cut Size"] = u_bolts["Cut Size"].apply(round_to_5)

    output_columns = ["Product", "Mat", "Description", "Qty", "Cut Size", "Gauge", "Width", "Mod"]
    u_bolts = u_bolts[output_columns]
    u_bolts = u_bolts.assign(Produced="")
    u_bolts = u_bolts.sort_values(by="Cut Size", ascending=False)
    total_planned = int(u_bolts["Qty"].sum())

    styles = build_styles()

    header_col_widths = [60, 50, 220, 60, 60]  # sum = 450
    table_col_widths = [60, 50, 200, 45, 45, 50] # Sum must be 450
    conference_col_widths = [150, 150, 150]

    elements = []
    for copie_key, copie_name in COPIES.items():

        # Header
        elements.append(build_op_header(client_name, order, copie_name, styles["header"], header_col_widths))
        
        # Copies
        elements.extend(build_operations_table(operations_ubolt[copie_key],styles))

        # Table
        elements.extend(build_items_tables(u_bolts, styles, table_col_widths))
        if copie_key == "conferencia":
            elements.extend(build_conference_summary(total_planned, styles, conference_col_widths))
        
        elements.append(PageBreak())


    safe_client_name = clean_client_name(client_name or "Unknown")
    output_pdf_path = output_dir / f"OP Grampo - {order} - {safe_client_name}.pdf"
    pdf = SimpleDocTemplate(str(output_pdf_path), pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    pdf.build(elements)
    print(f"Data saved to {output_pdf_path}")