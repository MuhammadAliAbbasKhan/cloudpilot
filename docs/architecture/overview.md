# CloudPilot Architecture Overview

## Purpose

CloudPilot is a modular Cloud Infrastructure & FinOps platform built around a strict separation between **provisioning** (Terraform) and **observability / optimization intelligence** (Python FinOps Engine).

---

## High-Level System Architecture

```text
+-------------------------------------------------------------------+
|                         CloudPilot Monorepo                       |
+-------------------------------------------------------------------+
|                                                                   |
|  [1] Infrastructure Control Plane (Terraform)                     |
|      ├── infrastructure/global/state    -> S3 + DynamoDB locking  |
|      ├── infrastructure/global/budgets  -> Monthly cost alerts    |
|      ├── infrastructure/global/iam      -> Least-privilege roles  |
|      ├── infrastructure/modules/        -> Reusable AWS modules   |
|      └── infrastructure/environments/   -> lab / staging / prod   |
|                                                                   |
|  [2] FinOps Intelligence Plane (Python Engine - Read-Only)        |
|      ├── engine/collectors/             -> Cost Explorer, CW, EC2 |
|      ├── engine/analyzers/              -> Waste, drift, risk     |
|      └── engine/recommenders/           -> Safe TF change plans   |
|                                                                   |
|  [3] Governance, Verification & Delivery                          |
|      ├── infrastructure/policy/         -> Policy-as-Code         |
|      ├── experiments/                   -> Before/after benchmarks|
|      └── .github/workflows/             -> CI/CD automation       |
+-------------------------------------------------------------------+
```

---

## Key Architectural Principles

1. **Blast-Radius Isolation**
   - Account-wide foundations (`global/`) are separated from workload environments (`lab`, `staging`, `prod`), each with its own state key (`environments/<env>/terraform.tfstate`).
2. **Read-Only Intelligence, Declarative Execution**
   - The Python FinOps engine assumes `cloudpilot-finops-engine-role`, which has **read-only** AWS permissions.
   - All infrastructure changes flow through Terraform plans and reviews — never unreviewed imperative SDK mutations.
3. **Cost-First Guardrails**
   - AWS Budgets (`50%` actual, `80%` actual, `100%` forecasted) and mandatory `default_tags` (`Project`, `Environment`, `ManagedBy`) are enforced before deploying compute resources.
4. **Zero Hardcoded Secrets or Account IDs**
   - Account IDs are resolved dynamically via `data "aws_caller_identity"` or supplied via gitignored `backend.hcl` / `terraform.tfvars` files paired with committed `.example` templates.
