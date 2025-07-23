import pdfplumber
import re
import pandas as pd
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils.dataframe import dataframe_to_rows

# Função para separar a descrição em valores fáceis de comparar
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

# Função para arredondar os comprimentos do suspensor 226
def round_to_5(x):
    return int(5 * round(x / 5))

# Dicionário de materiais
materiais = {
    "M 30": None, "M 27": None, "M 24": None, "7/8\"": None, "M 22": None,
    "M 20": None, "3/4\"": None, "M 18": None, "5/8\"": None, "9/16\"": None,
    "1/2\"": None
}

# Base de dados com comprimentos de cortes para grampos
cortes = pd.read_excel("cortes_grampo.xlsx")
cortes[["Bitola", "Abertura", "Base", "Mod."]] = cortes['Grampo'].str.split('x', expand=True)
cortes.drop(columns='Grampo', inplace=True)
cortes['mm'] = cortes['mm'].astype(int)
cols = [col for col in cortes.columns if col != 'mm'] + ['mm']
cortes = cortes[cols]

# Extraindo o PDF
with pdfplumber.open("3573.pdf") as pdf:
    all_text = ""
    for page in pdf.pages:
        all_text += page.extract_text() + "\n"

lines = all_text.split('\n')

# Padrão regex para orçamento e romaneio
pad_romaneio = r'^\d+\s+\d+\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'
pad_orcamento = r'^\d+\s+(\d+)\s+(GRAMPO.*?)\s+PC\s+(\d{1,3}(?:,\d{1,4})?)(?:\s+.*)?$'

# Extract client info and pedido
client_name = None
pedido = None

# First pass: extract client info and pedido
for line in lines:
    if match := re.search(r'Cliente:\s*(.+?)(?:\s*\(\d+\)|$)', line):
        client_name = match.group(1).strip()
    if match := re.search(pad_romaneio, line):
        pedido = line.split()[0]  # Pedido from first column
    elif match := re.search(pad_orcamento, line):
        pedido = line.split()[0]  # Item from first column

data = []

for line in lines:
    if match := re.search(pad_romaneio, line):
        produto = match.group(1)  # Produto
        descricao = match.group(2).strip()  # Descrição Reduzida
        quantidade = match.group(3).replace(',', '.')  # Qtd.
        data.append([produto, descricao, float(quantidade)])
    elif match := re.search(pad_orcamento, line):
        produto = match.group(1)  # Produto
        descricao = match.group(2).strip()  # Descrição
        quantidade = match.group(3).replace(',', '.')  # Qtd.
        data.append([produto, descricao, float(quantidade)])
    else:
        print(f"Line did not match any pattern: '{line}'")

# Create DataFrame
ordem_prod = pd.DataFrame(data, columns=["Produto", "Descrição", "Qtd."])

print("ordem_prod DataFrame:")
print(ordem_prod)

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

# Convert columns to numeric
grampos["Comp."] = pd.to_numeric(grampos["Comp."], errors="coerce")
grampos["Base"] = pd.to_numeric(grampos["Base"], errors='coerce')

# Calculate Corte
grampos["Corte"] = grampos["mm"] + 2 * (grampos["Comp."] - grampos["Base"])

# Round Corte
grampos["Corte"] = grampos["Corte"].apply(round_to_5)

# Select output columns with Mat. after Produto
output_columns = ["Produto", "Mat.", "Descrição", "Qtd.", "Corte", "Bitola", "Abertura", "Mod."]
grampos = grampos[output_columns]  # Reorder columns explicitly

# Group by Bitola and Abertura
grouped = grampos.groupby(['Bitola', 'Abertura', 'Mod.'])



print("\nFinal grampos DataFrame:")
print(grampos)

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
wb.save("OP_Extraida.xlsx")
print("Data saved to OP_Extraida.xlsx")