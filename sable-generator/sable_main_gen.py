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

def get_main_imports(circuit_config):
    return circuit_config.env.get_template("main_imports.j2").render(
        pipeline_name=circuit_config.pipeline_name,
    )


def get_main_timing_info_func(circuit_config):
    return circuit_config.env.get_template("main_timing_info_func.j2").render()


def get_main_ruleset_path_declarations(circuit_config):
    ruleset_path_declarations = ""
    # base rulesets
    for table_id in circuit_config.base_ruleset_tables_to_wcs_to_fields:
        table_wcs = circuit_config.base_ruleset_tables_to_wcs_to_fields[table_id]
        for wildcard_id in table_wcs.keys():
            ruleset_path_declarations += f"let base_t{table_id}_wc{wildcard_id}_ruleset_path = "
            ruleset_path_declarations += (
                f'format!("{{}}/t{table_id}_wc{wildcard_id}.csv", base_ruleset_dir);\n'
            )
    # update rulesets
    for table_id in circuit_config.add_ruleset_tables_to_wcs_to_fields:
        table_wcs = circuit_config.add_ruleset_tables_to_wcs_to_fields[table_id]
        for wildcard_id in table_wcs.keys():
            ruleset_path_declarations += f"let update_t{table_id}_wc{wildcard_id}_ruleset_path = "
            ruleset_path_declarations += (
                f'format!("{{}}/t{table_id}_wc{wildcard_id}.csv", update_ruleset_dir);\n'
            )
    return ruleset_path_declarations


def get_main_load_base_rulesets(circuit_config):
    load_base_rulesets = ""
    # base rulesets
    for table_id in circuit_config.base_ruleset_tables_to_wcs_to_fields:
        table_wcs = circuit_config.base_ruleset_tables_to_wcs_to_fields[table_id]
        for wildcard_id in table_wcs.keys():
            load_base_rulesets += (
                f"let base_t{table_id}_wc{wildcard_id}_rules = "
                f"read_rules_from_csv(&base_t{table_id}_wc{wildcard_id}_ruleset_path, None)?;\n"
            )
    return load_base_rulesets


def get_main_load_update_rulesets(circuit_config):
    load_update_rulesets = ""
    # update rulesets
    for table_id in circuit_config.add_ruleset_tables_to_wcs_to_fields:
        table_wcs = circuit_config.add_ruleset_tables_to_wcs_to_fields[table_id]
        for wildcard_id in table_wcs.keys():
            load_update_rulesets += (
                f"let update_t{table_id}_wc{wildcard_id}_rules = "
                f"read_rules_from_csv(&update_t{table_id}_wc{wildcard_id}_ruleset_path, "
                f"Some({table_id}))?;\n"
            )
    return load_update_rulesets


def get_main_print_base_rulesets_counts(circuit_config):
    print_base_rulesets_counts = ""
    for table_id in circuit_config.base_ruleset_tables_to_wcs_to_fields:
        table_wcs = circuit_config.base_ruleset_tables_to_wcs_to_fields[table_id]
        for wildcard_id in table_wcs.keys():
            print_base_rulesets_counts += 'println!("Loaded {:>6} rule(s) '
            print_base_rulesets_counts += f'for base_t{table_id}_wc{wildcard_id}_rules", '
            print_base_rulesets_counts += f"base_t{table_id}_wc{wildcard_id}_rules.len());\n"
    return print_base_rulesets_counts


def get_main_print_update_rulesets_counts(circuit_config):
    print_update_rulesets_counts = ""
    for table_id in circuit_config.add_ruleset_tables_to_wcs_to_fields:
        table_wcs = circuit_config.add_ruleset_tables_to_wcs_to_fields[table_id]
        for wildcard_id in table_wcs.keys():
            print_update_rulesets_counts += 'println!("Loaded {:>6} update(s) '
            print_update_rulesets_counts += f'for update_t{table_id}_wc{wildcard_id}_rules", '
            print_update_rulesets_counts += f"update_t{table_id}_wc{wildcard_id}_rules.len());\n"
    return print_update_rulesets_counts


