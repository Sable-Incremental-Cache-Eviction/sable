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

import textwrap

from utils import fields_to_rust_types


def get_circuit_imports(circuit_config):
    return circuit_config.env.get_template("circuit_imports.j2").render()


def get_circuit_params(circuit_config):
    circuit_params = ""
    circuit_params += "\t// traffic input to T0\n"
    circuit_params += "\tZSetHandle<Packet>,\n"
    for table, wcs_to_fields in circuit_config.total_tables_to_wcs_to_fields.items():
        circuit_params += f"\t// T{table} streams\n"
        # rule streams
        for wc, fields in wcs_to_fields.items():
            circuit_params += f"\tIndexedZSetHandle<{fields_to_rust_types(fields)}, Rule>, "
            circuit_params += f"// T{table} WC{wc}\n"
        # output streams to all tables
        circuit_params += "\tOutputHandle<OrdZSet<Packet>>, "
        circuit_params += f"// T{table} output packet stream\n"
        next_tables = circuit_config.pipeline_config.dag_adjacency[table]
        if len(next_tables) > 1 or next_tables[0] == "out":
            for next_table in next_tables:
                circuit_params += "\tOutputHandle<OrdZSet<Packet>>, "
                # switch output is not the same as resubmission to another table
                if next_table == "out":
                    circuit_params += f"// T{table} output packets to switch port\n"
                else:
                    circuit_params += f"// T{table} output packets to T{next_table}\n"
    circuit_params += "\t// unified circuit output\n"
    circuit_params += "\tOutputHandle<OrdZSet<Packet>>, // unified circuit switch output\n"
    return circuit_params


def get_circuit_streams(circuit_config):
    # only the first table needs a packet stream input as shown above
    # others just have rules streams based on similar logic as we created parameters
    circuit_streams = ""
    for table_id in circuit_config.pipeline_config.dag_adjacency.keys():
        if table_id == 0:
            circuit_streams += f"\t// T{table_id} input packet stream\n"
            circuit_streams += (
                f"\tlet (t{table_id}_packets, t{table_id}_packet_handle) = "
                f"circuit.add_input_zset::<Packet>();\n"
            )
        circuit_streams += f"\t// T{table_id}: rule inputs\n"
        for wc, fields in circuit_config.total_tables_to_wcs_to_fields[table_id].items():
            circuit_streams += (
                f"\tlet (t{table_id}_wc{wc}_rules, t{table_id}_wc{wc}_handle) = "
                f"circuit.add_input_indexed_zset::<{fields_to_rust_types(fields)}, Rule>(); "
            )
            circuit_streams += f"// T{table_id} WC{wc}\n"
    return circuit_streams


def _get_field_set(fields):
    # handle only priority field
    if len(fields) > 1:
        # normal case
        field_set = []
        for field in [field for field in fields if field != "priority"]:
            # handle prefix matching for IP addresses
            if "/" in field:
                assert "nw_src" in field or "nw_dst" in field
                field_set.append(
                    "packet." + field.split("/")[0] + ".with_prefix(" + field.split("/")[1] + ")"
                )
            else:
                field_set.append("packet." + field)
        field_set = f"{', '.join(field_set)}"
        # wrap in parentheses if there are multiple fields
        if len(fields) > 2:
            field_set = f"({field_set})"
    else:  # only priority field
        assert fields[0] == "priority"
        field_set = "()"
    return field_set


def _get_previous_tables(circuit_config, table_id):
    prev_tables = []
    for prev_table_id in circuit_config.pipeline_config.dag_adjacency.keys():
        if table_id in circuit_config.pipeline_config.dag_adjacency[prev_table_id]:
            prev_tables.append(prev_table_id)
    assert len(prev_tables) > 0, f"Table {table_id} has no previous tables"
    return prev_tables


def _get_previous_table_packet_stream(circuit_config, prev_table_id, next_table_id):
    prev_table_next_tables = circuit_config.pipeline_config.dag_adjacency[prev_table_id]
    if len(prev_table_next_tables) == 1:
        return f"t{prev_table_id}_updated_packets"
    else:
        return f"t{prev_table_id}_updated_packets_to_t{next_table_id}"


