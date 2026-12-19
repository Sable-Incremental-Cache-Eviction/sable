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

use dbsp::ZWeight;
use rkyv::Archive;
use rkyv::Deserialize;
use rkyv::Serialize;
use size_of::SizeOf;

/// Protocol numbers for TCP and UDP.
pub const TCP_PROTO: u8 = 6;
pub const UDP_PROTO: u8 = 17;

/// Insertion and deletion weights for OpenFlow tables.
pub const INSERT: ZWeight = 1;
pub const DELETE: ZWeight = -1;

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct EthernetAddress {
    pub addr: [u8; 6],
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct IPAddress {
    pub addr: u32,
}

impl IPAddress {
    /// Apply a prefix length mask to the IP address
    /// e.g., with_prefix(16) for /16, with_prefix(24) for /24
    pub fn with_prefix(&self, prefix_len: u8) -> IPAddress {
        let mask = if prefix_len == 0 {
            0u32
        } else if prefix_len >= 32 {
            0xFFFFFFFF
        } else {
            0xFFFFFFFF << (32 - prefix_len)
        };
        IPAddress { addr: self.addr & mask }
    }
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct PrefixLen {
    pub prefix: u8,
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct Port {
    pub port: u16,
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct Protocol {
    pub proto: u8,
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct SwitchPort {
    pub port: u8,
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct Packet {
    pub id: u32,                 // 5-tuple hash
    pub metadata: i16,           // small integer state
    pub output_port: u8,         // output port
    pub dl_src: EthernetAddress, // Source Ethernet address
    pub dl_dst: EthernetAddress, // Destination Ethernet address
    pub nw_src: IPAddress,       // Source IP address
    pub nw_dst: IPAddress,       // Destination IP address
    pub tp_src: Port,            // Source port
    pub tp_dst: Port,            // Destination port
    pub nw_proto: Protocol,      // Protocol (TCP=6, UDP=17, etc.)
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct TableID {
    pub table: u8,
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub enum ActionType {
    UpdateMetadata {
        value: i16,
    }, // small integer state
    Resubmit {
        table_id: u8,
    }, // resubmit to another table
    Output {
        port: SwitchPort,
    }, // output to switch port
    Drop, // drop the packet
    #[default]
    Unknown,
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct Action {
    // Per dbsp-docs: metadata update is optional and, if present, is always UpdateMetadata.
    pub update_metadata: Option<ActionType>,
    pub action: ActionType,
}

#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct Rule {
    pub id: u32,
    pub table: TableID,
    pub dl_src: Option<EthernetAddress>, // Source Ethernet address
    pub dl_dst: Option<EthernetAddress>, // Destination Ethernet address
    pub nw_src: Option<IPAddress>,       // Source IP address
    pub nw_src_prefix: Option<PrefixLen>, // Source IP prefix length
    pub nw_dst: Option<IPAddress>,       // Destination IP address
    pub nw_dst_prefix: Option<PrefixLen>, // Destination IP prefix length
    pub tp_src: Option<Port>,            // Source port
    pub tp_dst: Option<Port>,            // Destination port
    pub nw_proto: Option<Protocol>,      // Protocol
    pub action: Action,                  // Action when the rule is matched
    pub priority: u32,                   // Positive integer priority
}

// A match returns a matched packet and the rule that matched it.
#[derive(
    Copy,
    Clone,
    Debug,
    PartialEq,
    Eq,
    PartialOrd,
    Ord,
    Hash,
    Default,
    SizeOf,
    Archive,
    Serialize,
    Deserialize,
)]
#[archive_attr(derive(Ord, Eq, PartialEq, PartialOrd))]
pub struct Match {
    pub packet: Packet,
    pub rule: Rule,
    pub action: Action,
    pub priority: u32,
}
