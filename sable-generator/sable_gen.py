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

from jinja2 import Environment, FileSystemLoader

from utils import get_circuit_configuration, parse_yml_config

from .sable_circuit_gen import get_circuit_build_func, get_circuit_imports
from .sable_main_gen import get_main_func, get_main_imports, get_main_timing_info_func


def get_copyright_header(circuit_config):
    # every generated Rust file starts with the project's copyright notice
    return circuit_config.env.get_template("copyright_header.j2").render()


def generate_circuit_code(circuit_config):
    copyright_header = get_copyright_header(circuit_config)
    circuit_imports = get_circuit_imports(circuit_config)
    circuit_build_func, circuit_guides = get_circuit_build_func(circuit_config)
    circuit_code = copyright_header + "\n\n" + circuit_imports + "\n\n" + circuit_build_func
    # print(circuit_code)
    return circuit_code, circuit_guides


def generate_main_code(circuit_config, circuit_guides):
    copyright_header = get_copyright_header(circuit_config)
    main_imports = get_main_imports(circuit_config)
    main_timing_info_func = get_main_timing_info_func(circuit_config)
    main_func = get_main_func(circuit_config, circuit_guides)
    main_code = (
        copyright_header
        + "\n\n"
        + main_imports
        + "\n\n"
        + main_timing_info_func
        + "\n\n"
        + main_func
    )
    # print(main_code)
    return main_code


def write_code_to_file(code, file_name, args):
    os.makedirs(os.path.dirname(file_name), exist_ok=True)
    with open(file_name, "w") as f:
        f.write(code)
    if args.format:
        # call formatter
        subprocess.run(["cargo", "+nightly", "fmt", "--", file_name], check=True)
    print(f"Generated code in {file_name}")


def generate_circuit_and_main_code(pipeline_config, args):
    update_pattern = str(args.update_pattern)
    pipeline_name_snake = f"{str(pipeline_config.name).replace('-', '_')}_{update_pattern}"
    pipeline_name_kebab = f"{str(pipeline_config.name).replace('-', '-')}-{update_pattern}"
    env = Environment(loader=FileSystemLoader(pipeline_config.params.jinja_templates_path))

    # get a circuit configuration object that we'll pass around all over the place
    circuit_config = get_circuit_configuration(
        pipeline_name_snake, pipeline_config, update_pattern, env
    )
    circuit_code, circuit_guides = generate_circuit_code(circuit_config)
    main_code = generate_main_code(circuit_config, circuit_guides)

    # circuit is in snake_case
    circuit_file_name = f"src/circuits/{pipeline_name_snake}.rs"
    write_code_to_file(circuit_code, circuit_file_name, args)

    # main is in kebab-case
    main_file_name = f"src/bin/{pipeline_name_kebab}.rs"
    write_code_to_file(main_code, main_file_name, args)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=str)
    parser.add_argument("--update-pattern", required=True, type=str)
    parser.add_argument("--format", action="store_true", default=False)
    args = parser.parse_args()
    pipeline_config = parse_yml_config(args.config)
    generate_circuit_and_main_code(pipeline_config, args)


if __name__ == "__main__":
    main()
