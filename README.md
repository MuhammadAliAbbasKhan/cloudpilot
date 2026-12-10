# CloudPilot

**Intelligent Cloud Infrastructure & FinOps Autopilot**

CloudPilot is an advanced, production-style platform that combines Terraform, AWS, and Python to automatically manage infrastructure lifecycle, detect waste, identify risks, and recommend cost-optimized changes — while respecting reliability and performance constraints.

> Built as a real-world FinOps + Platform Engineering project (2026 standards)

---

## Architecture Overview

- **Terraform** → Infrastructure Control Plane (modules, state, plans, apply)
- **Python Engine** → FinOps intelligence (collect → analyze → recommend)
- **AWS** → Real infrastructure + Cost Explorer + CloudWatch + Config
- **GitHub Actions** → CI/CD for plan / apply / testing
- **Dashboard** (future) → Visibility into cost, health, drift & recommendations

---

## Project Structure

```text
cloudpilot/
├── infrastructure/          # Terraform
│   ├── modules/             # Reusable modules (vpc, compute, security...)
│   ├── environments/        # lab / staging / prod
│   ├── global/              # state, iam, budgets
│   └── policy/              # Policy-as-Code
├── engine/                  # Python FinOps engine
│   ├── collectors/
│   ├── analyzers/
│   ├── recommenders/
│   └── ...
├── docs/                    # Architecture + ADRs + experiments
├── experiments/             # Measurement data & reports
├── scripts/
├── tests/
└── .github/workflows/       # CI/CD
```

## Current Phase

**Phase 0 – Laboratory Preparation** (complete)

- [x] Professional repository structure
- [x] Remote state (S3 + DynamoDB)
- [x] AWS Budgets & cost protection
- [x] Least-privilege IAM
- [x] First Terraform validation

## Goals

- Detect underutilized resources
- Detect infrastructure drift
- Recommend safe Terraform changes
- Measure cost vs reliability trade-offs
- Produce real experimental FinOps data

## Author

Built as a senior-level Cloud / DevOps / FinOps portfolio & research project.
