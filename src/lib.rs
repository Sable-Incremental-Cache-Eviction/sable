// ***************************************************************************
//
// Copyright 2026 Annus Zulfiqar (University of Michigan)
//                Ben Pfaff (Feldera)
//                Gianni Antichi (Politecnico di Milano)
//                Muhammad Shahbaz (University of Michigan)
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.
//
// ***************************************************************************

// Include auto-generated circuit modules
// The build.rs script scans src/circuits/ and generates module declarations
#![allow(non_snake_case)]
#[allow(dead_code)]
pub mod circuits {
    include!(concat!(env!("OUT_DIR"), "/circuits_mod.rs"));
}

// Hand-written modules
pub mod data_loader;
pub mod types;