def get_circuit_region_indexed_packet_streams(circuit_config, table_id):
    circuit_indexed_packet_streams = ""
    # only the tables after table 0 need this block
    if table_id != 0:
        circuit_indexed_packet_streams += f"\t// Packets to T{table_id}\n"
        # generate the input packet stream for this table
        prev_tables = _get_previous_tables(circuit_config, table_id)
        previous_table_packets = _get_previous_table_packet_stream(
            circuit_config, prev_tables[0], table_id
        )
        if len(prev_tables) > 1:
            for prev_table in prev_tables[1:]:
                another_previous_table_packets = _get_previous_table_packet_stream(
                    circuit_config, prev_table, table_id
                )
                previous_table_packets = (
                    f"{previous_table_packets}.plus(&{another_previous_table_packets})"
                )
        circuit_indexed_packet_streams += f"\tlet t{table_id}_packets = {previous_table_packets};\n"

    # generate the indexed packet streams for this table
    circuit_indexed_packet_streams += "\t// create indexed packet streams\n"
    table_wcs = circuit_config.total_tables_to_wcs_to_fields[table_id]
    for wc_id, fields in table_wcs.items():
        field_set = _get_field_set(fields)
        circuit_indexed_packet_streams += (
            f"\tlet t{table_id}_packets_indexed_wc{wc_id} = "
            f"t{table_id}_packets.map_index(|packet| {{({field_set}, *packet)}});\n"
        )
    return circuit_indexed_packet_streams


def get_circuit_region_join_indices(circuit_config, table_id):
    table_join_indices = ""
    for wc_index in circuit_config.total_tables_to_wcs_to_fields[table_id].keys():
        table_join_indices += circuit_config.env.get_template("circuit_join_index.j2").render(
            table_id=table_id,
            wc_index=wc_index,
        )
        table_join_indices += "\n"
    ind_table_join_indices = textwrap.indent(table_join_indices, prefix="\t")
    return ind_table_join_indices


def get_circuit_region_join_union(circuit_config, table_id):
    table_join_union = ""
    table_join_union += f"let t{table_id}_all_matches = t{table_id}_wc1_matches"
    table_wcs = circuit_config.total_tables_to_wcs_to_fields[table_id]
    for wc_id, _fields in table_wcs.items():
        if wc_id == 1:
            continue
        table_join_union += f".plus(&t{table_id}_wc{wc_id}_matches)"
    table_join_union += ";"
    ind_table_join_union = textwrap.indent(table_join_union, prefix="\t")
    return ind_table_join_union


def get_circuit_region_filter_resubmit_and_output(circuit_config, table_id):
    table_filter_resubmit = ""
    next_tables = circuit_config.pipeline_config.dag_adjacency[table_id]
    # only needed if this is true
    if len(next_tables) < 2 and next_tables[0] != "out":
        return ""
    table_filter_resubmit += (
        "\t// Filter matches based on Resubmit and Output actions before applying UpdateMetadata\n"
    )
    for next_table in next_tables:
        if next_table == "out":
            table_filter_resubmit += circuit_config.env.get_template(
                "circuit_filter_switch_output.j2"
            ).render(
                table_id=table_id,
                output_port=2,  # TODO: get from config
            )
            table_filter_resubmit += "\n"
        else:
            table_filter_resubmit += circuit_config.env.get_template(
                "circuit_filter_resubmit.j2"
            ).render(
                table_id=table_id,
                next_table_id=next_table,
            )
            table_filter_resubmit += "\n"
    ind_table_filter_resubmit = textwrap.indent(table_filter_resubmit, prefix="\t")
    return ind_table_filter_resubmit


def get_circuit_region_apply_actions(circuit_config, table_id):
    table_apply_actions = ""
    next_tables = circuit_config.pipeline_config.dag_adjacency[table_id]
    if len(next_tables) < 2:
        if next_tables[0] == "out":
            table_apply_actions += circuit_config.env.get_template(
                "circuit_actions_to_output.j2"
            ).render(
                table_id=table_id,
            )
        else:
            table_apply_actions += circuit_config.env.get_template(
                "circuit_actions_no_resubmit.j2"
            ).render(
                table_id=table_id,
            )
        table_apply_actions += "\n"
    else:
        for next_table in next_tables:
            # switch output packets don't need updated metadata
            if next_table == "out":
                table_apply_actions += circuit_config.env.get_template(
                    "circuit_actions_to_output.j2"
                ).render(
                    table_id=table_id,
                )
            else:
                table_apply_actions += circuit_config.env.get_template(
                    "circuit_actions_with_resubmit.j2"
                ).render(
                    table_id=table_id,
                    next_table_id=next_table,
                )
            table_apply_actions += "\n"
    ind_table_apply_actions = textwrap.indent(table_apply_actions, prefix="\t")
    return ind_table_apply_actions


