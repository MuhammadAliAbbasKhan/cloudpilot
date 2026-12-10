#!/usr/bin/env bash
set -euo pipefail

echo "==> 1. Checking Terraform formatting..."
terraform fmt -check -recursive infrastructure/

echo "==> 2. Running Policy-as-Code guardrails..."
python3 infrastructure/policy/check_policies.py

echo "==> 3. Running Python FinOps test suites..."
python3 -m unittest discover -s engine/tests -v
python3 -m unittest discover -s tests -t . -v

echo "==> 4. Running Experiment 001 & generating dashboard report..."
python3 experiments/run_experiment.py
python3 -m engine --mode demo --output dashboard/data/report.json

echo "==> All CloudPilot checks completed successfully."
