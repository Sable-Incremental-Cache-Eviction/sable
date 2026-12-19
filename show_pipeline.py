# ***************************************************************************
#
# Copyright 2026 Annus Zulfiqar (University of Michigan)
#                Ben Pfaff (Feldera)
#                Gianni Antichi (Politecnico di Milano)
#                Muhammad Shahbaz (University of Michigan)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# ***************************************************************************

import argparse
import os
import subprocess

from utils import parse_yml_config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=str)
    args = parser.parse_args()

    pipeline_config = parse_yml_config(args.config)

    adj = pipeline_config.dag_adjacency
    tables = pipeline_config.tables

    dot_lines = [
        "digraph DAG {",
        "    rankdir=TB;",  # top-down layout
        "    ranksep=0.6;",
        "    nodesep=0.4;",
        "    splines=true;",
        "    concentrate=true;",
        "    overlap=false;",
        "    layout=dot;",
        '    size="8,10!";',
        "    ratio=compress;",
        '    node [shape=box, style="rounded,filled", color=gray40, fillcolor=white, fontname="Helvetica", fontsize=10, width=1.6, height=0.4];',
    ]

    # Add table nodes
    for tid, table in tables.items():
        name = table.get("name", f"Table {tid}")
        label = f"T{tid}: {name}"
        dot_lines.append(f'    t{tid} [label="{label}"];')

    # Add per-table out nodes and edges
    out_counter = 0
    for src, dsts in adj.items():
        for dst in dsts:
            if dst == "out":
                out_node = f"out_{src}_{out_counter}"
                dot_lines.append(
                    f'    {out_node} [shape=circle, width=0.15, height=0.15, label="", style=filled, fillcolor=black, color=black, penwidth=0, fixedsize=true];'
                )
                dot_lines.append(f"    t{src} -> {out_node};")
                # Hint Graphviz that out node should hang below parent
                dot_lines.append(f"    {{rank=same; t{src}; {out_node};}}")
                out_counter += 1
            else:
                dot_lines.append(f"    t{src} -> t{dst};")

    dot_lines.append("}")

    pipeline_name_snake = pipeline_config.name.replace("-", "_")
    output_dot_path = os.path.join("pipeline-dots", f"{pipeline_name_snake}.dot")
    output_pdf_path = os.path.join("pipeline-dots", f"{pipeline_name_snake}.pdf")
    # Write to file
    with open(output_dot_path, "w") as f:
        f.write("\n".join(dot_lines))

    subprocess.run(["dot", "-Tpdf", output_dot_path, "-o", output_pdf_path], check=True)
    # subprocess.run(["pdfcrop", output_pdf_path, output_pdf_path], check=False)

    print("✅ Wrote DAG and PDF files to pipeline-dots directory")


if __name__ == "__main__":
    main()
