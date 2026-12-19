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

from utils import parse_yml_config

from .sable_gen import generate_circuit_and_main_code


def generate_all_code(pipeline_config, args):
    for update_pattern in pipeline_config.update_patterns:
        print(f"[{pipeline_config.name}] Generating code for update pattern: {update_pattern}")
        args.update_pattern = update_pattern
        generate_circuit_and_main_code(pipeline_config, args)
        print("──────────────────────────────────────────────────────────────────────")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=str)
    parser.add_argument("--format", action="store_true", default=False)
    args = parser.parse_args()
    pipeline_config = parse_yml_config(args.config)
    generate_all_code(pipeline_config, args)
