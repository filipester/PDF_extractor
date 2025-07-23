import pdfplumber
import re
import pandas as pd

# Função para separar a descrição em valores fáceis de comparar
def parse_description(desc):
    pattern = r'(M\s?\d+|\d+/\d+"?)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)\s*([A-Z])'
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

# Materiais dictionary
materiais = {
    "M 30": None, "M 27": None, "M 24": None, "7/8\"": None, "M 22": None,
    "M 20": None, "3/4\"": None, "M 18": None, "5/8\"": None, "9/16\"": None,
    "1/2\"": None
}

# Aqui temos a base de dados com comprimentos de cortes para grampos
cortes = pd.read_excel("cortes_grampo.xlsx")
cortes[["Bitola", "Abertura", "Base", "Mod."]] = cortes['Grampo'].str.split('x', expand=True)
cortes.drop(columns='Grampo', inplace=True)
cortes['mm'] = cortes['mm'].astype(int)
cols = [col for col in cortes.columns if col != 'mm'] + ['mm']
cortes = cortes[cols]

# Extraindo o PDF
with pdfplumber.open("3645.pdf") as pdf:
    all_text = ""
    for page in pdf.pages:
        all_text += page.extract_text() + "\n"

lines = all_text.split('\n')

# Regex pattern to capture table rows
pattern1 = r'^(\d+)\s+(\d+)\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'  # First pattern (3594.pdf)
pattern2 = r'^(\d+)\s+(\d+)\s+(GRAMPO.*?)\s+(PC)\s+(\d{1,3}(?:,\d{1,4})?)(?:\s+.*)?$'  # Second pattern (3631.pdf)

pattern1 = r'^(\d+)\s+(\d+)\s+(\d+)\s+(.*?)\s+(\d{1,3}(?:,\d{1,4})?)$'  # 3594.pdf
pattern2 = r'^(\d+)\s+(\d+)\s+(GRAMPO.*?)\s+(PC)\s+(\d{1,3}(?:,\d{1,4})?)(?:\s+.*)?$'  # 3631.pdf

data = []

for line in lines:
    match1 = re.search(pattern1, line)
    match2 = re.search(pattern2, line)
    
    if match1:
        item = match1.group(1)  # Pedido
        seq = match1.group(2)   # Seq. (will be dropped)
        produto = match1.group(3)  # Produto
        descricao = match1.group(4).strip()  # Descrição Reduzida
        quantidade = match1.group(5).replace(',', '.')  # Qtd.
        data.append([item, produto, descricao, None, float(quantidade)])  # Un. is None
    elif match2:
        item = match2.group(1)  # Item
        produto = match2.group(2)  # Produto
        descricao = match2.group(3).strip()  # Descrição
        un = match2.group(4)  # Un.
        quantidade = match2.group(5).replace(',', '.')  # Qtd.
        data.append([item, produto, descricao, un, float(quantidade)])
    else:
        print(f"Line did not match any pattern: '{line}'")

# Create DataFrame
ordem_prod = pd.DataFrame(data, columns=["Item", "Produto", "Descrição", "Un.", "Qtd."])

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
output_columns = ["Item", "Produto", "Mat.", "Descrição", "Qtd.", "Corte"]
grampos = grampos[output_columns]  # Reorder columns explicitly

print("\nFinal grampos DataFrame:")
print(grampos)

# Export to Excel
grampos.to_excel("OP_Extraida.xlsx", index=False, engine='openpyxl')
print("Data saved to OP_Extraida.xlsx")