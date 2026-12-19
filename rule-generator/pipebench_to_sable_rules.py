#!/usr/bin/env python3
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
import csv
import ipaddress
import os
import random
import re
import shutil
from collections import defaultdict
from typing import Dict, List, Mapping, Set, Tuple

from utils import parse_yml_config


def is_port_wildcarded(port_str: str) -> bool:
    # Empty means wildcard
    if not port_str:
        return True
    # Masked wildcard 0/0 (hex or dec)
    if "/" in port_str:
        base, mask = port_str.split("/", 1)
        base = base.strip().lower()
        mask = mask.strip().lower()
        if base in ("0", "0x0") and mask in ("0", "0x0"):
            return True
    return False


def _is_all_zero_mac(mac_str: str) -> bool:
    parts = mac_str.split(":")
    if len(parts) != 6:
        return False
    try:
        return all(int(p, 16) == 0 for p in parts)
    except ValueError:
        return False


def is_ip_wildcarded(ip_str: str) -> bool:
    """
    Wildcard ONLY if empty OR prefix length == 0.
    Bare '0.0.0.0' is a concrete address, not wildcard.
    """
    if not ip_str:
        return True
    if "/" in ip_str:
        _ip_part, prefix = ip_str.split("/", 1)
        prefix = prefix.strip()
        try:
            return int(prefix) == 0
        except ValueError:
            return False
    return False


def is_ethernet_wildcarded(mac_str: str) -> bool:
    """
    Wildcard ONLY if empty OR mask is all zeros.
    Unmasked 00:00:00:00:00:00 is concrete (not wildcard).
    """
    if not mac_str:
        return True
    mac_str = mac_str.strip().lower()
    if "/" in mac_str:
        _base, mask = mac_str.split("/", 1)
        mask = mask.strip()
        return _is_all_zero_mac(mask)
    return False


def port_to_int(port_str: str) -> str:
    """
    Converts decimal or hex (0xNN) to decimal string.
    Handles masked 'base/mask' and treats 0/0 as wildcard (blank).
    """
    if not port_str:
        return ""
    if "/" in port_str:
        base, mask = port_str.split("/", 1)
        base = base.strip().lower()
        mask = mask.strip().lower()
        if base in ("0", "0x0") and mask in ("0", "0x0"):
            return ""
        try:
            return str(int(base, 16) if base.startswith("0x") else int(base))
        except ValueError:
            return ""
    try:
        return str(int(port_str, 16) if port_str.startswith("0x") else int(port_str))
    except ValueError:
        return ""


def split_pairs_preserving_parens(s: str) -> List[str]:
    """
    String examples in Openflow rules that OVS outputs:

    priority=0 actions=resubmit(,1)
    table=1, priority=15065,dl_src=fa:16:3e:a8:0b:a9 actions=resubmit(,2)
    table=1, priority=0 actions=resubmit(,2)
    table=5, priority=15068,tcp,nw_src=24.143.42.51,nw_dst=209.13.8.243,tp_src=445,tp_dst=59737 actions=resubmit(,6)

    They can all be split into table, match, action because that's how spaces are placed in the pretty print!
    """
    if "table" not in s:
        s = "table=0, " + s

    split_pairs = s.split(" ")
    # this must give table, match, action
    assert len(split_pairs) == 3
    match_split_pairs = split_pairs[1].split(",")
    return [split_pairs[0]] + match_split_pairs + [split_pairs[2]]


# Exclude from wildcard-combination identity:
# - 'actions' (not a match constraint)
# - 'dl_type' (per your instruction)
SKIP_COMBO_FIELDS: Set[str] = {"actions", "dl_type"}


def _parse_table_id(raw: str) -> int:
    raw = raw.strip()
    if raw.isdigit():
        return int(raw)
    m = re.search(r"(\d+)", raw)
    return int(m.group(1)) if m else 0