def _get_feeder_fields(fields):
    # handle only priority field
    assert len(fields) > 1
    # normal case
    some_field_set, rule_field_set, only_field_set = [], [], []
    for field in [field for field in fields if field != "priority"]:
        # handle prefix matching for IP addresses
        if "/" in field:
            assert "nw_src" in field or "nw_dst" in field
            field_name = field.split("/")[0]
            field_prefix = field.split("/")[1]
            some_field_set.append(f"Some({field_name})")
            rule_field_set.append(f"rule.{field_name}")
            only_field_set.append(field_name + ".with_prefix(" + field_prefix + ")")
        else:
            some_field_set.append(f"Some({field})")
            rule_field_set.append(f"rule.{field}")
            only_field_set.append(field)

    some_fields = ", ".join(some_field_set)
    rule_fields = ", ".join(rule_field_set)
    only_fields = ", ".join(only_field_set)
    if len(only_field_set) > 1:
        some_fields = f"({some_fields})"
        rule_fields = f"({rule_fields})"
        only_fields = f"({only_fields})"
    return some_fields, rule_fields, only_fields


def get_main_base_ruleset_feeders(circuit_config):
    base_ruleset_feeders = ""
    for table_id in circuit_config.pipeline_config.dag_adjacency.keys():
        base_ruleset_feeders += f"// Feeding base ruleset for Table {table_id}\n"
        table_wcs = circuit_config.total_tables_to_wcs_to_fields[table_id]
        for wildcard_id in table_wcs.keys():
            wc_fields = table_wcs[wildcard_id]
            # just priority? generate fully wildcarded ruleset feeder
            if len(wc_fields) == 1:
                assert wc_fields[0] == "priority"
                base_ruleset_feeders += circuit_config.env.get_template(
                    "main_base_ruleset_full_wildcard_feeder.j2"
                ).render(
                    table_id=table_id,
                    wildcard_id=wildcard_id,
                )
            else:  # generate ruleset feeder with specific fields
                some_fields, rule_fields, fields = _get_feeder_fields(wc_fields)
                base_ruleset_feeders += circuit_config.env.get_template(
                    "main_base_ruleset_feeder.j2"
                ).render(
                    table_id=table_id,
                    wildcard_id=wildcard_id,
                    some_fields=some_fields,
                    rule_fields=rule_fields,
                    fields=fields,
                )
            base_ruleset_feeders += "\n"
        # add spacing between table feeders
        base_ruleset_feeders += "\n"
    return base_ruleset_feeders


def get_main_update_ruleset_feeders(circuit_config, weight="INSERT"):
    update_ruleset_feeders = ""
    for table_id in circuit_config.add_ruleset_tables_to_wcs_to_fields:
        table_wcs = circuit_config.add_ruleset_tables_to_wcs_to_fields[table_id]
        update_ruleset_feeders += f"// Feeding {weight} updates to Table {table_id}\n"
        for wildcard_id in table_wcs.keys():
            wc_fields = table_wcs[wildcard_id]
            # this assertion must be true to preserve traversals in our design
            assert len(wc_fields) > 1
            some_fields, rule_fields, fields = _get_feeder_fields(wc_fields)
            update_ruleset_feeders += circuit_config.env.get_template(
                "main_update_ruleset_feeder.j2"
            ).render(
                table_id=table_id,
                wildcard_id=wildcard_id,
                some_fields=some_fields,
                rule_fields=rule_fields,
                fields=fields,
                weight=weight,
            )
            update_ruleset_feeders += "\n"
        # add spacing between table feeders
        update_ruleset_feeders += "\n"
    return update_ruleset_feeders


def get_main_func(circuit_config, circuit_guides):
    return circuit_config.env.get_template("main_func.j2").render(
        ruleset_path_declarations=get_main_ruleset_path_declarations(circuit_config),
        load_base_rulesets=get_main_load_base_rulesets(circuit_config),
        load_update_rulesets=get_main_load_update_rulesets(circuit_config),
        print_base_rulesets_counts=get_main_print_base_rulesets_counts(circuit_config),
        print_update_rulesets_counts=get_main_print_update_rulesets_counts(circuit_config),
        pipeline_name=circuit_config.pipeline_name,
        callback_table_id=circuit_guides["callback_table_id"],
        last_table_id=circuit_guides["last_table_id"],
        circuit_handles=circuit_guides["output_handles"],
        base_ruleset_feeders=get_main_base_ruleset_feeders(circuit_config),
        update_ruleset_insert_feeders=get_main_update_ruleset_feeders(circuit_config, "INSERT"),
        update_ruleset_delete_feeders=get_main_update_ruleset_feeders(circuit_config, "DELETE"),
    )