def get_circuit_region_outputs_with_callback(circuit_config, table_id, is_callback_table):
    table_outputs = []
    next_tables = circuit_config.pipeline_config.dag_adjacency[table_id]
    table_outputs.append(f"t{table_id}_updated_packets")

    if len(next_tables) > 1 or next_tables[0] == "out":
        for next_table in next_tables:
            if next_table == "out":
                table_outputs.append(f"t{table_id}_updated_packets_to_output")
            else:
                table_outputs.append(f"t{table_id}_updated_packets_to_t{next_table}")

    table_output_handles = ""

    # if filters for resubmits or output action happened,
    # declare a single output handle as well
    if len(next_tables) > 1 or next_tables[0] == "out":
        table_output_handles += (
            "// For backward compatibility, also create the original combined output\n"
        )
        # in configurations, switch output can only be the last entry in adjacency list
        if next_tables[0] == "out":
            table_output_handles += (
                f"let t{table_id}_updated_packets = t{table_id}_updated_packets_to_output.clone();"
            )
            table_output_handles += "\n"
        else:
            table_output_handles += f"let t{table_id}_updated_packets = "
            table_output_handles += f"t{table_id}_updated_packets_to_t{next_tables[0]}\n"
            for next_table in next_tables[1:]:
                if next_table == "out":
                    table_output_handles += f".plus(&t{table_id}_updated_packets_to_output)"
                else:
                    table_output_handles += f".plus(&t{table_id}_updated_packets_to_t{next_table})"
            table_output_handles += ";\n" if len(next_tables[1:]) else ""

    # declare table output
    table_output_handles += (
        f"\tlet t{table_id}_output_handle = t{table_id}_updated_packets.output();\n"
    )
    table_outputs.append(f"t{table_id}_output_handle")

    # if filters for resubmits happened, declare those table outputs too
    if len(next_tables) > 1 or next_tables[0] == "out":
        for next_table in next_tables:
            if next_table == "out":
                table_output_handles += (
                    f"\tlet t{table_id}_output_to_output_handle = "
                    f"t{table_id}_updated_packets_to_output.output();"
                )
                table_outputs.append(f"t{table_id}_output_to_output_handle")
            else:
                table_output_handles += (
                    f"\tlet t{table_id}_output_to_t{next_table}_handle = "
                    f"t{table_id}_updated_packets_to_t{next_table}.output();"
                )
                table_outputs.append(f"t{table_id}_output_to_t{next_table}_handle")
            table_output_handles += "\n"
    table_output_handles += "\n"

    # add callback if this is the last table receiving rule updates
    if is_callback_table:
        callback_code = circuit_config.env.get_template("circuit_callback.j2").render(
            callback_table_id=table_id,
        )
        table_output_handles += callback_code + "\n\n"

    # generate the outputs for the table region
    _table_output_handles = ", \n".join(table_outputs)
    table_output_handles += f"({_table_output_handles})"

    ind_table_output_handles = textwrap.indent(table_output_handles, prefix="\t")
    return ind_table_output_handles, _table_output_handles


def get_circuit_region(circuit_config, table_id, is_callback_table):
    table_packet_streams = get_circuit_region_indexed_packet_streams(circuit_config, table_id)
    table_join_indices = get_circuit_region_join_indices(circuit_config, table_id)
    table_join_union = get_circuit_region_join_union(circuit_config, table_id)
    table_filter_resubmit = get_circuit_region_filter_resubmit_and_output(circuit_config, table_id)
    table_apply_actions = get_circuit_region_apply_actions(circuit_config, table_id)
    table_outputs, table_params = get_circuit_region_outputs_with_callback(
        circuit_config, table_id, is_callback_table
    )
    circuit_region = circuit_config.env.get_template("circuit_region.j2").render(
        table_id=table_id,
        table_output_handles=table_params,
        table_packet_streams=table_packet_streams,
        table_join_indices=table_join_indices,
        table_join_union=table_join_union,
        table_filter_resubmit=table_filter_resubmit,
        table_apply_actions=table_apply_actions,
        table_outputs=table_outputs,
    )
    ind_circuit_region = textwrap.indent(circuit_region, prefix="\t")
    return ind_circuit_region


