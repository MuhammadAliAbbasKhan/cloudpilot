# CloudPilot

**Intelligent Cloud Infrastructure & FinOps Autopilot**

CloudPilot is a production-style platform that combines **Terraform**, **AWS**, **Policy-as-Code**, **GitHub Actions**, and a **Python FinOps Engine** to provision modular cloud infrastructure, detect waste and drift, enforce security guardrails, and recommend reliability-safe cost optimizations — surfaced through an interactive FinOps dashboard.

> Built as a real-world FinOps + Platform Engineering project (2026 standards)

---

## Architecture Overview

- **Terraform (`infrastructure/`)** → Modular AWS Control Plane (`vpc`, `security`, `network`, `compute`, `monitoring`, `cost`), remote state (S3 + DynamoDB), budgets, and least-privilege IAM.
- **Python FinOps Engine (`engine/`)** → Collects telemetry (live AWS STS read-only role or zero-cost `demo` mode), analyzes idle/oversized compute, storage waste, unused Elastic IPs, tagging, IMDSv2, and Terraform drift, and emits actionable Terraform patches.
- **Policy-as-Code (`infrastructure/policy/`)** → OPA Rego (`finops_security.rego`) + static Python guardrail verifier (`check_policies.py`).
- **CI/CD (`.github/workflows/`)** → Automated `terraform fmt`/`validate`, Policy-as-Code enforcement, Python test suite, and scheduled daily read-only FinOps audits.
- **Experiments (`experiments/` & `docs/experiments/`)** → Reproducible before/after benchmarks quantifying cost vs. reliability trade-offs.
- **Dashboard (`dashboard/`)** → Zero-dependency interactive FinOps web UI visualizing spend, savings, drift, health score, and copyable Terraform diffs.

---

## Completed Phases (0 → 5)

- [x] **Phase 0 – Cloud Foundation & Guardrails:** Remote state (`S3 + DynamoDB`), AWS Budgets (`50%` / `80%` actual + `100%` forecasted), least-privilege read-only FinOps IAM role, `lab` smoke test, Architecture Overview & ADR-0001.
- [x] **Phase 1 – Reusable Terraform Modules:** `vpc`, `security`, `network`, `compute`, `monitoring`, and `cost` modules composed across `lab`, `staging`, and `prod`.
- [x] **Phase 2 – Python FinOps Intelligence Engine:** Typed models, `eu-north-1` pricing catalog, live STS & demo collectors, waste/security/drift analyzers, Terraform recommender, CLI, and unit/integration/E2E tests.
- [x] **Phase 3 – Policy-as-Code & CI/CD:** OPA Rego policies, static Terraform scanner, PR CI workflow, and scheduled daily OIDC FinOps audit workflow.
- [x] **Phase 4 – Experiments, Runbooks & Ops Scripts:** Reproducible Experiment 001 (`-32.4%` monthly spend, `+71` health score gain, `0%` prod reliability impact), cost-spike runbook, and setup/audit/cleanup scripts.
- [x] **Phase 5 – Interactive FinOps Dashboard:** Filterable dark-mode web dashboard with live KPIs, category savings breakdown, drift panel, and one-click Terraform patch copy.

---

## Quickstart

### 1. Run Full Verification (Terraform + Policy-as-Code + Tests + Experiment)
```bash
./scripts/setup/bootstrap.sh
```

### 2. Run the FinOps Engine
```bash
# Zero-cost demo telemetry
python3 -m engine --mode demo --output dashboard/data/report.json

# Live AWS telemetry using the least-privilege read-only role
export AWS_PROFILE=cloudpilot
python3 -m engine --mode live \
  --region eu-north-1 \
  --role-arn arn:aws:iam::<ACCOUNT_ID>:role/cloudpilot-finops-engine-role \
  --output dashboard/data/report.json
```

### 3. Launch the FinOps Dashboard
```bash
python3 dashboard/serve.py
# Open http://127.0.0.1:8080
```

---

## Project Structure

```text
cloudpilot/
├── infrastructure/
│   ├── global/              # Live AWS state, budgets, least-privilege IAM
│   ├── modules/             # vpc, security, network, compute, monitoring, cost
│   ├── environments/        # lab, staging, prod
│   └── policy/              # OPA Rego + static Terraform guardrail scanner
├── engine/
│   ├── models/              # Typed dataclasses for inventory & reports
│   ├── collectors/          # Live AWS STS read-only + demo collectors
│   ├── analyzers/           # Waste, reliability, security, tagging, drift
│   ├── recommenders/        # Savings math, health score, Terraform patches
│   ├── utils/               # eu-north-1 pricing & rightsizing ladder
│   └── tests/               # Engine unit tests
├── dashboard/               # Interactive HTML/CSS/JS FinOps UI + local server
├── experiments/             # Reproducible FinOps benchmark harness & JSON results
├── docs/                    # Architecture, ADRs, experiments, incident runbooks
├── scripts/                 # setup, cost audit, safe lab cleanup scripts
├── tests/                   # unit, integration, and e2e test suites
└── .github/workflows/       # PR CI and scheduled daily FinOps audit
```

---

## Author

Built as a senior-level Cloud / DevOps / FinOps portfolio & research project.
