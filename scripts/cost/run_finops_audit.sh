#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-demo}"
REGION="${AWS_DEFAULT_REGION:-eu-north-1}"
OUTPUT="${2:-dashboard/data/report.json}"

if [ "$MODE" = "live" ]; then
  if [ -z "${CLOUDPILOT_FINOPS_ROLE_ARN:-}" ]; then
    echo "Running live audit with profile ${AWS_PROFILE:-cloudpilot}..."
    python3 -m engine --mode live --region "$REGION" --output "$OUTPUT"
  else
    echo "Running live audit assuming read-only role $CLOUDPILOT_FINOPS_ROLE_ARN..."
    python3 -m engine --mode live --region "$REGION" --role-arn "$CLOUDPILOT_FINOPS_ROLE_ARN" --output "$OUTPUT"
  fi
else
  python3 -m engine --mode demo --region "$REGION" --output "$OUTPUT"
fi
