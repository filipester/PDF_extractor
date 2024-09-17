# Projeto para extrair dados de PDFs

from pypdf import PdfReader

reader = PdfReader("./PDFs/3280.pdf")
number_of_pages = len(reader.pages)
page = reader.pages[0]
text = page.extract_text()

clean_text = text.strip()
print(type(text))
print(clean_text)