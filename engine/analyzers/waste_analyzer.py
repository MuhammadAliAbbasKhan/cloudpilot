"""FinOps waste, reliability, security, and governance analyzers across live AWS services."""

from __future__ import annotations

from dataclasses import dataclass

from engine.models import CloudInventory
from engine.utils.pricing import ebs_monthly_cost, ec2_monthly_cost, recommended_downsize

REQUIRED_TAGS = ("Project", "Environment", "ManagedBy")


@dataclass(frozen=True)
class Finding:
    category: str
    severity: str
    resource_id: str
    environment: str
    title: str
    rationale: str
    current_monthly_usd: float
    projected_monthly_usd: float
    risk_level: str
    reliability_note: str
    metadata: dict[str, str]


def analyze_inventory(inventory: CloudInventory) -> list[Finding]:
    """Analyze cloud inventory for FinOps waste, reliability risks, security, and tag drift."""
    findings: list[Finding] = []

    # 1. EC2 utilization, rightsizing, security, and tag checks
    for inst in inventory.ec2_instances:
        if inst.state == "running":
            if inst.avg_cpu_7d < 5.0 and inst.p95_cpu_7d < 15.0:
                if inst.environment != "prod":
                    projected = round(inst.monthly_cost_usd * 0.25, 2)
                    findings.append(
                        Finding(
                            category="idle_compute",
                            severity="high",
                            resource_id=inst.instance_id,
                            environment=inst.environment,
                            title=f"Idle EC2 instance {inst.name} ({inst.instance_type})",
                            rationale=(
                                f"7-day average CPU is {inst.avg_cpu_7d}% (p95 {inst.p95_cpu_7d}%). "
                                "Stopping outside business hours or downsizing eliminates ~75% idle cost."
                            ),
                            current_monthly_usd=inst.monthly_cost_usd,
                            projected_monthly_usd=projected,
                            risk_level="low",
                            reliability_note="Non-production workload with p95 CPU < 15%; safe to schedule or downsize.",
                            metadata={
                                "instance_type": inst.instance_type,
                                "target_type": recommended_downsize(inst.instance_type) or "t3.micro",
                                "resource_name": inst.name,
                            },
                        )
                    )
            elif inst.avg_cpu_7d < 20.0 and inst.p95_cpu_7d < 40.0:
                target = recommended_downsize(inst.instance_type)
                if target and not (inst.environment == "prod" and inst.p95_cpu_7d >= 35.0):
                    projected = ec2_monthly_cost(target)
                    findings.append(
                        Finding(
                            category="rightsizing",
                            severity="medium",
                            resource_id=inst.instance_id,
                            environment=inst.environment,
                            title=f"Rightsize {inst.name}: {inst.instance_type} -> {target}",
                            rationale=(
                                f"7-day average CPU is {inst.avg_cpu_7d}% and p95 peak is {inst.p95_cpu_7d}%. "
                                f"One-step downsize to {target} retains >60% peak headroom."
                            ),
                            current_monthly_usd=inst.monthly_cost_usd,
                            projected_monthly_usd=projected,
                            risk_level="low" if inst.environment != "prod" else "medium",
                            reliability_note=(
                                f"Peak p95 CPU ({inst.p95_cpu_7d}%) stays well below the 75% saturation guardrail."
                            ),
                            metadata={
                                "instance_type": inst.instance_type,
                                "target_type": target,
                                "resource_name": inst.name,
                            },
                        )
                    )

        if not inst.imds_v2_enforced:
            findings.append(
                Finding(
                    category="security_risk",
                    severity="high",
                    resource_id=inst.instance_id,
                    environment=inst.environment,
                    title=f"IMDSv2 not enforced on {inst.name}",
                    rationale="Instance permits IMDSv1, exposing IAM role credentials to SSRF attacks.",
                    current_monthly_usd=0.0,
                    projected_monthly_usd=0.0,
                    risk_level="high",
                    reliability_note="Zero downtime when modern AWS SDKs are installed.",
                    metadata={"resource_name": inst.name},
                )
            )

        missing_tags = [k for k in REQUIRED_TAGS if k not in inst.tags]
        if missing_tags:
            findings.append(
                Finding(
                    category="tag_governance",
                    severity="low",
                    resource_id=inst.instance_id,
                    environment=inst.environment,
                    title=f"Missing FinOps tags on {inst.name}: {', '.join(missing_tags)}",
                    rationale="Untagged workloads create blind spots in AWS Cost Explorer allocation.",
                    current_monthly_usd=0.0,
                    projected_monthly_usd=0.0,
                    risk_level="low",
                    reliability_note="Metadata-only update; zero runtime impact.",
                    metadata={"missing_tags": ",".join(missing_tags), "resource_name": inst.name},
                )
            )

    # 2. EBS unattached volumes, gp2->gp3 migrations, and encryption checks
    for vol in inventory.ebs_volumes:
        if vol.state == "available":
            findings.append(
                Finding(
                    category="unattached_ebs",
                    severity="high",
                    resource_id=vol.volume_id,
                    environment=vol.environment,
                    title=f"Unattached EBS volume {vol.volume_id} ({vol.size_gb} GiB {vol.volume_type})",
                    rationale="Orphaned volume incurs 100% storage cost while attached to no instance.",
                    current_monthly_usd=vol.monthly_cost_usd,
                    projected_monthly_usd=0.0,
                    risk_level="low",
                    reliability_note="Take a final EBS snapshot before deleting if data retention is uncertain.",
                    metadata={"size_gb": str(vol.size_gb), "volume_type": vol.volume_type},
                )
            )
        elif vol.volume_type == "gp2":
            projected = ebs_monthly_cost("gp3", vol.size_gb)
            findings.append(
                Finding(
                    category="storage_modernization",
                    severity="medium",
                    resource_id=vol.volume_id,
                    environment=vol.environment,
                    title=f"Migrate {vol.volume_id} ({vol.size_gb} GiB) from gp2 to gp3",
                    rationale="gp3 provides 3,000 baseline IOPS at ~20% lower cost than gp2.",
                    current_monthly_usd=vol.monthly_cost_usd,
                    projected_monthly_usd=projected,
                    risk_level="low",
                    reliability_note="Online EBS ModifyVolume migration with zero instance downtime.",
                    metadata={"size_gb": str(vol.size_gb), "volume_type": "gp2"},
                )
            )

        if not vol.encrypted:
            findings.append(
                Finding(
                    category="security_risk",
                    severity="high",
                    resource_id=vol.volume_id,
                    environment=vol.environment,
                    title=f"Unencrypted EBS volume {vol.volume_id}",
                    rationale="Volume lacks encryption at rest, violating CloudPilot security policy.",
                    current_monthly_usd=0.0,
                    projected_monthly_usd=0.0,
                    risk_level="high",
                    reliability_note="Snapshot -> copy encrypted -> replace via Terraform.",
                    metadata={"volume_id": vol.volume_id},
                )
            )

    # 3. Unassociated Elastic IPs
    for eip in inventory.elastic_ips:
        if not eip.associated:
            findings.append(
                Finding(
                    category="unused_eip",
                    severity="medium",
                    resource_id=eip.allocation_id,
                    environment=eip.environment,
                    title=f"Unused Elastic IP {eip.public_ip} ({eip.allocation_id})",
                    rationale="Unassociated IPv4 Elastic IPs incur $3.65/month idle charges in AWS.",
                    current_monthly_usd=eip.monthly_cost_usd,
                    projected_monthly_usd=0.0,
                    risk_level="low",
                    reliability_note="Verify DNS records no longer reference this IP before releasing.",
                    metadata={"public_ip": eip.public_ip},
                )
            )

    # 4. Live S3 Security & Governance Checks
    for bucket in inventory.s3_buckets:
        env_tag = bucket.tags.get("Environment", "global")
        if not bucket.public_access_blocked:
            findings.append(
                Finding(
                    category="security_risk",
                    severity="high",
                    resource_id=bucket.name,
                    environment=env_tag,
                    title=f"S3 bucket {bucket.name} lacks full Public Access Block",
                    rationale="Buckets without all 4 Public Access Block flags risk accidental public data leaks.",
                    current_monthly_usd=0.0,
                    projected_monthly_usd=0.0,
                    risk_level="high",
                    reliability_note="Safe for internal/state buckets; verify website hosting before applying.",
                    metadata={"bucket_name": bucket.name},
                )
            )
        if not bucket.encrypted:
            findings.append(
                Finding(
                    category="security_risk",
                    severity="high",
                    resource_id=bucket.name,
                    environment=env_tag,
                    title=f"S3 bucket {bucket.name} lacks default encryption",
                    rationale="All S3 buckets should enforce AES256 or KMS encryption at rest.",
                    current_monthly_usd=0.0,
                    projected_monthly_usd=0.0,
                    risk_level="high",
                    reliability_note="Zero downtime when enabling default SSE-S3 encryption.",
                    metadata={"bucket_name": bucket.name},
                )
            )
        if not bucket.versioning_enabled:
            findings.append(
                Finding(
                    category="reliability_risk",
                    severity="medium",
                    resource_id=bucket.name,
                    environment=env_tag,
                    title=f"S3 bucket {bucket.name} has versioning disabled",
                    rationale="Versioning protects against accidental object deletion or overwrite.",
                    current_monthly_usd=0.0,
                    projected_monthly_usd=0.0,
                    risk_level="low",
                    reliability_note="Zero runtime impact; add a lifecycle policy to expire old versions.",
                    metadata={"bucket_name": bucket.name},
                )
            )

    # 5. Live Security Group Exposure Check
    for sg in inventory.security_groups:
        if sg.open_ssh_world:
            findings.append(
                Finding(
                    category="security_risk",
                    severity="high",
                    resource_id=sg.group_id,
                    environment="global",
                    title=f"Security Group {sg.group_name} ({sg.group_id}) allows SSH from 0.0.0.0/0",
                    rationale="World-open SSH port 22 exposes instances to automated brute-force attacks.",
                    current_monthly_usd=0.0,
                    projected_monthly_usd=0.0,
                    risk_level="high",
                    reliability_note="Replace 0.0.0.0/0 with your specific office/VPN CIDR or AWS SSM Session Manager.",
                    metadata={"group_id": sg.group_id},
                )
            )

    # 6. Live Account Budget Guardrail Check (only in live mode)
    if inventory.mode == "live" and not inventory.budgets:
        findings.append(
            Finding(
                category="cost_governance",
                severity="high",
                resource_id=inventory.account_id,
                environment="global",
                title="No AWS Cost Budget configured on account",
                rationale="Without an AWS Budget, runaway cloud spend goes unnoticed until billing closes.",
                current_monthly_usd=0.0,
                projected_monthly_usd=0.0,
                risk_level="high",
                reliability_note="Deploy infrastructure/global/budgets to add free monthly budget alerts.",
                metadata={},
            )
        )

    return findings
