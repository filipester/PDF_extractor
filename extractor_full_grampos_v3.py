import sys
import pdfplumber
import pandas as pd
import re
from pathlib import Path
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

def round_to_5(x):
    return x - (x % 5)

def parse_description(desc):
    pattern = r'(M\s?\d+|\d+/\d+"?)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)(?:\s+([A-Z]+))?(.*)'
    try:
        if pd.isna(desc) or not isinstance(desc, str) or not desc.strip():
            return pd.Series([None, None, None, None])
        match = re.search(pattern, desc, re.IGNORECASE)
        if match:
            bitola = match.group(1).strip()
            abertura = match.group(2).strip()
            comp = match.group(3).strip()
            mod = (match.group(4) or '').strip().upper()
            rest = match.group(5) or ''
            if "UNC" in rest.upper() or "UNC" in mod:
                if "UNC" not in mod:
                    mod = f"{mod} UNC".strip()
                if not bitola.endswith("UNC"):
                    bitola = f"{bitola} UNC"
            return pd.Series([bitola, abertura, comp, mod])
        else:
            return pd.Series([None, None, None, None])
    except Exception:
        return pd.Series([None, None, None, None])

def clean_client_name(name):
    name = re.sub(r'\s*\(.*?\)', '', name)
    name = re.sub(r'Cód\.:?\s*\d+', '', name, flags=re.IGNORECASE)
    name = re.sub(r'[\\/*?:"<>|,\.]', '', name)
    return name.strip()

pad_romaneio = r'^\d+\s+\d+\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'
pad_orcamento = r'^\d+\s+(\d+)\s+(GRAMPO.*?)\s+PC\s+(\d{1,3}(?:,\d{1,4})?)(?:\s+.*)?$'

materiais = {
    "M 30": "?", "M 27": "?", "M 24": "?", "7/8\"": "?", "M 22": "?",
    "M 20": "?", "3/4\"": "?", "M 18": "?", "5/8\"": "?",
    "5/8\" UNC": "?", "9/16\"": "?", "1/2\"": "?"
}

if getattr(sys, 'frozen', False):
    base_path = Path(sys._MEIPASS)
    script_dir = Path(sys.executable).parent
else:
    base_path = Path(__file__).parent
    script_dir = Path(__file__).parent

pdf_files = list(script_dir.glob("*.pdf"))
excel_path = base_path / "cortes_grampo.xlsx"
output_dir = script_dir / "OPs de Grampos"
output_dir.mkdir(exist_ok=True)

