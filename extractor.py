# Projeto para extrair dados de PDFs

import pdfplumber
import re
import pandas as pd

# Função para separar a descrição em valores fáceis de comparar
def parse_description(desc):
    match = re.search(r'(M\s?\d+|\d+/\d+"?)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)\s*([A-Z])', desc)
    if match:
        bitola = match.group(1)
        abertura = match.group(2)
        comp = match.group(3)
        mod = match.group(4)
        return pd.Series([bitola, abertura, comp, mod])
    return pd.Series([None, None, None, None])

# Função para arredondar os comprimentos do suspensor 226
def round_to_5(x):
    return int(5 * round(x / 5))

# Aqui temos a"base"de dados com comprimentos de cortes para grampos
cortes = pd.read_excel("cortes_grampo.xlsx")

cortes[["Bitola", "Abertura", "Base", 'Mod.']] = cortes['Grampo'].str.split('x', expand=True)
cortes.drop(columns='Grampo', inplace=True)
cortes['mm'] = cortes['mm'].astype(int)
cols = [col for col in cortes.columns if col != 'mm'] + ['mm']
cortes = cortes[cols]

# print(cortes)

with pdfplumber.open("3474.pdf") as pdf:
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

ordem_prod = pd.DataFrame(data, columns=[
    "Pedido", "Seq.", "Produto", "Descrição Reduzida", "Qtd."
])

ordem_prod.drop(columns='Seq.', inplace=True)

print(ordem_prod.tail(15))
# print(ordem_prod.info())
# print(ordem_prod.head())

# test_descriptions = ordem_prod["Descrição Reduzida"]
# 
# for desc in test_descriptions:
#     result = parse_description(desc)
#     print(f"Input: {desc}")
#     print(f"Output: {result}\n")

grampos = ordem_prod[ordem_prod['Descrição Reduzida'].str.contains('GRAMPO', case=False, na=False)] # Seleciona apenas os grampos

grampos[["Bitola", "Abertura", "Comp.", "Mod."]] = grampos["Descrição Reduzida"].apply(parse_description)

grampos = grampos.merge(
    cortes[["Bitola", "Abertura", "Base", "Mod.", "mm"]],
    on=["Bitola", "Abertura", "Mod."],
    how="left"
)
grampos["Comp."] = pd.to_numeric(grampos["Comp."], errors="coerce")
grampos["Base"] = pd.to_numeric(grampos["Base"], errors='coerce')
grampos["Corte"] = grampos["mm"] + 2 * (grampos["Comp."] - grampos["Base"])


print(grampos.tail(15))
grampos["Corte"] = grampos["Corte"].apply(round_to_5)

grampos.drop(columns=["Bitola", "Abertura", "Comp.", "Base", "Mod.", "mm"], inplace=True)
print(grampos)
# print(ordem_prod.info())
# print(ordem_prod.tail())


grampos.to_excel("OP_Extraida.xlsx", index=False, engine='openpyxl')