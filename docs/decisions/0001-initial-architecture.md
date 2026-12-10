# ADR 0001: Initial Platform & FinOps Architecture

- **Status:** Accepted
- **Date:** 2026-12-10
- **Decision Makers:** CloudPilot Maintainer

---

## Context

CloudPilot combines Infrastructure-as-Code (Terraform), AWS cost/telemetry analysis (Python), Policy-as-Code, and FinOps experiments. Without clear boundaries from day one, Terraform state can become corrupted, AWS credentials can be over-privileged, and lab experiments can create untracked cloud costs.

## Decision

We adopt the following foundational architecture for Phase 0:

1. **Monorepo Layout**: Keep Terraform (`infrastructure/`), the Python FinOps engine (`engine/`), documentation (`docs/`), experiments (`experiments/`), and CI/CD (`.github/workflows/`) together for atomic changes and unified versioning.
2. **Remote State with Locking**: Store Terraform state in an encrypted, versioned, private S3 bucket (`cloudpilot-tfstate-<account_id>`) with DynamoDB locking (`cloudpilot-terraform-locks`).
3. **Partial Backend Configuration**: Use `backend "s3" {}` in environment roots with gitignored `backend.hcl` files (documented by `backend.hcl.example`) so Account IDs are never hardcoded in source control.
4. **Budgets Before Workloads**: Deploy monthly AWS Budget alerts (`50%` actual, `80%` actual, `100%` forecasted) prior to provisioning compute resources.
5. **Least-Privilege Separation**: Give the Python FinOps engine an assumable **read-only** IAM role (`cloudpilot-finops-engine-role`, 1-hour STS sessions) and scope Terraform state permissions strictly to the CloudPilot state bucket and lock table.
6. **Provider-Level Default Tagging**: Enforce `default_tags` (`Project`, `Environment`, `ManagedBy`) on environment providers so every deployed resource is automatically attributable in AWS Cost Explorer.

## Alternatives Considered

- **Local Terraform State**: Rejected — unsafe for CI/CD, no locking, and risks committing sensitive state data.
- **Single IAM User with AdministratorAccess**: Rejected — violates least privilege and creates unacceptable blast radius if credentials leak.
- **Direct Python Mutation of AWS Resources**: Rejected — causes Terraform drift; all changes must be proposed as Terraform diffs.

## Consequences

- **Positive**: Production-grade security posture, safe experimentation under a hard budget guardrail, clean environment isolation, and accurate FinOps cost tagging out of the box.
- **Trade-off**: Slightly more upfront bootstrap work (applying `global/state`, `global/budgets`, and `global/iam` before `environments/lab`), which mirrors real enterprise cloud landing zones.
