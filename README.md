# CloudPilot

**Multi-Account AWS Infrastructure, FinOps & GreenOps Control Plane**

CloudPilot combines **Terraform**, **AWS**, **Policy-as-Code (OPA Rego + static guardrails)**, **GitHub Actions CI/CD**, a **zero-dependency Python FinOps & GreenOps Engine**, and an **interactive Light/Dark Mode Dashboard** to provision modular cloud infrastructure, sweep all enabled AWS regions for zombie waste and security risks, enforce reliability-safe cost optimizations, and generate copyable Terraform patches.

> Built as a real-world FinOps + GreenOps + Platform Engineering platform (2026 standards)
>
> **Live Interactive Showcase (GitHub Pages — $0 Hosting):** https://muhammadaliabbaskhan.github.io/cloudpilot/

---

## Key Capabilities

- **Multi-Account Plug-and-Play ("Connect AWS Account" Modal):** Auto-discovers local `~/.aws` CLI profiles, auto-detects and assumes `cloudpilot-finops-engine-role` (1-hour read-only STS credentials), or accepts in-memory temporary session keys — with **zero hardcoded account IDs or secrets in Git**.
- **Parallel Multi-Region Zombie Scanner (`--all-regions`):** Sweeps every enabled AWS region concurrently (`ThreadPoolExecutor`) to catch forgotten EC2 instances, orphaned EBS volumes, idle Elastic IPs, and world-open (`0.0.0.0/0:22`) Security Groups.
- **Reliability-Constrained FinOps & Terraform Patch Generator:** Evaluates 7-day average & p95 CPU peaks, protects production workloads from aggressive rightsizing (`p95 >= 35%`), and emits declarative Terraform HCL diffs instead of drift-inducing console edits.
- **GreenOps Carbon Intensity Tracker & Interactive "What-If" Simulator:** Models monthly/annual USD savings, grid carbon footprint (`kg CO2e/yr`), and ready-to-apply Terraform HCL live across AWS regions (`eu-north-1` Stockholm 98% clean grid vs. higher-carbon regions).
- **Live Policy-as-Code & Terraform Drift Runner (`POST /api/audit`):** Executes static security/FinOps rules, `terraform fmt -check`, and live `terraform plan -detailed-exitcode` directly from the dashboard.
- **SQLite Historical Scan Trends (`dashboard/data/history.db`):** Tracks Health Score, spend, and resource count across scans over time.
- **Tag Compliance Matrix & Safe Dry-Run Remediation:** Audits `Project`, `Environment`, `ManagedBy`, `Purpose`, and `CostCenter` tags and generates snapshot-first `--dry-run` cleanup commands with rollback steps.
- **Slack & Discord Webhook Dispatcher:** Previews and dispatches formatted FinOps & security alert cards straight from the UI.

---

## Quickstart (For Any AWS Account)

### 1. Clone & Verify Everything Offline (Zero AWS Cost)
```bash
git clone https://github.com/MuhammadAliAbbasKhan/cloudpilot.git
cd cloudpilot
./scripts/setup/bootstrap.sh
```

### 2. Configure Your AWS CLI Profile
```bash
aws configure --profile cloudpilot
aws sts get-caller-identity --profile cloudpilot
```

### 3. (Optional) Deploy CloudPilot's Guardrails on Your Account
All Terraform stacks resolve your Account ID dynamically via `data "aws_caller_identity"`:
- `infrastructure/global/state` → encrypted, versioned, private S3 state bucket + DynamoDB lock table
- `infrastructure/global/budgets` → monthly cost alerts at `50%` actual, `80%` actual, `100%` forecasted (copy `terraform.tfvars.example` → `terraform.tfvars`)
- `infrastructure/global/iam` → least-privilege read-only `cloudpilot-finops-engine-role`

### 4. Launch the Live Multi-Account Dashboard
```bash
python3 dashboard/serve.py
# Open http://127.0.0.1:8080
```
Click **🔗 Connect AWS** in the header to pick your profile/region (or enter temporary STS keys), toggle **Scan All Regions**, run **Live Policy & Drift Audit**, explore the **What-If Simulator**, and export a Markdown Executive Report.

### CLI Usage
```bash
# Scan your primary region live
python3 -m engine --mode live --profile cloudpilot --region eu-north-1 --output dashboard/data/report.json

# Sweep ALL enabled AWS regions in parallel for zombie resources
python3 -m engine --mode live --profile cloudpilot --region eu-north-1 --all-regions --output dashboard/data/report.json
```

---

## Project Structure

```text
cloudpilot/
├── infrastructure/
│   ├── global/              # Account-wide remote state, budgets, least-privilege IAM
│   ├── modules/             # Reusable modules: vpc, security, network, compute, monitoring, cost
│   ├── environments/        # Isolated stacks: lab, staging, prod
│   └── policy/              # OPA Rego (finops_security.rego) + static Python policy scanner
├── engine/
│   ├── models/              # Typed dataclasses for AWS inventory & FinOps reports
│   ├── collectors/          # Multi-region parallel AWS CLI v2 + STS read-only collector
│   ├── analyzers/           # Waste, security, drift, tag compliance, dry-run remediation, policy runner
│   ├── recommenders/        # Savings math, health & 6-pillar posture scores, Terraform HCL patches
│   ├── utils/               # Pricing ladder, GreenOps carbon data, SQLite history, Slack/Discord notifier
│   └── tests/               # Core engine unit tests
├── dashboard/               # Mobile-responsive Light/Dark UI, SVG charts, Connect modal, What-If simulator
├── experiments/             # Reproducible EXP-001 FinOps benchmark harness & JSON results
├── docs/                    # Architecture overview, ADR-0001, Experiment 001 report, incident runbook
├── scripts/                 # bootstrap.sh, run_finops_audit.sh, destroy_lab.sh
├── tests/                   # unit, integration, and dashboard server/UI E2E tests (17 tests)
└── .github/workflows/       # PR CI (Terraform + Policy + Python tests) & scheduled daily FinOps audit
```

---

## Verification & Quality Gates

- **Terraform:** `terraform fmt -check -recursive` + `terraform validate` across all 6 global/environment stacks
- **Policy-as-Code:** OPA Rego + `check_policies.py` enforcing IMDSv2, encrypted `gp3`, zero `0.0.0.0/0:22` SSH, and zero hardcoded AWS keys
- **Automated Tests:** 17 passing unit, integration, CLI E2E, and Dashboard HTTP/DOM-contract tests
- **Git Hygiene:** `.tfstate`, `.tfvars`, `backend.hcl`, `dashboard/data/*.json`, and `dashboard/data/*.db` strictly gitignored

---

## Author

Built by **Muhammad Ali Abbas Khan** as a senior-level Cloud / DevOps / FinOps & GreenOps engineering platform.