def parse_complete_rule(rule_line: str) -> Tuple[int, Set[str], Dict[str, str]]:
    """
    Returns (table_id, fields_used_for_wildcard_combination, field_values_dict)
    field_values_dict contains raw strings for the fields found (including 'table' and 'actions' if present).
    """
    rule_line = rule_line.strip()
    field_pairs = split_pairs_preserving_parens(rule_line)
    fields: Set[str] = set()
    field_values: Dict[str, str] = {}
    table_id: int = 0  # default if missing

    for pair in field_pairs:
        if "=" not in pair:
            # tokens like 'ip' (OVS shorthand) have no '='; ignore
            if "tcp" in pair:
                fields.add("nw_proto")
                field_values["nw_proto"] = "6"
            elif "udp" in pair:
                fields.add("nw_proto")
                field_values["nw_proto"] = "17"
            continue
        field_name, field_value = [p.strip() for p in pair.split("=", 1)]
        field_values[field_name] = field_value

        if field_name == "table":
            table_id = _parse_table_id(field_value)
            # table is not part of wildcard identity
            continue

        if field_name in SKIP_COMBO_FIELDS:
            continue

        # Skip wildcarded matches (they don't constrain the flow)
        if field_name in ("tp_src", "tp_dst") and is_port_wildcarded(field_value):
            continue
        if field_name in ("nw_src", "nw_dst") and is_ip_wildcarded(field_value):
            continue
        if field_name in ("dl_src", "dl_dst") and is_ethernet_wildcarded(field_value):
            continue

        # IP fields: include prefix length in the combination key when present
        if field_name in ("nw_src", "nw_dst") and "/" in field_value:
            wildcard_length = field_value.split("/")[-1].strip()
            fields.add(f"{field_name}/{wildcard_length}")
        else:
            # For other fields (e.g., nw_proto, priority, tp_src/dst if not wildcard): include the name
            fields.add(field_name)

    # Ensure 'table' is present in field_values for CSV even if missing
    if "table" not in field_values:
        field_values["table"] = str(table_id)

    return table_id, fields, field_values


def analyze_ruleset(file_path):
    table_id_and_tuple_to_rules = defaultdict(list)

    try:
        with open(file_path, "r") as file:
            # read all lines into a list
            lines = file.readlines()
    except FileNotFoundError:
        print(f"Error: File '{file_path}' not found.")
        return defaultdict(list)
    except Exception as e:
        print(f"Error reading file: {e}")
        return defaultdict(list)

    for line_num, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        table_id, fields, field_values = parse_complete_rule(line)
        if not fields:
            print(f"Warning: No valid fields found in line {line_num}: {line}")
            continue
        key = (table_id, tuple(sorted(fields)))
        table_id_and_tuple_to_rules[key].append(field_values)

    # sort the whole list by table IDs
    sorted_table_id_and_tuple_to_rules = sorted(
        table_id_and_tuple_to_rules.items(), key=lambda x: x[0]
    )
    # sort the combo in each key, not the rules
    sorted_table_id_and_tuple_to_rules = {
        (table_id, tuple(sorted(combo))): rules
        for (table_id, combo), rules in sorted_table_id_and_tuple_to_rules
    }

    return sorted_table_id_and_tuple_to_rules


def parse_action(act_str: str) -> Tuple[str, str]:
    """
    Normalize action into (action, action_param).
    - output:*   -> ('output', '1')    # per your requirement
    - resubmit(,N) / resubmit(X,N) / resubmit(N) -> ('resubmit', N)
    - other      -> (lowercased_keyword, '')
    """
    s = act_str.strip().lower()
    # output:...  (port label/number is ignored; param fixed to 1)
    if s.startswith("output"):
        return "output", "2"

    # resubmit(...)
    if s.startswith("resubmit"):
        # extract inside parentheses, if any
        m = re.search(r"\((.*?)\)", s)
        if m:
            inside = m.group(1)
            # split by comma (there may be empty slots), take the last numeric
            parts = [p.strip() for p in inside.split(",")]
            for p in reversed(parts):
                if p.isdigit():
                    return "resubmit", p
        # fallback: trailing digits
        m2 = re.search(r"(\d+)\s*$", s)
        if m2:
            return "resubmit", m2.group(1)
        return "resubmit", ""

    # default: pass through the raw action keyword (no param)
    head = re.split(r"[:(]", s, 1)[0]
    return head, ""


CSV_HEADER = [
    "id",
    "table",
    "dl_src",
    "dl_dst",
    "nw_src",
    "nw_src_pfx",
    "nw_dst",
    "nw_dst_pfx",
    "tp_src",
    "tp_dst",
    "nw_proto",
    "actions",
    "action_param",
    "priority",
    "weight",
]

WILDCARD_COMBINATIONS_HEADER = ["table", "wildcard", "rules", "fields"]


