import pdfplumber
import re
import pandas as pd
from pathlib import Path
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils.dataframe import dataframe_to_rows

script_dir = Path(__file__).parent

pdf_files = list(script_dir.glob("*.pdf"))

if not pdf_files:
    raise FileNotFoundError("No PDF file found in the application folder.")

# Use the first one found, or loop if you expect more than one
input_file = pdf_files[0]
romaneio = input_file.stem  # e.g., "3647" without extension


input_file = script_dir / f"{romaneio}.pdf"
output_dir = script_dir / "OPs"

# Rounding function
def round_to_5(x):
    return x - (x % 5)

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
# print("cortes DataFrame:")
# print(cortes)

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
grampos = grampos[output_columns]  # Reorder columns explicitly

# Group by Bitola and Abertura
grouped = grampos.groupby(['Bitola', 'Abertura', 'Mod.'])


output_dir.mkdir(parents=True, exist_ok=True)  # Creates folder if needed
output_file = output_dir / f"OP {pedido}.xlsx"
# print("\nFinal grampos DataFrame:")
# print(grampos)

# Define bold font
bold_font = Font(bold=True)

# Create Excel file with header and grouped data
wb = Workbook()
ws = wb.active
ws.title = "OP_Extraida"

# Write header
current_date = datetime.now().strftime("%d/%m/%y")
ws.append([current_date, "Cliente:", client_name or "Unknown", "Pedido:", pedido or "Unknown"])
for cell in ws[1]:  # Apply bold to header row
    cell.font = bold_font
ws.append([])  # Empty row


# Write grouped data
for (bitola, abertura, mod), group in grouped:
    ws.append(["", "", f"{bitola} X {abertura} X {mod}"])
    ws[ws.max_row][2].font = bold_font  # Apply bold to group header
    for i, row in enumerate(dataframe_to_rows(group[["Produto", "Mat.", "Descrição", "Qtd.", "Corte"]], index=False, header=True)):
        ws.append(row)
        if i == 0:  # Apply bold to column headers (first row of group)
            for cell in ws[ws.max_row]:
                cell.font = bold_font
    ws.append([])  # Empty row between groups

    # Center justify Mat., Qtd., and Corte columns
col_indices = {"Mat.": 2, "Qtd.": 4, "Corte": 5}  # 1-based indices: B (2), D (4), E (5)
center_alignment = Alignment(horizontal="center")
for col_name, col_idx in col_indices.items():
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=col_idx, max_col=col_idx):
        for cell in row:
            cell.alignment = center_alignment

# Set column widths
ws.column_dimensions['A'].width = 12  # PROD.
ws.column_dimensions['B'].width = 8   # MAT.
ws.column_dimensions['C'].width = 40  # DESCRIÇÃO
ws.column_dimensions['D'].width = 8   # QTD.
ws.column_dimensions['E'].width = 8   # CORTE

# Save Excel file
wb.save(output_file)
print(f"Data saved to {output_file}")