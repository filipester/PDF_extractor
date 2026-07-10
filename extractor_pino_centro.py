# extractor_pinos_centro_v1.0.py

import sys
import pdfplumber
import pandas as pd
import re
from pathlib import Path
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm


def extract_data(pdf_path):
    client_name = None
    order = None
    order_values = set()
    data = []
    packing_list_regex = r'^\d+\s+\d+\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'
    order_estimate_regex = r'^\d+\s+(\d+)\s+(PINO.*?)\s+PC\s+(\d{1,3}(?:,\d{1,4})?)(?:\s+.*)?$'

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
        elif match := re.search(packing_list_regex, line):
            order_values.add(line.split()[0])
        elif match := re.search(order_estimate_regex, line):
            order_values.add(line.split()[0])

    if not order:
        order = list(order_values)[0] if order_values else "Unknown"

    for page_num, page_lines in lines_by_page:
        for line in page_lines:
            if match := re.search(packing_list_regex, line):
                product = match.group(1)
                description = match.group(2).strip()
                quantity = match.group(3).replace(',', '.')
                data.append([product, description, float(quantity)])
            elif match := re.search(order_estimate_regex, line):
                product = match.group(1)
                description = match.group(2).strip()
                quantity = match.group(3).replace(',', '.')
                data.append([product, description, float(quantity)])
   
    return client_name, order, data

def parse_pino_centro(desc):
    # Ex: PINO DE CENTRO 9/16" X 16" CB
    # Ex: PINO DE CENTRO M 12 X 4" CB
    pattern = r'PINO DE CENTRO\s+(M\s?\d+|\d+/\d+")\s*[Xx]\s*(\d+)\s*"?\s*(CEA|CLE|CA|CB|CL)\b'
    try:
        if pd.isna(desc) or not isinstance(desc, str) or not desc.strip():
            return pd.Series([None, None, None])
        match = re.search(pattern, desc, re.IGNORECASE)
        if match:
            bitola = match.group(1).strip().upper()
            comp = match.group(2).strip()
            cabeca = match.group(3).strip().upper()
            return pd.Series([bitola, comp, cabeca])
        return pd.Series([None, None, None])
    except Exception:
        return pd.Series([None, None, None])
    
def process_pinos(data, excel_path):
    cut_sizes = pd.read_excel(excel_path)
    cut_sizes['TIPO'] = cut_sizes['TIPO'].str.strip().str.upper()
    cut_sizes['COMP.'] = pd.to_numeric(cut_sizes['COMP.'], errors='coerce')

    production_order = pd.DataFrame(data, columns=["Produto", "Descrição", "Qtd."])
    pinos = production_order[
        production_order['Descrição'].str.contains('PINO DE CENTRO', case=False, na=False)
    ].copy()
    if pinos.empty:
        return None, None

    pinos[['Bitola', 'Comp.', 'Cabeça']] = pinos['Descrição'].apply(parse_pino_centro)
    pinos['Comp.'] = pd.to_numeric(pinos['Comp.'], errors='coerce')
    pinos['TIPO'] = (pinos['Bitola'] + ' ' + pinos['Cabeça']).str.upper()

    pinos = pinos.merge(
        cut_sizes[['TIPO', 'COMP.', 'COMP. TOTAL']],
        on=['TIPO', 'COMP.'],
        how='left'
    )

    pinos = pinos.dropna(subset=['COMP. TOTAL'])
    pinos['Corte'] = pinos['COMP. TOTAL'].round().astype(int)

    output_columns = ["Produto", "Descrição", "Qtd.", "Corte", "Bitola", "Comp.", "Cabeça"]
    pinos = pinos[output_columns]
    pinos = pinos.assign(Produzido="")
    pinos = pinos.sort_values(by="Corte", ascending=False)

    total_planned = int(pinos["Qtd."].sum())
    return pinos, total_planned

