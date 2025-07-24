import re
pattern = r'Pedido\s*(?:de\s*Venda\s*)?(?:Nº:|N°:|No\.?|N\.)\s*(\d+)'
lines = [
    'Pedido de Venda Nº: 3631',
    'Pedido Nº: 3631 Data:01/07/2025 10:36',
    'Pedido N°: 3631',
    'Pedido No: 3631',
    'Pedido No. 3631',
    'Pedido N. 3631'
]
for line in lines:
    if match := re.search(pattern, line):
        print(f"Matched '{line}': Pedido = {match.group(1)}")
    else:
        print(f"No match for '{line}'")