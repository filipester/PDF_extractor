import pdfplumber
import pandas as pd
import re
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

# Rounding function
def round_to_5(x):
    return round(x / 5) * 5

# Parse description
def parse_description(desc):
    pattern = r'(M\s?\d+|\d+/\d+"?)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)\s*([A-Z]{1,2})'
    try:
        if pd.isna(desc) or not isinstance(desc, str) or not desc.strip():
            print(f"Invalid description: '{desc}'")
            return pd.Series([None, None, None, None])
        match = re.search(pattern, desc)
        if match:
            bitola = match.group(1)
            abertura = match.group(2)
            comp = match.group(3)
            mod = match.group(4)
            return pd.Series([bitola, abertura, comp, mod])
        else:
            print(f"Failed to parse description: '{desc}'")
            return pd.Series([None, None, None, None])
    except Exception as e:
        print(f"Error parsing description '{desc}': {e}")
        return pd.Series([None, None, None, None])

# Define regex patterns
pad_romaneio = r'^\d+\s+\d+\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'
pad_orcamento = r'^\d+\s+(\d+)\s+(GRAMPO.*?)\s+PC\s+(\d{1,3}(?:,\d{1,4})?)(?:\s+.*)?$'

# Materials mapping
materiais  = {
    "M 30": "30", "M 27": "27", "M 24": "22,65", "7/8\"": "21", "M 22": "20,30",
    "M 20": "18,31", "3/4\"": "17,97", "M 18": "17", "5/8\"": "15", "5/8\" UNC": "14,28", "9/16\"": "13,30",
    "1/2\"": "11,84"
}

# Extraindo o PDF
with pdfplumber.open("3573.pdf") as pdf:
    all_text = ""
    lines_by_page = []
    for page_num, page in enumerate(pdf.pages, 1):
        page_text = page.extract_text()
        if page_text:
            page_lines = page_text.split('\n')
            lines_by_page.append((page_num, page_lines))
            all_text += page_text + "\n"

lines = all_text.split('\n')

# Extract client info and pedido
client_name = None
pedido = None
pedido_values = set()

# First pass: extract client info and pedido
for line in lines:
    if match := re.search(r'Cliente:\s*(.+?)(?:\s*\(\d+\)|$)', line):
        client_name = match.group(1).strip()
    if match := re.search(r'(?i)pedido\s*nº:\s*(\d+)\s*data:', line, re.IGNORECASE):
        print(f"Matched pedido line: '{line}' -> Pedido = {match.group(1)}")
        pedido = match.group(1)  # Explicit Pedido number
    elif match := re.search(pad_romaneio, line):
        pedido_values.add(line.split()[0])  # Pedido from first column
    elif match := re.search(pad_orcamento, line):
        pedido_values.add(line.split()[0])  # Item from first column

# Warn about multiple Pedido/Item values, but don't overwrite pedido
if len(pedido_values) > 1:
    print(f"Warning: Multiple Pedido/Item values found in table rows: {pedido_values}.")
if not pedido:
    pedido = list(pedido_values)[0] if pedido_values else "Unknown"
    print(f"No explicit Pedido found; using {pedido} from table rows.")


data = []

# Second pass: extract table data
for page_num, page_lines in lines_by_page:
    for line in page_lines:
        if match := re.search(pad_romaneio, line):
            produto = match.group(1)  # Produto
            descricao = match.group(2).strip()  # Descrição
            quantidade = match.group(3).replace(',', '.')  # Qtd.
            data.append([produto, descricao, float(quantidade)])
        elif match := re.search(pad_orcamento, line):
            produto = match.group(1)  # Produto
            descricao = match.group(2).strip()  # Descrição
            quantidade = match.group(3).replace(',', '.')  # Qtd.
            data.append([produto, descricao, float(quantidade)])
        else:
            print(f"Page {page_num}: Line did not match any pattern: '{line}'")

# Create DataFrame
ordem_prod = pd.DataFrame(data, columns=["Produto", "Descrição", "Qtd."])

# Aqui temos a base de dados com comprimentos de cortes para grampos
cortes = pd.read_excel("cortes_grampo.xlsx")
cortes[["Bitola", "Abertura", "Base", "Mod."]] = cortes['Grampo'].str.split('x', expand=True)
cortes.drop(columns='Grampo', inplace=True)
cortes['mm'] = cortes['mm'].astype(int)
cortes['Abertura'] = cortes['Abertura'].astype(str).str.strip()  # Ensure string type
cortes['Bitola'] = cortes['Bitola'].str.strip()  # Remove spaces
cortes['Mod.'] = cortes['Mod.'].str.strip().str.upper()  # Standardize case
cols = [col for col in cortes.columns if col != 'mm'] + ['mm']
cortes = cortes[cols]

# Debug: Print cortes
print("cortes DataFrame:")
print(cortes)

# Filter GRAMPO parts
grampos = ordem_prod[ordem_prod['Descrição'].str.contains('GRAMPO', case=False, na=False)].copy()

