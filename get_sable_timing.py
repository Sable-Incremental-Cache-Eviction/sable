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
import random
import re

import pydot
from yaspin import yaspin

from utils import get_circuit_configuration, parse_yml_config


def parse_time_to_seconds(timestr: str) -> float:
    """Convert 'ltime: 23.421536ms' style durations to seconds."""
    timestr = timestr.strip()
    if timestr.endswith("ns"):
        return float(timestr[:-2]) * 1e-9
    elif timestr.endswith("µs") or timestr.endswith("us"):
        return float(timestr[:-2]) * 1e-6
    elif timestr.endswith("ms"):
        return float(timestr[:-2]) * 1e-3
    elif timestr.endswith("s"):
        return float(timestr[:-1])
    return 0.0


def extract_time_from_label(label: str) -> float:
    """Extract numeric ltime value from a node label."""
    if not label:
        return 0.0
    m = re.search(r"ltime:\s*([\d\.]+[a-zµns]+)", label)
    if m:
        return parse_time_to_seconds(m.group(1))
    return 0.0


def accumulate_node_times(subgraph) -> float:
    """Sum node times recursively within a subgraph."""
    total = 0.0
    for node in subgraph.get_nodes():
        label = node.get("label")
        if label:
            total += extract_time_from_label(label)
    for nested in subgraph.get_subgraphs():
        total += accumulate_node_times(nested)
    return total


def get_label_safe(subgraph):
    """Access subgraph label robustly (works even for nested clusters)."""
    # pydot stores raw attributes under .obj_dict['attributes']
    attrs = subgraph.obj_dict.get("attributes", {})
    if "label" in attrs:
        return attrs["label"].strip('"')
    # fallback: try normal accessor
    return subgraph.get("label") or ""


def find_table_subgraphs(graph):
    """Recursively collect all subgraphs whose label begins with 'table:'"""
    found = []

    def recurse(sg):
        label = get_label_safe(sg)
        if label.startswith("table:"):
            found.append(sg)
        for nested in sg.get_subgraphs():
            recurse(nested)

    recurse(graph)
    return found


def describe_graph(dot_path: str):
    with yaspin(text="Describing graph...", color="cyan") as spinner:
        graphs = pydot.graph_from_dot_file(dot_path)
        if not graphs:
            raise ValueError(f"No graph found in {dot_path}")
        spinner.ok("✅ Graph loaded successfully")
    graph = graphs[0]

    table_subgraphs = find_table_subgraphs(graph)
    print(f"Found {len(table_subgraphs)} table subgraphs.\n")

    totals = {}
    for sg in table_subgraphs:
        label = get_label_safe(sg)
        name_match = re.search(r"table:\s*(T\d+)", label)
        name = name_match.group(1) if name_match else label
        total_time = accumulate_node_times(sg)
        totals[name] = total_time
        print(f"{name}: {total_time:.6f} seconds")

    return totals


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=str)
    parser.add_argument("--update-pattern", required=True, type=str)
    args = parser.parse_args()
    print(f"Generating updates for pipeline config: {args.config}")
    pipeline_config = parse_yml_config(args.config)

    random.seed(pipeline_config.params.seed)

    # the callback table is the last table that gets rule updates
    pipeline_name_snake = f"{str(pipeline_config.name).replace('-', '_')}_{args.update_pattern}"
    circuit_config = get_circuit_configuration(
        pipeline_name_snake, pipeline_config, args.update_pattern, env=None
    )
    callback_table_id = sorted(circuit_config.add_ruleset_tables_to_wcs_to_fields.keys())[-1]
    cb_table = f"T{callback_table_id}"

    profiles_path = pipeline_config.params.build.profiles.path
    init_profile_path = os.path.join(
        profiles_path,
        pipeline_config.name,
        args.update_pattern,
        pipeline_config.params.build.profiles.init,
    )
    init_profile_path = os.path.join(init_profile_path, os.listdir(init_profile_path)[0], "0.dot")
    insert_profile_path = os.path.join(
        profiles_path,
        pipeline_config.name,
        args.update_pattern,
        pipeline_config.params.build.profiles.insert,
    )
    insert_profile_path = os.path.join(
        insert_profile_path, os.listdir(insert_profile_path)[0], "0.dot"
    )
    delete_profile_path = os.path.join(
        profiles_path,
        pipeline_config.name,
        args.update_pattern,
        pipeline_config.params.build.profiles.delete,
    )
    delete_profile_path = os.path.join(
        delete_profile_path, os.listdir(delete_profile_path)[0], "0.dot"
    )

    print("────────────────────────────────────────────────────────────────────────────────────")
    print("Initial circuit graph profile:")
    init_totals = describe_graph(init_profile_path)
    init_grand = sum(init_totals.values())
    print(f"\nTotal across all tables: {init_grand:.6f} seconds")
    print("────────────────────────────────────────────────────────────────────────────────────")
    print("Insert updates circuit graph profile:")
    insert_totals = describe_graph(insert_profile_path)
    insert_grand = sum(insert_totals.values())
    print(f"\nTotal across all tables: {insert_grand:.6f} seconds")
    print("────────────────────────────────────────────────────────────────────────────────────")
    print("Delete updates circuit graph profile:")
    delete_totals = describe_graph(delete_profile_path)
    delete_grand = sum(delete_totals.values())
    print(f"\nTotal across all tables: {delete_grand:.6f} seconds")
    print("────────────────────────────────────────────────────────────────────────────────────")

    # get time-to-update (TTU) for whole-circuit insertions and deletions in ms
    ttu_insert = (insert_grand - init_grand) * 1000
    ttu_delete = (delete_grand - insert_grand) * 1000
    ttu_update_average = (ttu_insert + ttu_delete) / 2
    print(f"Time-to-Update (TTU) for insertions: {ttu_insert:.2f} ms")
    print(f"Time-to-Update (TTU) for deletions: {ttu_delete:.2f} ms")
    print(f"Average Time-to-Update (TTU) for updates: {ttu_update_average:.2f} ms")
    print("────────────────────────────────────────────────────────────────────────────────────")

    # get time-to-update (TTU) for insertions and deletions with early evictions in ms
    ttu_insert_early = (insert_totals[cb_table] - init_totals[cb_table]) * 1000
    ttu_delete_early = (delete_totals[cb_table] - insert_totals[cb_table]) * 1000
    ttu_update_early_average = (ttu_insert_early + ttu_delete_early) / 2
    print(f"Callback table: {cb_table}")
    print(f"Time-to-Update (TTU) for insertions with early evictions: {ttu_insert_early:.2f} ms")
    print(f"Time-to-Update (TTU) for deletions with early evictions: {ttu_delete_early:.2f} ms")
    print(
        f"Average Time-to-Update (TTU) for updates with early evictions: {ttu_update_early_average:.2f} ms"
    )
    print("────────────────────────────────────────────────────────────────────────────────────")


if __name__ == "__main__":
    main()
