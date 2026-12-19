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

import csv
import os
from collections import defaultdict

import yaml
from box import Box

MAP_FIELDS_TO_TYPE = {
    "dl_src": "EthernetAddress",
    "dl_dst": "EthernetAddress",
    "nw_src": "IPAddress",
    "nw_dst": "IPAddress",
    "tp_src": "Port",
    "tp_dst": "Port",
    "nw_proto": "Protocol",
    "priority": "()",
}


# the repository root: this file sits at the top of the repository
REPO_ROOT = os.path.dirname(os.path.abspath(__file__))


def parse_yml_config(config_file):
    with open(config_file, "r") as yml_file:
        config = yaml.safe_load(yml_file)
    boxed_configs = Box(config, default_box=True, box_int_keys=True)
    # config paths are relative to the repository root
    boxed_configs.params.project_root = REPO_ROOT
    boxed_configs.params.openflow_ruleset.path = os.path.join(
        boxed_configs.params.project_root, boxed_configs.params.openflow_ruleset.path
    )
    boxed_configs.params.build.updates.path = os.path.join(
        boxed_configs.params.project_root, boxed_configs.params.build.updates.path
    )
    boxed_configs.params.build.rules.path = os.path.join(
        boxed_configs.params.project_root, boxed_configs.params.build.rules.path
    )
    boxed_configs.params.build.profiles.path = os.path.join(
        boxed_configs.params.project_root, boxed_configs.params.build.profiles.path
    )
    return boxed_configs


class CircuitConfig:
    def __init__(
        self,
        pipeline_name,
        pipeline_config,
        update_pattern,
        total_tables_to_wcs_to_fields,
        base_ruleset_tables_to_wcs_to_fields,
        add_ruleset_tables_to_wcs_to_fields,
        env,
    ):
        self.pipeline_name = pipeline_name
        self.pipeline_config = pipeline_config
        self.update_pattern = update_pattern
        self.total_tables_to_wcs_to_fields = total_tables_to_wcs_to_fields
        self.base_ruleset_tables_to_wcs_to_fields = base_ruleset_tables_to_wcs_to_fields
        self.add_ruleset_tables_to_wcs_to_fields = add_ruleset_tables_to_wcs_to_fields
        self.env = env


def get_circuit_configuration(pipeline_name, pipeline_config, update_pattern, env):
    gen_ruleset_path = pipeline_config.params.build.rules.path
    base_ruleset_csv_path = os.path.join(
        gen_ruleset_path,
        update_pattern,
        pipeline_config.params.build.base_ruleset_name,
        "per_table_wcs.csv",
    )
    add_ruleset_csv_path = os.path.join(
        gen_ruleset_path,
        update_pattern,
        pipeline_config.params.build.add_ruleset_name,
        "per_table_wcs.csv",
    )

    base_ruleset_tables_to_wcs_to_fields = defaultdict(lambda: defaultdict(list))
    with open(base_ruleset_csv_path, "r") as f:
        next(f)  # skip header
        reader = csv.reader(f)
        for row in reader:
            table = int(row[0])
            wc = int(row[1])
            _rules = int(row[2])
            fields = row[3].split("-")
            base_ruleset_tables_to_wcs_to_fields[table][wc] = fields

    add_ruleset_tables_to_wcs_to_fields = defaultdict(lambda: defaultdict(list))
    with open(add_ruleset_csv_path, "r") as f:
        next(f)  # skip header
        reader = csv.reader(f)
        for row in reader:
            table = int(row[0])
            wc = int(row[1])
            _rules = int(row[2])
            fields = row[3].split("-")
            add_ruleset_tables_to_wcs_to_fields[table][wc] = fields

    total_tables_to_wcs_to_fields = defaultdict(lambda: defaultdict(list))
    for table, wcs_to_fields in base_ruleset_tables_to_wcs_to_fields.items():
        for wc, fields in wcs_to_fields.items():
            total_tables_to_wcs_to_fields[table][wc] = fields

    for table, wcs_to_fields in add_ruleset_tables_to_wcs_to_fields.items():
        for wc, fields in wcs_to_fields.items():
            if wc in total_tables_to_wcs_to_fields:
                # need this check to avoid [] != [some_fields] from default_dict
                if len(total_tables_to_wcs_to_fields[table][wc]) > 0:
                    # the wildcard should be the same if it appears in both
                    assert total_tables_to_wcs_to_fields[table][wc] == fields, (
                        f"Table {table}, WC {wc}:",
                        f"{total_tables_to_wcs_to_fields[table][wc]} != {fields}",
                    )
            total_tables_to_wcs_to_fields[table][wc] = fields

    # sort the total wildcards by tables and then by wildcards
    total_tables_to_wcs_to_fields = dict(
        sorted(total_tables_to_wcs_to_fields.items(), key=lambda x: x[0])
    )

    return CircuitConfig(
        pipeline_name,
        pipeline_config,
        update_pattern,
        total_tables_to_wcs_to_fields,
        base_ruleset_tables_to_wcs_to_fields,
        add_ruleset_tables_to_wcs_to_fields,
        env,
    )


def fields_to_rust_types(fields):
    clean_fields = [field.split("/")[0] for field in fields]
    non_priority = [f for f in clean_fields if f != "priority"]

    if len(non_priority) == 0:
        return MAP_FIELDS_TO_TYPE["priority"]  # "()"
    if len(non_priority) == 1:
        return MAP_FIELDS_TO_TYPE[non_priority[0]]
    return f"({', '.join(MAP_FIELDS_TO_TYPE[f] for f in non_priority)})"
