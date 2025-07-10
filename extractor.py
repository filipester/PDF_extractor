# Projeto para extrair dados de PDFs

import pdfplumber
import re
import pandas as pd

with pdfplumber.open("3645.pdf") as pdf:
    all_text = ""
    for page in pdf.pages:
        all_text = page.extract_text()

# print(all_text)

lines = all_text.split('\n')

pattern = r'^(\d+)\s+(\d+)\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'

data = []

for line in lines:
    match = re.search(pattern, line)
    if match:
        order = match.group(1)
        seq = match.group(2)
        part_code = match.group(3)
        description = match.group(4).strip()
        quantity = match.group(5).replace(',', '.')  # Convert to dot for float
        data.append([order, seq, part_code, description, float(quantity)])

df = pd.DataFrame(data, columns=[
    "Pedido", "Seq.", "Produto", "Descrição Reduzida", "Qtd."
])

# print(df.head())


df.to_excel("OP_Extraida.xlsx", index=False, engine='openpyxl')