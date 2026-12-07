# Regenera as imagens do README (docs/*.png) a partir da demo fictícia.
#
#   python exemplo/gerar_imagens_readme.py
#
# Roda extractor_ops.py numa cópia temporária de exemplo/ (para não alterar a
# base de exemplo versionada com autocadastro/contador/histórico) e recorta a
# primeira página de duas OPs geradas. Rode de novo sempre que o layout das OPs
# mudar.

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pdfplumber

HERE = Path(__file__).parent
ROOT = HERE.parent
DOCS = ROOT / "docs"

# (padrão do PDF gerado, relativo à pasta de trabalho) -> imagem de saída
IMAGES = {
    "OPs de Grampos/OP Grampo - 9002 *.pdf": "op_grampo.png",
    "OPs de Pinos Balança/OP Pino Balança - *.pdf": "op_pino_balanca.png",
}
MARGIN = 15  # pt em volta do conteúdo
RESOLUTION = 130  # dpi


def render_first_page(pdf_path, png_path):
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        objs = page.chars + page.rects + page.lines
        bbox = (
            max(0, min(o["x0"] for o in objs) - MARGIN),
            max(0, min(o["top"] for o in objs) - MARGIN),
            min(page.width, max(o["x1"] for o in objs) + MARGIN),
            min(page.height, max(o["bottom"] for o in objs) + MARGIN),
        )
        page.crop(bbox).to_image(resolution=RESOLUTION).save(png_path)


def main():
    DOCS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "exemplo"
        shutil.copytree(HERE, work, ignore=shutil.ignore_patterns("OPs de *", "*.txt", "log_*.csv", "__pycache__"))
        subprocess.run(
            [sys.executable, str(ROOT / "extractor_ops.py"), str(work)],
            input="", text=True, check=True, capture_output=True,
        )
        for pattern, image in IMAGES.items():
            matches = sorted(work.glob(pattern))
            if len(matches) != 1:
                raise SystemExit(f"Esperava 1 PDF para '{pattern}', encontrei {len(matches)}.")
            render_first_page(matches[0], DOCS / image)
            print(f"{DOCS / image}")


if __name__ == "__main__":
    main()
