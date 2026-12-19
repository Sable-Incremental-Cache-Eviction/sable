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
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ruleset", required=True, help="Path to the ruleset file")
    parser.add_argument("--show-table", required=True, type=int, help="Table ID")
    args = parser.parse_args()

    rules_per_table = defaultdict(list)
    # read the ruleset file
    with open(args.ruleset, "r") as f:
        ruleset = f.readlines()
        for rule in ruleset:
            # parse the rule
            rule = rule.strip()
            if not rule:
                continue
            if "table=" not in rule:
                rules_per_table[0].append(rule)
                continue
            table_id = int(rule.split("table=")[1].split(", ")[0])
            rules_per_table[table_id].append(rule)

    total_rules = 0
    for table_id, rules in rules_per_table.items():
        print(f"Table {table_id}: {len(rules)} rules")
        total_rules += len(rules)
    print("-" * 30)
    print(f"Total rules: {total_rules}")

    for this_rule in rules_per_table[args.show_table]:
        print(this_rule)


if __name__ == "__main__":
    main()
