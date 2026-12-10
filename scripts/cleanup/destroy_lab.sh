#!/usr/bin/env bash
set -euo pipefail

# Safely tears down ONLY the lab environment workloads.
# Never touches infrastructure/global/state or infrastructure/global/budgets.

export AWS_PROFILE="${AWS_PROFILE:-cloudpilot}"
echo "Destroying lab environment resources using profile $AWS_PROFILE..."
terraform -chdir=infrastructure/environments/lab destroy