# Parse Descrição
grampos[['Bitola', 'Abertura', 'Comp.', 'Mod.']] = grampos['Descrição'].apply(parse_description)

# Add Mat. column based on Bitola
grampos['Mat.'] = grampos['Bitola'].map(materiais)

# Merge with cortes
grampos = grampos.merge(
    cortes[["Bitola", "Abertura", "Base", "Mod.", "mm"]],
    on=["Bitola", "Abertura", "Mod."],
    how="left"
)

# Debug: Check for NaN in mm or Base after merge
nan_rows = grampos[grampos[['mm', 'Base']].isna().any(axis=1)]
if not nan_rows.empty:
    print("Rows with NaN in mm or Base after merge:")
    print(nan_rows[['Produto', 'Bitola', 'Abertura', 'Mod.', 'Comp.', 'mm', 'Base']])

# Convert columns to numeric
grampos["Comp."] = pd.to_numeric(grampos["Comp."], errors="coerce")
grampos["Base"] = pd.to_numeric(grampos["Base"], errors="coerce")

# Calculate Corte, skip rows with NaN
grampos = grampos.dropna(subset=['mm', 'Base', 'Comp.'])  # Skip unmatched rows
grampos["Corte"] = grampos["mm"] + 2 * (grampos["Comp."] - grampos["Base"])

# Round Corte
grampos["Corte"] = grampos["Corte"].apply(round_to_5)

# Select output columns
output_columns = ["Produto", "Mat.", "Descrição", "Qtd.", "Corte", "Bitola", "Abertura", "Mod."]
grampos = grampos[output_columns]

# Create PDF
pdf = SimpleDocTemplate(f"OP {pedido}.pdf", pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
elements = []

# Define styles
styles = getSampleStyleSheet()
header_style = ParagraphStyle(name='Header', parent=styles['Normal'], fontSize=8, leading=12, fontName='Helvetica-Bold')
group_style = ParagraphStyle(name='Group', parent=styles['Normal'], fontSize=8, leading=12, fontName='Helvetica-Bold')
cell_style = ParagraphStyle(name='Cell', parent=styles['Normal'], fontSize=8, leading=12)
center_style = ParagraphStyle(name='Center', parent=styles['Normal'], fontSize=8, leading=12, alignment=1)  # Centered

# Column widths (proportional to Excel: 12, 8, 40, 8, 8 units)
col_widths = [60, 50, 220, 45, 45]  # Scaled to fit A4

# Main header
current_date = datetime.now().strftime("%d/%m/%y")
header_data = [[
    Paragraph(current_date, header_style),
    Paragraph("Cliente:", header_style),
    Paragraph(client_name or "Unknown", header_style),
    Paragraph("Pedido:", header_style),
    Paragraph(pedido or "Unknown", header_style)
]]
header_table = Table(header_data, colWidths=col_widths)
header_table.setStyle(TableStyle([
    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
]))
elements.append(header_table)
elements.append(Spacer(1, 6*mm))

# Group by Bitola, Abertura, and Mod.
grouped = grampos.groupby(['Bitola', 'Abertura', 'Mod.'])

# Write grouped data
for (bitola, abertura, mod), group in grouped:
    # Group header
    # Option 2: Group header spanning all columns (centered)
    group_header = [[Paragraph(f"{bitola} X {abertura} X {mod}", ParagraphStyle(name='GroupCenter', parent=group_style, alignment=1))]]
    group_header_table = Table(group_header, colWidths=[sum(col_widths)])
    group_header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
    ]))
    
    # Group table data
    table_data = []
    # Add column headers
    table_data.append([
        Paragraph("PROD.", group_style),
        Paragraph("MAT.", group_style),
        Paragraph("DESCRIÇÃO", group_style),
        Paragraph("QTD.", group_style),
        Paragraph("CORTE", group_style)
    ])
    # Add group rows
    for _, row in group[["Produto", "Mat.", "Descrição", "Qtd.", "Corte"]].iterrows():
        table_data.append([
            Paragraph(str(row["Produto"]), cell_style),
            Paragraph(str(row["Mat."]), center_style),
            Paragraph(str(row["Descrição"]), cell_style),
            Paragraph(str(int(row["Qtd."])), center_style),
            Paragraph(str(row["Corte"]), center_style)
        ])
    
    group_table = Table(table_data, colWidths=col_widths)
    group_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('ALIGN', (1, 1), (1, -1), 'CENTER'),  # Mat.
        ('ALIGN', (3, 1), (3, -1), 'CENTER'),  # Qtd.
        ('ALIGN', (4, 1), (4, -1), 'CENTER'),  # Corte
    ]))
    
    # Add group header and table
    elements.append(group_header_table)
    elements.append(group_table)
    elements.append(Spacer(1, 6*mm))

# Build PDF
pdf.build(elements)
print(f"Data saved to OP {pedido}.pdf")