# Column indices:
# 0:id 1:table 2:dl_src_* 3:dl_dst_* 4:nw_src 5:nw_src_pfx
# 6:nw_dst 7:nw_dst_pfx 8:tp_src 9:tp_dst 10:nw_proto
# 11:action 12:action_param 13:priority 14:weight
def convert_rule_to_csv_format(rule_values: Mapping[str, str], rule_id: int) -> List[str]:
    row = [""] * len(CSV_HEADER)
    row[0] = str(rule_id)

    # table
    table_val = rule_values.get("table", "0")
    try:
        row[1] = str(int(table_val))
    except ValueError:
        m = re.search(r"(\d+)", str(table_val))
        row[1] = m.group(1) if m else "0"

    # dl_src -> 6 bytes
    if "dl_src" in rule_values:
        mac_bytes = rule_values["dl_src"]
        row[2] = mac_bytes

    # dl_dst -> 6 bytes
    if "dl_dst" in rule_values:
        mac_bytes = rule_values["dl_dst"]
        row[3] = mac_bytes

    # nw_src -> int + prefix
    if "nw_src" in rule_values:
        ip_str = rule_values["nw_src"].split("/")[0]
        row[4] = int(ipaddress.IPv4Address(ip_str))
        if "/" in rule_values["nw_src"]:
            row[5] = rule_values["nw_src"].split("/")[1].strip()
        else:
            row[5] = "32"

    # nw_dst -> int + prefix
    if "nw_dst" in rule_values:
        ip_str = rule_values["nw_dst"].split("/")[0]
        row[6] = int(ipaddress.IPv4Address(ip_str))
        if "/" in rule_values["nw_dst"]:
            row[7] = rule_values["nw_dst"].split("/")[1].strip()
        else:
            row[7] = "32"

    # ports
    if "tp_src" in rule_values:
        row[8] = port_to_int(rule_values["tp_src"])
    if "tp_dst" in rule_values:
        row[9] = port_to_int(rule_values["tp_dst"])

    # nw_proto
    if "nw_proto" in rule_values:
        row[10] = rule_values["nw_proto"]

    # action
    if "actions" in rule_values:
        act, param = parse_action(rule_values["actions"])
        row[11] = act
        row[12] = param

    # priority
    if "priority" in rule_values:
        row[13] = rule_values["priority"]

    # weight
    row[14] = "1"

    return row