def get_unified_circuit_output_handle(circuit_config):
    unified_circuit_output_handle = ""
    unified_circuit_output_handle += "\t// unified circuit output\n"
    # collect all tables that send packets to an output port
    tables_to_switch_output = []
    for table_id in circuit_config.pipeline_config.dag_adjacency.keys():
        next_tables = circuit_config.pipeline_config.dag_adjacency[table_id]
        if "out" in next_tables:
            tables_to_switch_output.append(table_id)
    unified_circuit_output_handle += "let unified_circuit_output_handle = "
    unified_circuit_output_handle += f"t{tables_to_switch_output[0]}_updated_packets_to_output"
    for table_id in tables_to_switch_output[1:]:
        unified_circuit_output_handle += f".plus(&t{table_id}_updated_packets_to_output)"
    unified_circuit_output_handle += ".output();\n"
    return unified_circuit_output_handle


def get_circuit_output_handles(circuit_config):
    circuit_output_handles = ""
    # return input traffic handle
    circuit_output_handles += "\t// traffic input to T0\n"
    circuit_output_handles += "\tt0_packet_handle, \n"
    for table_id in circuit_config.pipeline_config.dag_adjacency.keys():
        # return table rule handles for each wildcard
        circuit_output_handles += f"// T{table_id} handles\n"
        table_wcs = circuit_config.total_tables_to_wcs_to_fields[table_id]
        for wc_id in table_wcs.keys():
            circuit_output_handles += f"\tt{table_id}_wc{wc_id}_handle, \n"
        # return table output handles
        circuit_output_handles += f"\tt{table_id}_output_handle, \n"
        next_tables = circuit_config.pipeline_config.dag_adjacency[table_id]
        # either multiple outputs are there or just one output to output port
        if len(next_tables) > 1 or next_tables[0] == "out":
            for next_table in next_tables:
                if next_table == "out":
                    circuit_output_handles += f"\tt{table_id}_output_to_output_handle, \n"
                else:
                    circuit_output_handles += f"\tt{table_id}_output_to_t{next_table}_handle, \n"
            circuit_output_handles += "\n"
    # return unified circuit output handle
    circuit_output_handles += "\tunified_circuit_output_handle, \n"
    return circuit_output_handles


def get_circuit_build_func(circuit_config):
    # get individual pieces
    circuit_params = get_circuit_params(circuit_config)
    circuit_streams = get_circuit_streams(circuit_config)
    # the callback table is the last table that gets rule updates
    callback_table_id = sorted(circuit_config.add_ruleset_tables_to_wcs_to_fields.keys())[-1]
    _circuit_regions = []
    for table_id in circuit_config.pipeline_config.dag_adjacency.keys():
        this_table_circuit_region = get_circuit_region(
            circuit_config, table_id, table_id == callback_table_id
        )
        _circuit_regions.append(this_table_circuit_region)
    unified_circuit_output_handle = get_unified_circuit_output_handle(circuit_config)
    circuit_output_handles = get_circuit_output_handles(circuit_config)

    # construct the circuit builder body
    circuit_regions = ""
    circuit_regions += "\n".join(_circuit_regions)

    # put it all together
    circuit_build_func = circuit_config.env.get_template("circuit_build_func.j2").render(
        pipeline_name=circuit_config.pipeline_name,
        callback_table_id=callback_table_id,
        circuit_in_outs=circuit_params,
        circuit_streams=circuit_streams,
        circuit_regions=circuit_regions,
        unified_circuit_output_handle=unified_circuit_output_handle,
        circuit_output_handles=circuit_output_handles,
    )

    # to guide main code generation later
    circuit_guides = {
        "output_handles": circuit_output_handles,
        "callback_table_id": callback_table_id,
        "last_table_id": list(circuit_config.pipeline_config.dag_adjacency.keys())[-1],
    }

    return circuit_build_func, circuit_guides
