# ────────────────────────────────────────────────────────────────────────
# Project: Sable
# Root-level Makefile for generating, building, and running pipelines
# ────────────────────────────────────────────────────────────────────────

export PROJECT_ROOT := $(CURDIR)
export RULESETS_DIR := $(PROJECT_ROOT)/rulesets

export SABLE_GEN_PACKAGE := sable-generator
export RULE_GEN_PACKAGE := rule-generator

export GENERATED_UPDATES_DIR := $(RULESETS_DIR)/updates
export GENERATED_RULESETS_DIR := $(RULESETS_DIR)/generated

config ?=           # pipeline config, e.g. pisces-l2l3-acl
update_pattern ?=   # update pattern, e.g. security
pipeline ?=         # source ruleset, e.g. pisces/l2l3-acl
table ?=            # table number, e.g. 4

.PHONY: \
	default \
	help \
	show-original-pipebench-rulesets \
	show-updatable-rules-for-sable \
	generate-pipebench-updates-for-sable \
	generate-pipebench-rulesets-for-sable \
	generate-pipebench-traffic-for-sable \
	generate-pipebench-pipeline-for-sable \
	generate-pipebench-updates-and-pipeline-for-sable-all-configs \
	clean-generated-rulesets \
	sable-generate-code \
	sable-generate-code-full-configuration \
	sable-generate-code-all-configs \
	clean-sable-code \
	build \
	build-debug \
	run \
	run-debug \
	run-all-sable-experiments \
	clean \
	clean-debug \
	sable-timing-profile \
	sable-timing-profiles-all-configs \
	sable-timing-profile-to-pdf \
	clean-timing-profiles \
	show-pipeline \
	format \
	loc \
	clean-results

# ────────────────────────────────────────────────────────────────────────────────────
# Default
# ────────────────────────────────────────────────────────────────────────────────────

default: help

# ────────────────────────────────────────────────────────────────────────────────────
# Ruleset generators
# ────────────────────────────────────────────────────────────────────────────────────

show-original-pipebench-rulesets:
	python -m $(RULE_GEN_PACKAGE).read_pipebench_rules \
		--ruleset rulesets/gigaflow/low-locality/$(pipeline)/of2/10k/clean_ruleset.ovs \
		--show-table $(table)

show-updatable-rules-for-sable:
	python -m $(RULE_GEN_PACKAGE).pipebench_to_sable_updates \
		--config $(RULESETS_DIR)/configs/$(config).yml \
		--show-updatable-rules

generate-pipebench-updates-for-sable:
	python -m $(RULE_GEN_PACKAGE).pipebench_to_sable_updates \
		--config $(RULESETS_DIR)/configs/$(config).yml

generate-pipebench-rulesets-for-sable:
	python -m $(RULE_GEN_PACKAGE).pipebench_to_sable_rules \
		--config $(RULESETS_DIR)/configs/$(config).yml

generate-pipebench-traffic-for-sable:
	python -m $(RULE_GEN_PACKAGE).pipebench_to_sable_traffic \
		--config $(RULESETS_DIR)/configs/$(config).yml

generate-pipebench-pipeline-for-sable: \
	generate-pipebench-rulesets-for-sable \
	generate-pipebench-traffic-for-sable

generate-pipebench-updates-and-pipeline-for-sable-all-configs:
	@for this_config in pisces-l2l3-acl cord-ofdpa antrea-ovs openflow-ttp-l2l3-acl ovn-logical-switch; do \
		make generate-pipebench-updates-for-sable config=$$this_config; \
		make generate-pipebench-pipeline-for-sable config=$$this_config; \
	done