def generate_pdf(client_name, order, pinos, total_planned, output_dir):
    pino_operations = {
        "producao": ["Corte", "Torneamento", "Laminação", "Enegrecimento"],
        "conferencia": ["Corte", "Torneamento", "Laminação", "Enegrecimento"]
    }
    COPIES = {
        "producao": "CORTE - TORNEAMENTO - LAMINAÇÃO - ENEGRECIMENTO",
        "conferencia": "CONFERÊNCIA"
    }

    header_col_widths = [60, 50, 220, 60, 60]
    table_col_widths = [55, 195, 50, 45, 55, 50]
    conference_col_widths = [150, 150, 150]

    styles = build_styles()
    elements = []
    for copy_key, copy_name in COPIES.items():
        elements.append(build_op_header(client_name, order, copy_name, styles["header"], header_col_widths))
        elements.extend(build_operations_table(pino_operations[copy_key], styles))
        elements.extend(build_items_tables(pinos, styles, table_col_widths))
        elements.extend(build_conference_summary(total_planned, styles, conference_col_widths))
        elements.append(PageBreak())

    safe_client_name = clean_client_name(client_name or "Unknown")
    output_pdf_path = output_dir / f"OP Pino de Centro - {order} - {safe_client_name}.pdf"
    pdf = SimpleDocTemplate(str(output_pdf_path), pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    pdf.build(elements)
    return output_pdf_path

def draw_checkbox(size=8):
    return Table(
        [[""]],
        colWidths=[size],
        rowHeights=[size],
        style=TableStyle([('GRID', (0, 0), (-1, -1), 0.75, colors.black)])
    )

def split_operations(operations, min_cols=3):
    total = len(operations)
    if total <= min_cols:
        return [operations], min_cols
    cols = max(min_cols, (total + 1) // 2)
    row1 = operations[:cols]
    row2 = operations[cols:]
    return [row1, row2], cols

def build_styles():
    styles = getSampleStyleSheet()
    return {
        "header": ParagraphStyle(name="Header", parent=styles["Normal"], fontSize=8, leading=12, fontName="Helvetica-Bold"),
        "group": ParagraphStyle(name="Group", parent=styles["Normal"], fontSize=8, leading=12, fontName="Helvetica-Bold"),
        "cell": ParagraphStyle(name="Cell", parent=styles["Normal"], fontSize=8, leading=12),
        "center": ParagraphStyle(name="Center", parent=styles["Normal"], fontSize=8, leading=12, alignment=1)
    }

def build_op_header(client_name, order, copy_name, header_style, col_widhts):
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
        [Paragraph(f"VIA: {copy_name}", via_style), "", "", "", ""]
    ]

    header_table = Table(header_data, colWidths=col_widhts)
    header_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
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
                    [[draw_checkbox(8), Paragraph(op, styles["cell"])]],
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

def build_items_tables(pinos, styles, table_col_widths):
    elements = []
    grouped = pinos.groupby(['Bitola', 'Cabeça'])

    for (bitola, cabeca), group in grouped:
        group_header = [[
            Paragraph(
                f"{bitola} {cabeca}",
                ParagraphStyle(name='GroupCenter', parent=styles["group"], alignment=1)
            )
        ]]
        group_header_table = Table(group_header, colWidths=[sum(table_col_widths)])
        group_header_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ]))

        table_data = [[
            Paragraph("PROD.", styles["group"]),
            Paragraph("DESCRIÇÃO", styles["group"]),
            Paragraph("COMP.", styles["group"]),
            Paragraph("QTD.", styles["group"]),
            Paragraph("CORTE", styles["group"]),
            Paragraph("PRODUZ.", styles["group"]),
        ]]

        for _, row in group[["Produto", "Descrição", "Comp.", "Qtd.", "Corte", "Produzido"]].iterrows():
            table_data.append([
                Paragraph(str(row["Produto"]), styles["cell"]),
                Paragraph(str(row["Descrição"]), styles["cell"]),
                Paragraph(f'{int(row["Comp."])}"', styles["center"]),
                Paragraph(str(int(row["Qtd."])), styles["center"]),
                Paragraph(str(int(row["Corte"])), styles["center"]),
                Paragraph("", styles["center"]),
            ])

        group_table = Table(table_data, colWidths=table_col_widths)
        group_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('ALIGN', (2, 1), (2, -1), 'CENTER'),
            ('ALIGN', (3, 1), (3, -1), 'CENTER'),
            ('ALIGN', (4, 1), (4, -1), 'CENTER'),
            ('ALIGN', (5, 1), (5, -1), 'CENTER'),
        ]))

        elements.extend([group_header_table, group_table, Spacer(1, 6 * mm)])

    return elements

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

def clean_client_name(name):
    name = re.sub(r'\s*\(.*?\)', '', name)
    name = re.sub(r'Cód\.:?\s*\d+', '', name, flags=re.IGNORECASE)
    name = re.sub(r'[\\/*?:"<>|,\.]', '', name)
    name = name.strip()
    return name

def main():
    if getattr(sys, 'frozen', False):
        base_path = Path(sys._MEIPASS)  # type: ignore
        script_dir = Path(sys.executable).parent
    else:
        base_path = Path(__file__).parent
        script_dir = Path(__file__).parent

    pdf_files = list(script_dir.glob("*.pdf"))
    excel_path = script_dir / "Base de dados" / "cortes_pino_centro.xlsx"
    if not pdf_files:
        raise FileNotFoundError("No PDF file found in the application folder.")

    output_dir = script_dir / "OPs de Pinos de Centro"
    output_dir.mkdir(exist_ok=True)

    for input_file in pdf_files:
        client_name, order, data = extract_data(input_file)
        pinos, total_planned = process_pinos(data, excel_path)

        if pinos is None:
            print(f"[INFO] Pedido {order} não tem PINO DE CENTRO. Pulando.")
            continue

        output_pdf_path = generate_pdf(client_name, order, pinos, total_planned, output_dir)
        print(f"Data saved to {output_pdf_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("\nFATAL ERROR")
        print(e)
        input("\nPress ENTER to exit...")