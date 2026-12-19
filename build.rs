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

// build.rs
// Auto-generates module declarations for circuit files in src/circuits/
use std::env;
use std::fs;
use std::io;
use std::path::Path;

fn main() {
    // Tell Cargo to rerun this build script if circuits directory changes
    println!("cargo:rerun-if-changed=src/circuits");

    // Get the output directory where we can write generated files
    let out_dir = env::var("OUT_DIR").expect("OUT_DIR should be set by Cargo");

    // Path to the circuits directory
    let circuits_dir = Path::new("src/circuits");

    // Generate the circuit modules
    match generate_circuit_modules(&circuits_dir, &out_dir) {
        Ok(_count) => {
            // Intentionally silent on success. Emitting `cargo:warning=` here put a
            // spurious warning at the top of every experiment log; build scripts
            // should reserve that channel for genuine problems.
        },
        Err(e) => {
            // A real failure: surface it through cargo's warning channel, which
            // reads build-script *stdout* (eprintln! would go unnoticed).
            println!("cargo:warning=Error generating circuit modules: {}", e);
            // Don't fail the build, just generate empty modules
            let empty = "// Error generating modules - circuits directory may not exist yet\n";
            let _ = fs::write(format!("{}/circuits_mod.rs", out_dir), empty);
        },
    }
}

fn generate_circuit_modules(circuits_dir: &Path, out_dir: &str) -> io::Result<usize> {
    // Get the project root (where Cargo.toml is)
    let manifest_dir =
        env::var("CARGO_MANIFEST_DIR").expect("CARGO_MANIFEST_DIR should be set by Cargo");
    let manifest_path = Path::new(&manifest_dir);

    // Calculate relative path from OUT_DIR to src/circuits/
    // OUT_DIR is typically: target/debug/build/crate-hash/out
    // We need to go up to project root, then to src/circuits/
    let out_path = Path::new(out_dir);
    let circuits_path = manifest_path.join("src/circuits");

    // Calculate relative path: count how many components in OUT_DIR path
    // and build the appropriate number of ".." segments
    let out_components: Vec<_> = out_path
        .components()
        .collect();
    let circuits_components: Vec<_> = circuits_path
        .components()
        .collect();

    // Find common prefix
    let common_len = out_components
        .iter()
        .zip(circuits_components.iter())
        .take_while(|(a, b)| a == b)
        .count();

    // Build relative path: go up from OUT_DIR, then down to circuits
    let mut relative_parts = Vec::new();
    // Go up from OUT_DIR (skip common prefix, go up for remaining OUT_DIR components)
    for _ in common_len..out_components.len() {
        relative_parts.push("..");
    }
    // Go down to circuits (skip common prefix, add remaining circuits components)
    for component in &circuits_components[common_len..] {
        if let std::path::Component::Normal(name) = component {
            relative_parts.push(
                name.to_str()
                    .unwrap(),
            );
        }
    }

    let relative_path_str = relative_parts.join("/");

    // Check if circuits directory exists
    if !circuits_dir.exists() {
        // Create empty module file if directory doesn't exist yet
        let empty = "// No circuits directory found\n// Circuit modules will be generated here when circuits are created\n";
        fs::write(format!("{}/circuits_mod.rs", out_dir), empty)?;
        return Ok(0);
    }

    let mut modules = Vec::new();

    // Read directory entries
    for entry in fs::read_dir(circuits_dir)? {
        let entry = entry?;
        let path = entry.path();

        // Only process .rs files, ignore other files
        if path
            .extension()
            .and_then(|s| s.to_str())
            == Some("rs")
        {
            if let Some(stem) = path
                .file_stem()
                .and_then(|s| s.to_str())
            {
                // Ensure valid Rust identifier (sanitize if needed)
                let module_name = sanitize_module_name(stem);
                modules.push(module_name);
            }
        }
    }

    // Sort for deterministic output
    modules.sort();

    // Generate module code
    let mut code = String::from("// Auto-generated by build.rs\n");
    code.push_str("// DO NOT EDIT - This file is automatically generated from src/circuits/\n\n");

    if modules.is_empty() {
        code.push_str("// No circuit modules found\n");
    } else {
        for module in &modules {
            // Use #[path] attribute to point to the actual file in src/circuits/
            // This is necessary because include!() makes Rust look for modules
            // relative to OUT_DIR, not src/circuits/
            code.push_str(&format!(
                "#[path = \"{}/{}.rs\"]\npub mod {};\n",
                relative_path_str, module, module
            ));
        }
    }

    // Write to output directory
    let output_path = format!("{}/circuits_mod.rs", out_dir);
    fs::write(&output_path, code)?;

    Ok(modules.len())
}

fn sanitize_module_name(name: &str) -> String {
    // Rust module names must be valid identifiers
    // Replace any invalid characters with underscores
    // Most names should already be valid, but this ensures safety
    name.chars()
        .map(|c| if c.is_alphanumeric() || c == '_' { c } else { '_' })
        .collect()
}
