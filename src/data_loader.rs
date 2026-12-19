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

#![allow(dead_code)]
#![allow(unused_imports)]
#![allow(unused_variables)]

use std::collections::HashMap;
use std::fs::File;
use std::fs::{self};
use std::path::Path;
use std::path::PathBuf;

use anyhow::anyhow;
use anyhow::Context;
use anyhow::Result;
use clap::Parser;
use csv::ReaderBuilder;
use serde::Deserialize;
use serde::Serialize;

use crate::types::Action;
use crate::types::ActionType;
use crate::types::EthernetAddress;
use crate::types::IPAddress;
use crate::types::Match;
use crate::types::Packet;
use crate::types::Port;
use crate::types::PrefixLen;
use crate::types::Protocol;
use crate::types::Rule;
use crate::types::SwitchPort;
use crate::types::TableID;

#[derive(Debug, Deserialize, Serialize, Clone)]
#[serde(untagged)]
pub enum DagTarget {
    Table(u32),
    Out(String),
}

#[derive(Debug, Deserialize, Serialize)]
pub struct Config {
    pub name: String,
    pub table_count: u32,
    pub cfg_count: u32,
    pub tables: HashMap<u32, Table>,
    pub traversals: Vec<Vec<ConfigValue>>,
    pub dag_adjacency: HashMap<u32, Vec<DagTarget>>,
    pub update_strategies: HashMap<u32, UpdateStrategy>,
    pub update_patterns: HashMap<String, UpdatePattern>,
    pub params: Params,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct Table {
    pub name: String,
    pub fields: Vec<String>,
    #[serde(default)]
    pub values: Option<HashMap<String, Vec<String>>>,
    #[serde(default)]
    pub masks: Option<HashMap<String, Vec<u32>>>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(untagged)]
pub enum ConfigValue {
    Number(u32),
    String(String),
}

#[derive(Debug, Deserialize, Serialize)]
pub struct UpdateStrategy {
    pub description: String,
    pub prefixes_covered_by_fallback: Vec<u32>,
    pub resubmit_to: ResubmitConfig,
    pub output_to: OutputConfig,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct UpdatePattern {
    pub size: u32,
    pub strategy: String,
    pub table: u32,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct ResubmitConfig {
    pub table: Option<u32>,
    pub always: bool,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct OutputConfig {
    pub port: Option<String>,
    pub always: bool,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct Params {
    pub seed: u32,
    pub openflow_ruleset: OpenflowRulesetConfig,
    pub build: BuildConfig,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct OpenflowRulesetConfig {
    pub path: String,
    pub ruleset_name: String,
    pub traffic_name: String,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct BuildConfig {
    pub updates: PathConfig,
    pub rules: PathConfig,
    pub base_ruleset_name: String,
    pub add_ruleset_name: String,
    pub delete_ruleset_name: String,
    pub traffic_name: String,
    pub profiles: ProfilesConfig,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct PathConfig {
    pub path: String,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct ProfilesConfig {
    pub path: PathBuf,
    pub init: String,
    pub insert: String,
    pub delete: String,
}

#[derive(Parser, Debug)]
#[command(author, version, about, long_about = None)]
pub struct Args {
    /// Path to the configuration file
    #[arg(short, long)]
    pub config: PathBuf,
    #[arg(short, long)]
    pub update_pattern: String,
}

pub fn load_config(config_path: PathBuf) -> Result<Config, Box<dyn std::error::Error>> {
    // Read the YAML file
    let yaml_content = fs::read_to_string(config_path)?;
    // Parse the YAML
    let config: Config = serde_yaml::from_str(&yaml_content)?;
    // // Print the parsed data
    // println!("Name: {}", config.name);
    // println!("Table count: {}", config.table_count);
    // println!("Config count: {}", config.cfg_count);
    // println!("\nTables:");
    // for (id, table) in &config.tables {
    //     println!("  Table {}: {:?}", id, table.fields);
    // }
    // println!("\nUpdate strategies:");
    // for (id, strategy) in &config.update_strategies {
    //     println!("  Table {}: {}", id, strategy.description);
    // }
    // println!("\nParams seed: {}", config.params.seed);
    Ok(config)
}

pub fn read_rules_from_csv<P: AsRef<Path>>(
    path: P,
    metadata_value: Option<i16>,
) -> Result<Vec<Rule>> {
    let file = File::open(&path).with_context(|| format!("Failed to open {:?}", path.as_ref()))?;
    let mut reader = ReaderBuilder::new()
        .has_headers(true)
        .from_reader(file);

    let mut rules = Vec::new();

    for result in reader.records() {
        let record = result?;
        // Extract each field safely (some may be empty)
        let rule_id = record
            .get(0)
            .unwrap_or_default()
            .parse::<u32>()
            .unwrap_or_default();
        let table = record
            .get(1)
            .unwrap_or_default()
            .parse::<u8>()
            .unwrap_or_default();

        // parse optional numeric fields
        let dl_src = record
            .get(2)
            .and_then(|s| {
                let s = s.trim();
                if s.is_empty() {
                    None
                } else {
                    parse_mac(s).ok()
                }
            });
        let dl_dst = record
            .get(3)
            .and_then(|s| {
                let s = s.trim();
                if s.is_empty() {
                    None
                } else {
                    parse_mac(s).ok()
                }
            });
        let nw_src = parse_opt::<u32>(record.get(4)).map(|v| IPAddress { addr: v });
        let nw_src_prefix = parse_opt::<u8>(record.get(5)).map(|p| PrefixLen { prefix: p });
        let nw_dst = parse_opt::<u32>(record.get(6)).map(|v| IPAddress { addr: v });
        let nw_dst_prefix = parse_opt::<u8>(record.get(7)).map(|p| PrefixLen { prefix: p });
        let tp_src = parse_opt::<u16>(record.get(8)).map(|p| Port { port: p });
        let tp_dst = parse_opt::<u16>(record.get(9)).map(|p| Port { port: p });
        let nw_proto = parse_opt::<u8>(record.get(10)).map(|p| Protocol { proto: p });

        // parse action (second action) and state (first action)
        let action_name = record
            .get(11)
            .unwrap_or_default()
            .trim()
            .to_lowercase();
        let action_param = parse_opt::<u8>(record.get(12));
        let action_second = match action_name.as_str() {
            "drop" => ActionType::Drop,
            "output" => {
                ActionType::Output { port: SwitchPort { port: action_param.unwrap_or_default() } }
            },
            "resubmit" => ActionType::Resubmit { table_id: action_param.unwrap_or_default() },
            _ => ActionType::Unknown,
        };

        let priority = record
            .get(13)
            .unwrap_or_default()
            .parse::<u32>()
            .unwrap_or_default();

        let rule = Rule {
            id: rule_id,
            table: TableID { table },
            dl_src: dl_src,
            dl_dst: dl_dst,
            nw_src: nw_src,
            nw_src_prefix: nw_src_prefix,
            nw_dst: nw_dst,
            nw_dst_prefix: nw_dst_prefix,
            tp_src: tp_src,
            tp_dst: tp_dst,
            nw_proto: nw_proto,
            action: Action {
                update_metadata: metadata_value.map(|v| ActionType::UpdateMetadata { value: v }),
                action: action_second,
            },
            priority: priority,
        };

        rules.push(rule);
    }

    Ok(rules)
}

pub fn read_traffic_from_csv<P: AsRef<Path>>(path: P) -> Result<Vec<Packet>> {
    let traffic_text = fs::read_to_string(&path).with_context(|| {
        format!(
            "Failed to read {}",
            path.as_ref()
                .display()
        )
    })?;

    let mut traffic = Vec::new();
    for (id, line) in traffic_text
        .lines()
        .enumerate()
    {
        let line = line.trim();
        if line.is_empty() || id == 0 {
            // Skip empty lines and header row
            continue;
        }
        match parse_packet(line, id as u32) {
            Ok(packet) => traffic.push(packet),
            Err(e) => eprintln!("Skipping line {id}: {e} -> `{line}`"),
        }
    }
    Ok(traffic)
}

fn parse_packet(line: &str, _lineno: u32) -> Result<Packet> {
    // Split by comma and trim whitespace
    let parts: Vec<&str> = line
        .split(',')
        .map(|s| s.trim())
        .collect();

    if parts.len() != 9 {
        return Err(anyhow!("expected 9 fields, got {}", parts.len()));
    }

    let id: u32 = parts[0].parse()?;
    let dl_src = parse_mac(parts[1])?;
    let dl_dst = parse_mac(parts[2])?;
    let nw_src = IPAddress { addr: parts[3].parse::<u32>()? };
    let nw_dst = IPAddress { addr: parts[4].parse::<u32>()? };
    let tp_src = Port { port: parts[5].parse::<u16>()? };
    let tp_dst = Port { port: parts[6].parse::<u16>()? };
    let nw_proto = Protocol { proto: parts[7].parse::<u8>()? };

    // default metadata for a packet is 0
    // default output port for a packet is 0
    Ok(Packet {
        metadata: 0,
        output_port: 0,
        dl_src: dl_src,
        dl_dst: dl_dst,
        nw_src: nw_src,
        nw_dst: nw_dst,
        tp_src: tp_src,
        tp_dst: tp_dst,
        nw_proto: nw_proto,
        id: id,
    })
}

// helper function for parsing Option<T>
fn parse_opt<T: std::str::FromStr>(s: Option<&str>) -> Option<T> {
    match s {
        Some(v)
            if !v
                .trim()
                .is_empty() =>
        {
            v.trim()
                .parse::<T>()
                .ok()
        },
        _ => None,
    }
}

fn parse_mac(s: &str) -> Result<EthernetAddress> {
    // Expected format: aa:bb:cc:dd:ee:ff (hex, case-insensitive)
    let mut bytes = [0u8; 6];
    let mut parts = s.split(':');
    for i in 0..6 {
        let p = parts
            .next()
            .ok_or_else(|| anyhow!("invalid mac: {}", s))?;
        if p.len() != 2 {
            return Err(anyhow!("invalid mac: {}", s));
        }
        bytes[i] = u8::from_str_radix(p, 16).map_err(|_| anyhow!("invalid mac: {}", s))?;
    }
    if parts
        .next()
        .is_some()
    {
        return Err(anyhow!("invalid mac: {}", s));
    }
    Ok(EthernetAddress { addr: bytes })
}
