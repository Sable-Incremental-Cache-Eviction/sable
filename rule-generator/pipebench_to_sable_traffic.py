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

"""
Traffic Trace → CSV Converter for Feldera's DBSP

Input: a text file where each non-empty line contains either:
  (A) exactly 8 comma-separated fields:
      dl_type, dl_src, dl_dst, protocol, nw_src, nw_dst, tp_src, tp_dst
  (B) OR an extra leading token (e.g., a packet index), followed by the 8 fields above.
      In this case the script will ignore all leading tokens and use the *last* 8 values.

Notes:
- dl_src/dl_dst are MAC addresses like "fa:16:3e:ba:60:a2"
- protocol is an integer (e.g., 6 for TCP)
- nw_src/nw_dst may be IPv4 integers or dotted-quad strings (e.g., "192.168.1.2")
- tp_src/tp_dst are integers (decimal or 0x-hex). Empty or invalid ports are written blank.

Output CSV header (fixed):
  id, table (omitted for packets; not applicable)
  -> For this tool:
     id, dl_src, dl_dst, nw_src, nw_dst, tp_src, tp_dst, nw_proto, weight
Where:
- id is a sequential 1-based counter across all rows
- dl_src_b*/dl_dst_b* are decimal byte values (0–255)
- nw_src, nw_dst are decimal IPv4 integers
- weight is always "1"
"""

import argparse
import csv
import os
import random
import sys
from typing import Tuple

from utils import parse_yml_config

HEADER = [
    "id",
    "dl_src",
    "dl_dst",
    "nw_src",
    "nw_dst",
    "tp_src",
    "tp_dst",
    "nw_proto",
    "weight",
]


def port_to_str(p: str) -> str:
    """Convert decimal or 0x-hex port to decimal string; blank on invalid/empty."""
    s = p.strip()
    if not s:
        return ""
    try:
        return str(int(s, 16)) if s.lower().startswith("0x") else str(int(s))
    except ValueError:
        return ""


def parse_line(line: str) -> Tuple[str, str, str, str, str, str, str, str]:
    """
    Return a tuple representing one packet,
    using the last 8 comma-separated tokens as:
      dl_type, dl_src, dl_dst, protocol, nw_src, nw_dst, tp_src, tp_dst
    We ignore dl_type in output but keep its position for robustness.
    """
    parts = [tok.strip() for tok in line.split(",") if tok.strip() != ""]
    if len(parts) < 8:
        raise ValueError("Too few fields")
    # take the last 8 fields to tolerate an extra leading index
    _, dl_src, dl_dst, nw_proto, nw_src, nw_dst, tp_src, tp_dst = parts[-8:]
    # return dl_src, dl_dst, nw_proto, \
    #     str(ipaddress.ip_address(int(nw_src))), \
    #     str(ipaddress.ip_address(int(nw_dst))), \
    #     port_to_str(tp_src), port_to_str(tp_dst)
    return (
        dl_src,
        dl_dst,
        nw_proto,
        int(nw_src),
        int(nw_dst),
        port_to_str(tp_src),
        port_to_str(tp_dst),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    ruleset_config = parse_yml_config(args.config)

    random.seed(ruleset_config.params.seed)

    traffic_input_dir = ruleset_config.params.openflow_ruleset.path
    updates_dir = ruleset_config.params.build.updates.path
    output_dir = ruleset_config.params.build.rules.path
    # list all fractions covered in the updates output directory
    # Iterate in config (YAML) order, which is the order the updates generator
    # created these directories. Both sorted() and raw os.listdir() order give a
    # different RNG stream per pattern and therefore different rule/packet ids.
    _on_disk = set(os.listdir(updates_dir))
    for update_pattern in [_p for _p in ruleset_config.update_patterns if _p in _on_disk]:
        print()
        print("=" * 60)
        print("GENERATING PIPEBENCH TRAFFIC FOR FELDERA'S DBSP")
        print("=" * 60)

        traffic_output_dir = os.path.join(output_dir, update_pattern)

        written = 0
        with open(
            os.path.join(traffic_output_dir, f"{ruleset_config.params.build.traffic_name}.csv"),
            "w",
        ) as outf:
            writer = csv.writer(outf)
            writer.writerow(HEADER)

            with open(
                os.path.join(
                    traffic_input_dir,
                    f"{ruleset_config.params.openflow_ruleset.traffic_name}.traffic",
                ),
                "r",
            ) as traffic_file:
                for line_num, raw in enumerate(traffic_file, 1):
                    # add special check for a cache size benchmark
                    if written >= 50000 and "benchmark_cache_size_50K" in update_pattern:
                        break
                    line = raw.strip()
                    if not line:
                        continue
                    try:
                        dl_src, dl_dst, nw_proto, nw_src, nw_dst, tp_src, tp_dst = parse_line(line)
                        # Build CSV row
                        row = [""] * len(HEADER)
                        row[0] = random.randint(0, 2**32 - 1)
                        # dl_src bytes
                        row[1] = dl_src
                        row[2] = dl_dst
                        row[3] = nw_src
                        row[4] = nw_dst
                        row[5] = tp_src
                        row[6] = tp_dst
                        row[7] = nw_proto
                        # weight
                        row[8] = "1"
                        writer.writerow(row)
                        written += 1

                    except Exception as e:
                        print(f"Warning: skipping line {line_num}: {e}", file=sys.stderr)
                        continue

        print(f"Wrote {written} rows to {os.path.join(traffic_output_dir, 'traffic.csv')}")


if __name__ == "__main__":
    main()
