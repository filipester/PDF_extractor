# extractor_ops.py — unified, config-driven OP (production order) generator.
#
# Replaces extractor_full_grampos_v3.2.py / extractor_pino_centro.py as the
# script built into the shop-floor .exe. Processes every *.pdf dropped next to
# it once per family registered in op_families.FAMILY_CONFIGS, generating one
# OP PDF per family found in each order.

import sys
from pathlib import Path

import pandas as pd

from op_common import consolidate_items, extract_data, generate_consolidated_pdf, generate_order_report, generate_pdf
from op_families import FAMILY_CONFIGS


def main():
    if getattr(sys, 'frozen', False):
        # Running as a bundled executable
        script_dir = Path(sys.executable).parent
    else:
        # Running as a script
        script_dir = Path(__file__).parent

    pdf_files = list(script_dir.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError("No PDF file found in the application folder.")

    all_keywords = [keyword for config in FAMILY_CONFIGS for keyword in config.match_keywords]
    extracted = [extract_data(input_file, all_keywords) for input_file in pdf_files]

    for config in FAMILY_CONFIGS:
        reference_path = script_dir / "Base de dados" / config.reference_file
        if not reference_path.exists():
            print(f"[AVISO] Referência {reference_path} não encontrada. Pulando {config.label}.")
            continue

        output_dir = script_dir / config.output_dir_name

        if config.consolidate_orders:
            rows = []
            for client_name, order, data in extracted:
                items_df, _ = config.process_fn(data, reference_path)
                if items_df is None:
                    continue
                rows.append(items_df.assign(Pedido=order, Cliente=client_name))

            if not rows:
                print(f"[INFO] Nenhum pedido com {config.label} nesta pasta. Pulando.")
                continue

            output_dir.mkdir(exist_ok=True)
            all_items = pd.concat(rows, ignore_index=True)

            report_path = generate_order_report(all_items, output_dir, config)
            print(f"Relatório de pedidos salvo em {report_path}")

            consolidated_df = consolidate_items(all_items)
            total_planned = int(consolidated_df["Qtd."].sum())
            orders = sorted(all_items["Pedido"].unique(), key=str)
            op_path = generate_consolidated_pdf(orders, consolidated_df, total_planned, output_dir, config)
            print(f"OP consolidada salva em {op_path}")
        else:
            for client_name, order, data in extracted:
                items_df, total_planned = config.process_fn(data, reference_path)

                if items_df is None:
                    print(f"[INFO] Pedido {order} não tem {config.label}. Pulando.")
                    continue

                output_dir.mkdir(exist_ok=True)
                output_pdf_path = generate_pdf(client_name, order, items_df, total_planned, output_dir, config)
                print(f"Data saved to {output_pdf_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("\nFATAL ERROR")
        print(e)
        input("\nPress ENTER to exit...")
