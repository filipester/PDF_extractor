# extractor_ops.py — unified, config-driven OP (production order) generator.
#
# Replaces extractor_full_grampos_v3.2.py / extractor_pino_centro.py as the
# script built into the shop-floor .exe. Processes every *.pdf dropped next to
# it once per family registered in op_families.FAMILY_CONFIGS, generating one
# OP PDF per family found in each order.

import sys
from pathlib import Path

import pandas as pd

from op_common import (
    advance_op_counter,
    consolidate_items,
    extract_data,
    generate_consolidated_pdf,
    generate_order_report,
    generate_pdf,
    load_pedido_history,
    peek_next_op_number,
    save_pedido_history,
)
from op_families import FAMILY_CONFIGS


def main():
    if len(sys.argv) > 1:
        # Optional working folder (e.g. `python extractor_ops.py exemplo`) —
        # PDFs, "Base de dados/" and the generated OPs all live there instead
        # of next to the script. The shop-floor .exe is run without arguments.
        script_dir = Path(sys.argv[1]).resolve()
    elif getattr(sys, 'frozen', False):
        # Running as a bundled executable
        script_dir = Path(sys.executable).parent
    else:
        # Running as a script
        script_dir = Path(__file__).parent

    pdf_files = list(script_dir.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError("No PDF file found in the application folder.")

    all_keywords = [keyword for config in FAMILY_CONFIGS for keyword in config.match_keywords]
    extracted = []
    unrecognized_by_order = {}
    for input_file in pdf_files:
        client_name, order, data, unrecognized = extract_data(input_file, all_keywords)
        extracted.append((input_file.name, client_name, order, data))
        for line in unrecognized:
            print(f"[AVISO] {input_file.name}: linha com cara de item não reconhecida (item NÃO incluído): {line}")
        unrecognized_by_order.setdefault(order, []).extend(unrecognized)

    def unrecognized_warnings(config, order):
        # Shown on the OP of every family whose keyword appears in the line —
        # a line we couldn't parse can't be routed more precisely than that.
        return [
            f"Pedido {order}: linha não reconhecida no PDF, item não incluído — confira à mão: {line}"
            for line in unrecognized_by_order.get(order, [])
            if any(keyword in line for keyword in config.match_keywords)
        ]

    # A "romaneio" and an "order estimate" PDF for the same Pedido are just two
    # views of the same order — if both end up in the folder, processing both
    # would double-count that Pedido's quantities (their extracted lines/qty
    # can differ slightly between the two layouts). Pull the Pedido out
    # entirely and let the user remove the duplicate copy by hand.
    files_by_order = {}
    for filename, _, order, _ in extracted:
        files_by_order.setdefault(order, []).append(filename)
    duplicated_orders = {order: files for order, files in files_by_order.items() if len(files) > 1}
    for order, files in duplicated_orders.items():
        print(f"[AVISO] Pedido {order} aparece em mais de um PDF ({', '.join(files)}) — remova a cópia "
              f"duplicada da pasta. Esse pedido foi ignorado nesta rodada.")
    extracted = [(f, c, o, d) for f, c, o, d in extracted if o not in duplicated_orders]

    for config in FAMILY_CONFIGS:
        reference_path = script_dir / "Base de dados" / config.reference_file
        if not reference_path.exists():
            print(f"[AVISO] Referência {reference_path} não encontrada. Pulando {config.label}.")
            continue

        output_dir = script_dir / config.output_dir_name

        if config.consolidate_orders:
            rows = []
            all_warnings = []
            for _, client_name, order, data in extracted:
                items_df, _, warnings = config.process_fn(data, reference_path)
                all_warnings.extend(warnings)
                all_warnings.extend(unrecognized_warnings(config, order))
                if items_df is None:
                    continue
                rows.append(items_df.assign(Pedido=order, Cliente=client_name))

            all_warnings = list(dict.fromkeys(all_warnings))  # de-dupe, keep order

            if not rows:
                print(f"[INFO] Nenhum pedido com {config.label} nesta pasta. Pulando.")
                continue

            output_dir.mkdir(exist_ok=True)
            all_items = pd.concat(rows, ignore_index=True)
            orders = sorted(all_items["Pedido"].unique(), key=str)

            history_path = script_dir / "Base de dados" / config.pedido_history_file
            already_processed = load_pedido_history(history_path)
            repeated = {order: already_processed[order] for order in orders if order in already_processed}

            counter_path = script_dir / "Base de dados" / config.op_counter_file
            op_number = None
            if repeated:
                for order, old_op_number in repeated.items():
                    print(f"[AVISO] Pedido {order} já foi incluído antes na OP Nº {old_op_number} de {config.label}.")
                try:
                    reuse = input(
                        "Pra recuperar uma OP perdida/apagada, digite o número da OP a reaproveitar (não consome um "
                        "número novo do contador). Pra gerar com um número novo mesmo assim, pressione ENTER: "
                    ).strip()
                except EOFError:
                    reuse = ""
                    print("[INFO] Nenhuma entrada disponível; gerando com um número novo automaticamente.")
                if reuse:
                    op_number = reuse

            is_new_number = op_number is None
            if is_new_number:
                op_number = peek_next_op_number(counter_path)

            # Only persist the counter/history advance *after* both PDFs are
            # actually written — so a crash mid-generation (e.g. the output
            # PDF being open elsewhere) doesn't burn a number that never
            # produced a real OP, and a retry naturally gets the same one.
            report_path = generate_order_report(all_items, op_number, output_dir, config)
            print(f"Relatório de pedidos salvo em {report_path}")

            consolidated_df = consolidate_items(all_items)
            total_planned = int(consolidated_df["Qtd."].sum())
            op_path = generate_consolidated_pdf(orders, op_number, consolidated_df, total_planned, output_dir, config, warnings=all_warnings)
            print(f"OP consolidada Nº {op_number} salva em {op_path}")

            if is_new_number:
                advance_op_counter(counter_path, op_number)
            save_pedido_history(history_path, orders, op_number)
        else:
            for _, client_name, order, data in extracted:
                items_df, total_planned, warnings = config.process_fn(data, reference_path)
                warnings = warnings + unrecognized_warnings(config, order)

                if items_df is None:
                    print(f"[INFO] Pedido {order} não tem {config.label}. Pulando.")
                    continue

                output_dir.mkdir(exist_ok=True)
                output_pdf_path = generate_pdf(client_name, order, items_df, total_planned, output_dir, config, warnings=warnings)
                print(f"Data saved to {output_pdf_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("\nFATAL ERROR")
        print(e)
        input("\nPress ENTER to exit...")