clean-generated-rulesets:
	@echo "Cleaning generated rulesets..."
	rm -rf $(GENERATED_UPDATES_DIR)/*
	rm -rf $(GENERATED_RULESETS_DIR)/*

# ────────────────────────────────────────────────────────────────────────────────────
# Rust circuit generators
# ────────────────────────────────────────────────────────────────────────────────────

sable-generate-code:
	python -m $(SABLE_GEN_PACKAGE).sable_gen \
		--config $(RULESETS_DIR)/configs/$(config).yml \
		--update-pattern $(update_pattern) \
		--format

sable-generate-code-full-configuration:
	python -m $(SABLE_GEN_PACKAGE).sable_gen_all \
		--config $(RULESETS_DIR)/configs/$(config).yml \
		--format

sable-generate-code-all-configs:
	@for this_config in pisces-l2l3-acl cord-ofdpa antrea-ovs openflow-ttp-l2l3-acl ovn-logical-switch; do \
		make sable-generate-code-full-configuration config=$$this_config; \
	done

clean-sable-code:
	@echo "Cleaning Sable code..."
	rm -rf $(PROJECT_ROOT)/src/circuits/*
	rm -rf $(PROJECT_ROOT)/src/bin/*

# ────────────────────────────────────────────────────────────────────────────────────
# Rust build & run
# ────────────────────────────────────────────────────────────────────────────────────

build:
	cargo build --bin $(config)-$(subst .,-,${update_pattern}) --release

build-debug:
	cargo build --bin $(config)-$(subst .,-,${update_pattern})

run:
	cargo run --bin $(config)-$(subst .,-,${update_pattern}) --release -- \
		--config $(RULESETS_DIR)/configs/$(config).yml \
		--update-pattern $(update_pattern) \
		2>&1 | tee results/sable-$(config)-$(update_pattern).log

run-all-sable-experiments:
	@for this_config in pisces-l2l3-acl cord-ofdpa antrea-ovs openflow-ttp-l2l3-acl ovn-logical-switch; do \
		for this_update_pattern in security pruning recovery elasticity telemetry \
				benchmark_2percent benchmark_4percent benchmark_6percent benchmark_8percent benchmark_10percent \
				benchmark_cache_size_50K; do \
			make run config=$$this_config update_pattern=$$this_update_pattern; \
			make sable-timing-profile config=$$this_config update_pattern=$$this_update_pattern; \
		done; \
	done

run-debug:
	cargo run --bin $(config)-$(subst .,-,${update_pattern}) -- \
		--config $(RULESETS_DIR)/configs/$(config).yml \
		--update-pattern $(update_pattern)

clean:
	cargo clean

clean-debug:
	cargo clean --profile dev

# ────────────────────────────────────────────────────────────────────────────────────
# Profiles
# ────────────────────────────────────────────────────────────────────────────────────

sable-timing-profile:
	python get_sable_timing.py \
		--config $(RULESETS_DIR)/configs/$(config).yml \
		--update-pattern $(update_pattern) \
		2>&1 | tee results/timing-$(config)-$(update_pattern).log

sable-timing-profiles-all-configs:
	@for this_config in pisces-l2l3-acl cord-ofdpa antrea-ovs openflow-ttp-l2l3-acl ovn-logical-switch; do \
		for this_update_pattern in security pruning recovery elasticity telemetry \
				benchmark_2percent benchmark_4percent benchmark_6percent benchmark_8percent \
				benchmark_10percent benchmark_cache_size_50K; do \
			make sable-timing-profile config=$$this_config update_pattern=$$this_update_pattern; \
		done; \
	done

sable-timing-profile-to-pdf:
	@echo "────────────────────────── SABLE TIMING PROFILE → PDF ──────────────────────────"
	@if [ -z "$(update_pattern)" ]; then \
		echo "❌ Error: You must specify update_pattern, e.g.:"; \
		echo "   make sable-timing-profile-to-pdf config=pisces-l2l3-acl update_pattern=security"; \
		exit 1; \
	fi
	@for dir in sable_init sable_insert sable_delete; do \
		base_dir="$(PROJECT_ROOT)/timing-profiles/$(config)/$(update_pattern)/$$dir"; \
		if [ ! -d "$$base_dir" ]; then \
			echo "⚠️  Skipping missing directory: timing-profiles/$(config)/$(update_pattern)/$$dir"; \
			continue; \
		fi; \
		for subdir in "$$base_dir"/*; do \
			if [ -d "$$subdir" ]; then \
				echo "📄 Building timing PDF in: timing-profiles/$(config)/$(update_pattern)/$$dir"; \
				$(MAKE) -C "$$subdir" all >/dev/null || exit $$?; \
			fi; \
		done; \
	done
	@echo "✅ All timing PDFs built for update_pattern=$(update_pattern)"

clean-timing-profiles:
	rm -rf $(PROJECT_ROOT)/timing-profiles/*

# ────────────────────────────────────────────────────────────────────────────────────
# Misc
# ────────────────────────────────────────────────────────────────────────────────────

show-pipeline:
	python show_pipeline.py --config $(RULESETS_DIR)/configs/$(config).yml

format:
	cargo +nightly fmt

loc:
	tokei --type Rust,Python,Yaml,Makefile

clean-results:
	rm -rf results/sable-*.log
	rm -rf results/timing-*.log

# ────────────────────────────────────────────────────────────────────────────────────
# Help
# ────────────────────────────────────────────────────────────────────────────────────

HELP_ROW := "  %-69s ── %s\n"

help:
	@echo ""
	@echo "────────────────────────────────────── SABLE PROJECT MAKEFILE ──────────────────────────────────────"
	@echo ""
	@echo "Usage: make <target> [VAR=value]   (run from the repository root)"
	@echo ""
	@echo "Variables:"
	@printf $(HELP_ROW) "config=<config>" "pisces-l2l3-acl, cord-ofdpa, openflow-ttp-l2l3-acl, antrea-ovs, ovn-logical-switch"
	@printf $(HELP_ROW) "update_pattern=<pattern>" "security, pruning, recovery, elasticity, telemetry, benchmark_* (see the config)"
	@printf $(HELP_ROW) "pipeline=<pipeline> table=<n>" "source ruleset and table, e.g. pipeline=pisces/l2l3-acl table=4"
	@echo ""
	@echo "1. Datasets:"
	@printf $(HELP_ROW) "generate-pipebench-updates-and-pipeline-for-sable-all-configs" "Generate the datasets of every pipeline"
	@printf $(HELP_ROW) "generate-pipebench-updates-for-sable config=<config>" "Select the update rules of each pattern (base/add/delete rulesets)"
	@printf $(HELP_ROW) "generate-pipebench-pipeline-for-sable config=<config>" "Convert rulesets and traffic to CSV (the next two targets)"
	@printf $(HELP_ROW) "generate-pipebench-rulesets-for-sable config=<config>" "Convert the rulesets to per-table, per-wildcard CSVs"
	@printf $(HELP_ROW) "generate-pipebench-traffic-for-sable config=<config>" "Convert the traffic trace to CSV"
	@printf $(HELP_ROW) "show-original-pipebench-rulesets pipeline=<pipeline> table=<n>" "Show a source ruleset table by table, and the rules of one table"
	@printf $(HELP_ROW) "show-updatable-rules-for-sable config=<config>" "Show the rules eligible as updates, per table"
	@printf $(HELP_ROW) "clean-generated-rulesets" "Delete all generated datasets"
	@echo ""
	@echo "2. Circuit code (needs the datasets):"
	@printf $(HELP_ROW) "sable-generate-code-all-configs" "Generate all 60 circuits and binaries"
	@printf $(HELP_ROW) "sable-generate-code-full-configuration config=<config>" "Generate the circuits and binaries of every pattern of one pipeline"
	@printf $(HELP_ROW) "sable-generate-code config=<config> update_pattern=<pattern>" "Generate one circuit and binary"
	@printf $(HELP_ROW) "clean-sable-code" "Delete the generated circuits and binaries"
	@echo ""
	@echo "3. Build and run (needs the circuit code):"
	@printf $(HELP_ROW) "run config=<config> update_pattern=<pattern>" "Build (release) and run one experiment -> results/sable-*.log"
	@printf $(HELP_ROW) "run-debug config=<config> update_pattern=<pattern>" "Build (debug) and run one experiment; ~10x slower, correctness only"
	@printf $(HELP_ROW) "run-all-sable-experiments" "Run and profile every pipeline and pattern (no ovn skipped_tables)"
	@printf $(HELP_ROW) "build config=<config> update_pattern=<pattern>" "Build one binary (release)"
	@printf $(HELP_ROW) "build-debug config=<config> update_pattern=<pattern>" "Build one binary (debug)"
	@printf $(HELP_ROW) "clean" "Delete all build artifacts"
	@printf $(HELP_ROW) "clean-debug" "Delete debug build artifacts only"
	@echo ""
	@echo "4. Timing profiles (needs a run):"
	@printf $(HELP_ROW) "sable-timing-profile config=<config> update_pattern=<pattern>" "Extract the TTU from a run's profiles -> results/timing-*.log"
	@printf $(HELP_ROW) "sable-timing-profiles-all-configs" "Extract the TTU for every pipeline and pattern (no ovn skipped_tables)"
	@printf $(HELP_ROW) "sable-timing-profile-to-pdf config=<config> update_pattern=<pattern>" "Render a run's profiles in timing-profiles/ to PDF"
	@printf $(HELP_ROW) "clean-timing-profiles" "Delete all timing profiles"
	@echo ""
	@echo "Misc:"
	@printf $(HELP_ROW) "show-pipeline config=<config>" "Render the pipeline DAG -> pipeline-dots/"
	@printf $(HELP_ROW) "format" "Format the Rust code (cargo +nightly fmt)"
	@printf $(HELP_ROW) "loc" "Count lines of code (needs tokei)"
	@printf $(HELP_ROW) "clean-results" "Delete the logs in results/"
	@echo "────────────────────────────────────────────────────────────────────────────────────────────────────"
	@echo ""