for input_file in pdf_files:
    with pdfplumber.open(input_file) as pdf:
        all_text = "\n".join(
            page.extract_text() or "" for page in pdf.pages
        )

    lines = all_text.split('\n')

    client_name = pedido = None
    pedido_values = set()

    for line in lines:
        if m := re.search(r'Cliente:\s*(.+?)(?:\s*\(\d+\)|$)', line):
            client_name = m.group(1).strip()
        if m := re.search(r'pedido\s*nº:\s*(\d+)', line, re.IGNORECASE):
            pedido = m.group(1)
        elif m := re.search(pad_romaneio, line) or re.search(pad_orcamento, line):
            pedido_values.add(line.split()[0])

    pedido = pedido or (list(pedido_values)[0] if pedido_values else "Unknown")

    data = []
    for line in lines:
        if m := re.search(pad_romaneio, line):
            data.append([m.group(1), m.group(2), float(m.group(3).replace(',', '.'))])
        elif m := re.search(pad_orcamento, line):
            data.append([m.group(1), m.group(2), float(m.group(3).replace(',', '.'))])

    ordem_prod = pd.DataFrame(data, columns=["Produto", "Descrição", "Qtd."])

    cortes = pd.read_excel(excel_path)
    cortes[['Bitola', 'Abertura', 'Base', 'Mod.']] = cortes['Grampo'].str.split('x', expand=True)
    cortes['mm'] = cortes['mm'].astype(int)

    grampos = ordem_prod[ordem_prod['Descrição'].str.contains('GRAMPO', case=False, na=False)].copy()
    grampos[['Bitola', 'Abertura', 'Comp.', 'Mod.']] = grampos['Descrição'].apply(parse_description)
    grampos['Mat.'] = grampos['Bitola'].map(materiais)

    grampos = grampos.merge(
        cortes[['Bitola', 'Abertura', 'Base', 'Mod.', 'mm']],
        on=['Bitola', 'Abertura', 'Mod.'],
        how='left'
    )

    grampos['Corte'] = grampos['mm'] + 2 * (grampos['Comp.'].astype(float) - grampos['Base'].astype(float))
    grampos['Corte'] = grampos['Corte'].apply(round_to_5)

    styles = getSampleStyleSheet()
    header_style = ParagraphStyle('Header', fontSize=8, fontName='Helvetica-Bold')
    cell_style = ParagraphStyle('Cell', fontSize=8)
    center_style = ParagraphStyle('Center', fontSize=8, alignment=1)

    elements = []

    # 🔹 CABEÇALHO
    header = Table([[
        Paragraph(datetime.now().strftime("%d/%m/%y"), header_style),
        Paragraph("Cliente:", header_style),
        Paragraph(client_name or "Unknown", header_style),
        Paragraph("OP / Pedido:", header_style),
        Paragraph(pedido, header_style)
    ]], colWidths=[60, 50, 220, 60, 60])

    header.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.5, colors.black)]))
    elements.append(header)
    elements.append(Spacer(1, 6*mm))

    # 🔹 FLUXO DO GRAMPO
    # elements.append(Table(
    #     [[Paragraph("FLUXO DO GRAMPO", header_style)]],
    #     colWidths=[450],
    #     style=[
    #         ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
    #         ('ALIGN', (0, 0), (-1, -1), 'CENTER')
    #     ]
    # ))
    # elements.append(Spacer(1, 4 * mm))

    flow_steps = [
        "Corte", "Chanframento", "Rosqueamento",
        "Amassamento\n(se aplicável)", "Dobra", "Marcação", "Enegrecimento"
    ]

    # Quebra manual: 4 na primeira linha, 3 na segunda
    row1 = flow_steps[:4]
    row2 = flow_steps[4:]

    def build_flow_row(steps):
        row = []
        for step in steps:
            cell = [
                Paragraph("[   ]", center_style),
                Spacer(1, 1 * mm),
                Paragraph(step, center_style)
            ]
            row.append(cell)
        return row

    flow_table = Table(
        [
            build_flow_row(row1),
            build_flow_row(row2)
        ],
        colWidths=[450 / 4] * 4  # 4 colunas fixas
    )

    flow_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))

    elements.append(flow_table)
    elements.append(Spacer(1, 6 * mm))


    # 🔹 TABELA DE CORTE (original)
    table_data = [[
        "PROD.", "MAT.", "DESCRIÇÃO", "QTD.", "CORTE"
    ]]
    for _, row in grampos.iterrows():
        table_data.append([
            row["Produto"], row["Mat."], row["Descrição"],
            int(row["Qtd."]), row["Corte"]
        ])

    cut_table = Table(table_data, colWidths=[60, 50, 220, 45, 45])
    cut_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('ALIGN', (1,1), (-1,-1), 'CENTER')
    ]))

    elements.append(cut_table)
    elements.append(Spacer(1, 6*mm))

    # 🔹 CONTROLE DE QUANTIDADES
    qty_table = Table([[
        "Qtd Planejada:", "__________",
        "Qtd Produzida:", "__________",
        "Qtd Refugada:", "__________"
    ]], colWidths=[70, 60, 80, 60, 80, 60])

    qty_table.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.5, colors.black)]))
    elements.append(qty_table)

    safe_client_name = clean_client_name(client_name or "Unknown")
    output_pdf_path = output_dir / f"OP Grampo - {pedido} - {safe_client_name}.pdf"
    pdf = SimpleDocTemplate(str(output_pdf_path), pagesize=A4,
                            leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=15*mm, bottomMargin=15*mm)
    pdf.build(elements)

    print(f"OP gerada: {output_pdf_path}")
