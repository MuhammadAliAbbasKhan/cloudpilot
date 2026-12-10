# Experiment 001: Rightsizing, Storage Modernization & Orphan Cleanup

## Hypothesis

Applying CloudPilot's reliability-constrained Terraform recommendations to a mixed `lab` / `staging` / `prod` AWS footprint will reduce monthly spend by >25% and raise the FinOps & Security Health Score by >60 points **without** violating production CPU headroom (`p95 < 75%`).

---

## Methodology

1. Baseline telemetry is collected across 4 EC2 instances, 3 EBS volumes, 2 Elastic IPs, and 1 Terraform drift finding (`engine.collectors.collect_demo_inventory`).
2. `engine.analyzers` evaluates 7-day average & p95 CPU, storage type (`gp2` vs `gp3`), unattached volumes, unused IPv4 Elastic IPs, IMDSv2 enforcement, and required tags (`Project`, `Environment`, `ManagedBy`).
3. All approved low-risk Terraform patches are applied (`experiments/run_experiment.py`), while `cloudpilot-prod-api` (`m6i.xlarge`, p95 74%) is intentionally untouched by the reliability guardrail.

---

## Measured Results (`experiments/results_001_rightsizing.json`)

| Metric | Before | After | Delta |
| :--- | ---: | ---: | ---: |
| **Monthly Spend (USD)** | `$303.50` | `$205.25` | **-$98.25 / mo (-32.4%)** |
| **Annualized Run Rate (USD)** | `$3,642.00` | `$2,463.00` | **-$1,179.00 / yr** |
| **FinOps Health Score** | `17 / 100` | `88 / 100` | **+71 pts** |
| **Open Recommendations** | `9` | `2` | **-7 resolved (2 optional `t3.micro` -> `t3.nano` hints remain)** |
| **Terraform Drift Items** | `1` | `0` | **-1 reconciled** |
| **Prod p95 CPU Headroom** | `74.0%` | `74.0%` | **Preserved (0 risk)** |

---

## Key Takeaways

- **Non-production waste dominates quick wins:** Downsizing idle `lab`/`staging` EC2 instances accounted for the largest savings with zero customer-facing risk.
- **Zero-downtime storage & IP hygiene pays immediately:** Migrating `gp2` -> `gp3`, deleting orphaned EBS volumes, and releasing unassociated IPv4 Elastic IPs delivered immediate savings with no application disruption.
- **Guardrails matter as much as savings:** Protecting `prod` (`p95 = 74%`) from blind rightsizing prevented a self-inflicted performance incident.

Reproduce locally anytime:
```bash
python3 experiments/run_experiment.py
```
