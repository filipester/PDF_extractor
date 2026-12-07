# Gera os PDFs de entrada FICTÍCIOS usados na demo (um pedido de venda e um
# romaneio), imitando apenas a estrutura de texto que op_common.extract_data
# espera do ERP — clientes, códigos, medidas e valores são todos inventados.
#
#   python exemplo/gerar_pdfs_exemplo.py
#
# Os PDFs já vêm versionados no repositório; este script só existe para deixar
# claro de onde eles saíram e permitir alterá-los.

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

HERE = Path(__file__).parent

PEDIDO = [
    "Emissão:01/12/2026 10:00",
    "Pedido de Venda Nº: 9001",
    "Pág.: 1 / 1",
    "Pedido Nº: 9001 Data:28/11/2026 14:30",
    "Cliente:TRANSPORTADORA MODELO LTDA Cód.: 9901",
    "Endereço: RUA DOS EXEMPLOS, 100",
    "Cidade/UF:CIDADE FICTÍCIA/SC Telefone p/ contato:",
    "Representante: 1 METALÚRGICA EXEMPLO LTDA",
    "Item Produto Descrição Un. Quantidade Pr.Unitário Peso em Kg Vlr. Total",
    '1 01059001 GRAMPO 7/8" X 92 X 280 D PC 10,0000 20,00 17,7000 200,00',
    '2 01059002 GRAMPO 7/8" X 92 X 320 D PC 10,0000 22,00 19,9000 220,00',
    '3 01059003 GRAMPO 7/8" X 92 X 360 D PC 8,0000 24,00 17,6000 192,00',
    "4 14019001 PINO BALANCA 50 MM X 210 MM CEMENTADO PC 10,0000 40,00 32,0000 400,00",
    "5 14019003 PINO BALANCA 60 MM X 250 MM C/MANCAL PC 4,0000 90,00 22,0000 360,00",
    "6 14019004 PINO BALANCA 52 MM X 220 MM PC 6,0000 45,00 21,0000 270,00",
    "7 17019001 ROLETE DO PATIM 55 X 42 X 19 MM PC 20,0000 10,00 8,0000 200,00",
    "Peso Total: 138,2000",
    "Total Líquido dos Produtos: 1.842,00",
    "Observações gerais: documento fictício gerado para demonstração.",
]

ROMANEIO = [
    "Emissão:02/12/2026 09:15:00",
    "Pág.: 1/1",
    "Romaneio de Faturamento",
    "Cliente: AUTO PEÇAS EXEMPLO LTDA ( 9902)",
    "Endereço: AV. DEMONSTRAÇÃO Nro:sn",
    "Cidade/UF:OUTRA CIDADE/PR Telefone p/ contato:",
    "Pedido Seq. Produto Descrição Reduzida Qtd.",
    '9002 1 01049001 GRAMPO 3/4" X 82 X 240 D 12,0000',
    '9002 2 01049002 GRAMPO 3/4" X 102 X 260 B 12,0000',
    '9002 3 01069001 GRAMPO M 24 X 110 X 300 B 6,0000',
    '9002 4 02059001 PINO DE CENTRO 9/16" X 6" CB 25,0000',
    '9002 5 02059002 PINO DE CENTRO 9/16" X 8" CB 25,0000',
    '9002 6 02359001 PINO DE CENTRO M12 X 7" CB CL.8.8 25,0000',
    '9002 7 02359002 PINO DE CENTRO M12 X 9" CB CL.8.8 25,0000',
    '9002 8 02059099 PINO DE CENTRO 9/16" X 10" CB 10,0000',
    "9002 9 14019001 PINO BALANCA 50 MM X 210 MM CEMENTADO 20,0000",
    "9002 10 14019002 PINO BALANCA 50 MM X 230 MM (2 CAVA) 20,0000",
    "9002 11 14019099 PINO BALANCA 61,5 MM X 219 MM 5,0000",
    "9002 12 13019001 ARRUELA LISA DE ENCOSTO 49 X 25 X 4,25 100,0000",
    "Qtd. Total de Peças: 305,0000",
]


def write_pdf(path, lines):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 8)
    _, height = A4
    y = height - 40
    for line in lines:
        c.drawString(30, y, line)
        y -= 12
    c.save()


if __name__ == "__main__":
    write_pdf(HERE / "Pedido 9001.pdf", PEDIDO)
    write_pdf(HERE / "Romaneio 9002.pdf", ROMANEIO)
    print("PDFs de exemplo gerados em", HERE)
