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
import os
import random
from collections import defaultdict
from pathlib import Path

from utils import parse_yml_config


def read_ruleset(ruleset_path):
    """Parse the .ovs ruleset file and bucket rules by table=N."""
    tables_to_rules = defaultdict(list)
    with open(ruleset_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            table_id = 0
            if "table=" in line:
                try:
                    after = line.split("table=")[1]
                    table_id = int(after.split(",")[0].strip())
                except (IndexError, ValueError):
                    pass
            tables_to_rules[table_id].append(line)
    return dict(tables_to_rules)


def get_prefix_fallback_updates_count(table_id, strategy, tables_to_rules):
    table_rules = tables_to_rules[table_id]
    # strategy.prefix_covered_by_fallback is not empty
    if len(strategy.prefixes_covered_by_fallback) == 0:
        return {"total": table_rules, "updates": []}
    # in all our configurations, /32 (no prefix) is covered by something
    # with /24 or /16, so a check for '/' in rule should suffice
    fallback_rules = [rule for rule in table_rules if "/" in rule]
    # print("Fallback rules: ")
    # for rule in fallback_rules:
    #     print(f"  - {rule}")
    return {"total": table_rules, "updates": fallback_rules}


def get_resubmit_always_updates_count(table_id, strategy, tables_to_rules):
    # strategy.resubmit_to.table if not null and strategy.resubmit_to.always is true
    resubmit_to = strategy.resubmit_to
    table_rules = tables_to_rules[table_id]
    if resubmit_to.table != {} and resubmit_to.always:
        # always resubmit implies a lowest '0' priority rule exists with all
        # other rules that also resubmit to that same table
        resubmit_rules = [rule for rule in table_rules if "priority=0" not in rule]
        return {"total": table_rules, "updates": resubmit_rules}
    return {"total": table_rules, "updates": []}


def get_resubmit_possible_updates_count(table_id, strategy, tables_to_rules):
    # strategy.resubmit_to.table if not null and strategy.resubmit_to.always is false
    resubmit_to = strategy.resubmit_to
    table_rules = tables_to_rules[table_id]
    if resubmit_to.table != {} and not resubmit_to.always:
        # resubmit possible implies a lowest '0' priority rule exists with
        # some other rules that also resubmit to that same table. However, resubmissions
        # to some other tables are also happening so careful selection is needed
        resubmit_rules = [
            rule
            for rule in table_rules
            if (f"actions=resubmit(,{resubmit_to.table})" in rule and "priority=0" not in rule)
        ]
        # print(f"Table {table_id} resubmit rules:")
        # for rule in resubmit_rules:
        #     print(f"  - {rule}")
        return {"total": table_rules, "updates": resubmit_rules}
    return {"total": table_rules, "updates": []}


def get_output_always_updates_count(table_id, strategy, tables_to_rules):
    # strategy.output_to.port if not null and strategy.output_to.always is true
    output_to = strategy.output_to
    table_rules = tables_to_rules[table_id]
    if output_to.port != {} and output_to.always:
        # always output implies a lowest '0' priority rule exists with all
        # other rules that also output to that same port
        output_rules = [
            rule
            for rule in table_rules
            if "priority=0" not in rule and f"actions=output:{output_to.port}" in rule
        ]
        return {"total": table_rules, "updates": output_rules}
    return {"total": table_rules, "updates": []}


def show_updatable_rules(args, pipeline_config):
    print(f"Generating updates for pipeline config: {args.config}")

    ruleset_path = os.path.join(
        pipeline_config.params.openflow_ruleset.path,
        f"{pipeline_config.params.openflow_ruleset.ruleset_name}.ovs",
    )
    print(f"Reading ruleset from {ruleset_path}")
    tables_to_rules = read_ruleset(ruleset_path)

    print("--------------------------------")
    print("Original rules by table:")
    for t, rules in tables_to_rules.items():
        print(f"Table {t}: {len(rules)} rules")
    total_rules = sum(len(r) for r in tables_to_rules.values())
    print("--------------------------------")
    print(f"Total rules: {total_rules}")

    for table_id, strategy in pipeline_config.update_strategies.items():
        print(f"Table {table_id}:")
        pf_updates_count = get_prefix_fallback_updates_count(table_id, strategy, tables_to_rules)
        ra_updates_count = get_resubmit_always_updates_count(table_id, strategy, tables_to_rules)
        rp_updates_count = get_resubmit_possible_updates_count(table_id, strategy, tables_to_rules)
        oa_updates_count = get_output_always_updates_count(table_id, strategy, tables_to_rules)
        pf_updates_perc = len(pf_updates_count["updates"]) / total_rules * 100.0
        ra_updates_perc = len(ra_updates_count["updates"]) / total_rules * 100.0
        rp_updates_perc = len(rp_updates_count["updates"]) / total_rules * 100.0
        oa_updates_perc = len(oa_updates_count["updates"]) / total_rules * 100.0
        print(
            "\tPrefix fallback strategy updates count: "
            f"{len(pf_updates_count['updates'])} ({pf_updates_perc:.2f}%)"
        )
        print(
            "\tResubmit always strategy updates count: "
            f"{len(ra_updates_count['updates'])} ({ra_updates_perc:.2f}%)"
        )
        print(
            "\tResubmit possible strategy updates count: "
            f"{len(rp_updates_count['updates'])} ({rp_updates_perc:.2f}%)"
        )
        print(
            "\tOutput always strategy updates count: "
            f"{len(oa_updates_count['updates'])} ({oa_updates_perc:.2f}%)"
        )


UPDATE_PATTERNS = {
    "prefix_fallback": get_prefix_fallback_updates_count,
    "resubmit_always": get_resubmit_always_updates_count,
    "resubmit_possible": get_resubmit_possible_updates_count,
    "output_always": get_output_always_updates_count,
}


def generate_updates(args, pipeline_config):
    print(f"Generating updates for pipeline config: {args.config}")

    ruleset_path = os.path.join(
        pipeline_config.params.openflow_ruleset.path,
        f"{pipeline_config.params.openflow_ruleset.ruleset_name}.ovs",
    )
    print(f"Reading ruleset from {ruleset_path}")
    tables_to_rules = read_ruleset(ruleset_path)

    print("--------------------------------")
    print("Original rules by table:")
    for t, rules in tables_to_rules.items():
        print(f"Table {t}: {len(rules)} rules")
    total_rules = sum(len(r) for r in tables_to_rules.values())
    print("--------------------------------")
    print(f"Total rules: {total_rules}")

    for pattern, pattern_config in pipeline_config.update_patterns.items():
        pattern_table_id = pattern_config.table
        update_pattern_func = UPDATE_PATTERNS[pattern_config.strategy]
        updates_count = update_pattern_func(
            table_id=pattern_table_id,
            strategy=pipeline_config.update_strategies[pattern_table_id],
            tables_to_rules=tables_to_rules,
        )
        print(
            f"Pattern: {str.upper(pattern)} (Size: {pattern_config.size}),"
            f" Strategy: {pattern_config.strategy}, Table: {pattern_table_id}"
            f" -> updates: {len(updates_count['updates'])} "
            f"({len(updates_count['updates']) / total_rules * 100:.2f}% of total rules)"
        )

        # select update rules from this total set of eligible rules
        selected_update_rules = random.sample(updates_count["updates"], pattern_config.size)
        new_base_rules = []
        for table_id, rules in tables_to_rules.items():
            if table_id == pattern_table_id:
                this_table_base_rules = [r for r in rules if r not in selected_update_rules]
            else:
                this_table_base_rules = rules
            new_base_rules.extend(this_table_base_rules)

        output_dir = os.path.join(
            pipeline_config.params.build.updates.path,
            f"{pattern}",
        )
        write_rulesets(
            base_rules=new_base_rules,
            update_rules=selected_update_rules,
            output_dir=output_dir,
            base_ruleset_name=pipeline_config.params.build.base_ruleset_name,
            add_ruleset_name=pipeline_config.params.build.add_ruleset_name,
            delete_ruleset_name=pipeline_config.params.build.delete_ruleset_name,
        )


def write_rulesets(
    base_rules, update_rules, output_dir, base_ruleset_name, add_ruleset_name, delete_ruleset_name
):
    os.makedirs(output_dir, exist_ok=True)
    base_path = os.path.join(output_dir, f"{base_ruleset_name}.ovs")
    update_path = os.path.join(output_dir, f"{add_ruleset_name}.ovs")
    delete_path = os.path.join(output_dir, f"{delete_ruleset_name}.ovs")
    with open(base_path, "w") as f:
        for rule in base_rules:
            f.write(rule + "\n")
    with open(update_path, "w") as f:
        for rule in update_rules:
            f.write(rule + "\n")
    with open(delete_path, "w") as f:
        for rule in update_rules:
            # strip action from this rule
            rule = rule.split(" actions=")[0]
            f.write(rule + "\n")

    # Get last 3 path components (2 directories + filename)
    def get_last_n_levels(path, n=6):
        parts = Path(path).parts
        return str(Path(*parts[-n:]))

    print(f"Wrote base ruleset to {get_last_n_levels(base_path)}")
    print(f"Wrote update ruleset to {get_last_n_levels(update_path)}")
    print(f"Wrote delete ruleset to {get_last_n_levels(delete_path)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=str)
    parser.add_argument("--show-updatable-rules", action="store_true", default=False)
    args = parser.parse_args()

    pipeline_config = parse_yml_config(args.config)
    random.seed(pipeline_config.params.seed)

    if args.show_updatable_rules:
        show_updatable_rules(args, pipeline_config)
        return

    generate_updates(args, pipeline_config)


if __name__ == "__main__":
    main()
