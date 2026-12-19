# Gigaflow Pipeline Rulesets

This directory contains the source rulesets and traffic traces for Sable's five pipelines.
They are the low-locality rulesets from the Gigaflow paper (ASPLOS'25).
Instead of using the output of PipeBench, which is noisy, we install the rulesets in Open vSwitch and then dump them to get exactly what OVS works with.

| Path | Pipeline | `config` |
|------|----------|----------|
| `low-locality/antrea/ovs/of2/10k/` | Antrea | `antrea-ovs` |
| `low-locality/cord/ofdpa/of2/10k/` | CORD OF-DPA | `cord-ofdpa` |
| `low-locality/ovn/logical-switch/of2/10k/` | OVN logical switch | `ovn-logical-switch` |
| `low-locality/openflow-ttp/l2l3-acl/of2/10k/` | OpenFlow TTP L2/L3 + ACL | `openflow-ttp-l2l3-acl` |
| `low-locality/pisces/l2l3-acl/of2/10k/` | PISCES L2/L3 + ACL | `pisces-l2l3-acl` |

See "Gigaflow: Pipeline-Aware Sub-Traversal Caching for Modern SmartNICs" for more details.

## Legend

Each pipeline directory contains:

| File | Description |
|------|-------------|
| `ruleset.ovs` | The original (noisy) ruleset created using PipeBench |
| `clean_ruleset.ovs` | The ruleset that OVS actually works with after denoising; Sable reads this one |
| `ruleset.traffic` | A matching traffic trace for the ruleset |
| `rule_logs.txt` | The logs of PipeBench when it generated the ruleset |

The dataset generators split `clean_ruleset.ovs` into the rulesets each experiment uses (`base_ruleset.ovs`, `add_ruleset.ovs` and `delete_ruleset.ovs`) and write them to `rulesets/updates/`; see the repository README, step 3.