def generate_csv_files(table_id_and_tuple_to_rules, tables_to_tuples_to_indices, output_dir):
    """
    Writes CSVs named t{table}_wc{index}.csv.
    wc numbering restarts for each table, ordering combos alphabetically by their tuple.
    """
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir)

    random_rule_id = None
    for table_id, tuples_to_indices in tables_to_tuples_to_indices.items():
        for combo, wc_index in tuples_to_indices.items():
            # help with updates receiving the whole set of indices!!!
            if (table_id, combo) not in table_id_and_tuple_to_rules:
                continue
            rules = table_id_and_tuple_to_rules[(table_id, combo)]
            filename = f"t{table_id}_wc{wc_index}.csv"
            filepath = os.path.join(output_dir, filename)
            with open(filepath, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(CSV_HEADER)
                for rv in rules:
                    # generate 32-bit random number
                    random_rule_id = random.randint(0, 2**32 - 1)
                    row = convert_rule_to_csv_format(rv, random_rule_id)
                    writer.writerow(row)

    # generate a single CSV file containing the per-table wildcard combinations
    with open(os.path.join(output_dir, "per_table_wcs.csv"), "w") as f:
        writer = csv.writer(f)
        writer.writerow(WILDCARD_COMBINATIONS_HEADER)
        for (table_id, combo), rules in table_id_and_tuple_to_rules.items():
            wc_idx = tables_to_tuples_to_indices[table_id][combo]
            fields_str = "-".join(combo) if combo else "(no fields)"
            writer.writerow([table_id, wc_idx, len(rules), fields_str])
    print(f"Wildcard combinations written to {os.path.join(output_dir, 'per_table_wcs.csv')}")


def print_analysis_results(table_id_and_tuple_to_rules, tables_to_tuples_to_indices=None):
    if not table_id_and_tuple_to_rules:
        print("No valid rules found.")
        return

    print("\n" + "=" * 60)
    print("WILDCARD COMBINATION ANALYSIS BY TABLE")
    print("=" * 60)

    tables_to_wcs_to_fields = defaultdict(lambda: defaultdict(list))
    for (table_id, combo), rules in table_id_and_tuple_to_rules.items():
        tables_to_wcs_to_fields[table_id][combo] = rules

    # base ruleset will create this and update will consume it
    are_updates = tables_to_tuples_to_indices is not None
    if not are_updates:
        tables_to_tuples_to_indices = defaultdict(dict)

    for table_id in sorted(tables_to_wcs_to_fields.keys()):
        print(f"\nTable {table_id}")
        print(f"{'WC':<6} {'Rules':<6} {'Fields'}")
        print("-" * 60)
        if are_updates:
            max_idx = (
                max(tables_to_tuples_to_indices[table_id].values())
                if tables_to_tuples_to_indices[table_id]
                else 0
            )
            wc_idx = max_idx + 1
        else:
            wc_idx = 1
        for combo, rules in tables_to_wcs_to_fields[table_id].items():
            fields_str = ", ".join(combo) if combo else "(no fields)"
            # if this combo is not in the index, add it
            if are_updates:
                if combo not in tables_to_tuples_to_indices[table_id]:
                    # in this case, increment the running wildcard count
                    tables_to_tuples_to_indices[table_id][combo] = wc_idx
                    wc_idx += 1
                else:
                    # tuple exists already.. keep the same wc_idx
                    pass
            else:
                tables_to_tuples_to_indices[table_id][combo] = wc_idx
                wc_idx += 1

            # get the actual wildcard index to print (should always exist at this point)
            actual_idx = tables_to_tuples_to_indices[table_id][combo]
            print(f"wc{actual_idx:<4} {len(rules):<6} {fields_str}")

    # Global stats
    print("\n" + "=" * 60)
    print("GLOBAL STATISTICS")
    print("=" * 60)

    grand_total = sum(len(rules) for rules in table_id_and_tuple_to_rules.values())
    print(f"Total rules analyzed: {grand_total}")
    print(f"Total unique (table, wildcard) groups: {len(tables_to_wcs_to_fields)}")

    return tables_to_wcs_to_fields, tables_to_tuples_to_indices


def partition_rules_by_tables(ruleset, output_dir, tables_to_tuples_to_indices=None):
    print("Openflow Ruleset Wildcard Combination Analyzer (per-table)")
    print("=" * 60)
    print()

    table_id_and_tuple_to_rules = analyze_ruleset(ruleset)
    tables_to_wcs_to_fields, tables_to_tuples_to_indices = print_analysis_results(
        table_id_and_tuple_to_rules, tables_to_tuples_to_indices
    )
    # for table_id, wcs_to_rules in tables_to_wcs_to_fields.items():
    #     for combo, rules in wcs_to_rules.items():
    #         print(
    #             f"table = {table_id}, "
    #             f"wc{tables_to_tuples_to_indices[table_id][combo]} = {combo}, "
    #             f"rules = {len(rules)}"
    #         )

    if output_dir:
        print("\n" + "=" * 60)
        print("GENERATING PIPEBENCH RULESETS FOR FELDERA'S DBSP (per-table)")
        print("=" * 60)
        generate_csv_files(table_id_and_tuple_to_rules, tables_to_tuples_to_indices, output_dir)
        print(f"\nCSV files generated in: {output_dir}")
    else:
        print("\n" + "=" * 60)
        print("CSV GENERATION SKIPPED")
        print("=" * 60)
        print("No output directory specified. Use --output-dir to generate CSV files.")

    return tables_to_tuples_to_indices


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    ruleset_config = parse_yml_config(args.config)

    random.seed(ruleset_config.params.seed)

    updates_dir = ruleset_config.params.build.updates.path
    output_dir = ruleset_config.params.build.rules.path
    base_ruleset_name = ruleset_config.params.build.base_ruleset_name
    add_ruleset_name = ruleset_config.params.build.add_ruleset_name

    # list all update patterns covered in the updates output directory
    # Iterate in config (YAML) order, which is the order the updates generator
    # created these directories. Both sorted() and raw os.listdir() order give a
    # different RNG stream per pattern and therefore different rule/packet ids.
    _on_disk = set(os.listdir(updates_dir))
    for update_pattern in [_p for _p in ruleset_config.update_patterns if _p in _on_disk]:
        print(f"Processing update pattern: {update_pattern}")
        # process the base dataset
        inner_path = os.path.join(update_pattern, f"{base_ruleset_name}.ovs")
        base_ruleset = os.path.join(updates_dir, inner_path)
        base_ruleset_output_dir = os.path.join(output_dir, update_pattern, base_ruleset_name)
        print(f"Pipeline: {ruleset_config.name} -- Analyzing file: {inner_path}")
        # the base ruleset will return indices it has assigned to wildcards
        tables_to_tuples_to_indices = partition_rules_by_tables(
            base_ruleset, base_ruleset_output_dir
        )
        # process the update dataset
        inner_path = os.path.join(update_pattern, f"{add_ruleset_name}.ovs")
        update_ruleset = os.path.join(updates_dir, inner_path)
        update_ruleset_output_dir = os.path.join(output_dir, update_pattern, add_ruleset_name)
        print(f"Pipeline: {ruleset_config.name} -- Analyzing file: {inner_path}")
        # the update ruleset will use the same indices and extend if new wcs are found
        _ = partition_rules_by_tables(
            update_ruleset, update_ruleset_output_dir, tables_to_tuples_to_indices
        )


if __name__ == "__main__":
    main()
