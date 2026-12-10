"""AWS inventory & metrics collectors supporting both live (STS Read-Only) and demo modes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from engine.models import (
    CloudInventory,
    DriftItem,
    EBSVolumeInfo,
    EC2InstanceMetric,
    ElasticIPInfo,
)
from engine.utils.pricing import IDLE_EIP_MONTHLY_USD, ebs_monthly_cost, ec2_monthly_cost


def collect_demo_inventory(
    account_id: str = "579888123281",
    region: str = "eu-north-1",
) -> CloudInventory:
    """Return a realistic multi-environment AWS snapshot for zero-cost local development & tests."""
    return CloudInventory(
        account_id=account_id,
        region=region,
        mode="demo",
        ec2_instances=[
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00001",
                name="cloudpilot-lab-idle-worker",
                environment="lab",
                instance_type="t3.large",
                state="running",
                avg_cpu_7d=1.8,
                p95_cpu_7d=4.2,
                monthly_cost_usd=ec2_monthly_cost("t3.large"),
                tags={
                    "Project": "CloudPilot",
                    "Environment": "lab",
                    "ManagedBy": "Terraform",
                },
                imds_v2_enforced=True,
            ),
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00002",
                name="cloudpilot-staging-api",
                environment="staging",
                instance_type="t3.medium",
                state="running",
                avg_cpu_7d=11.4,
                p95_cpu_7d=26.0,
                monthly_cost_usd=ec2_monthly_cost("t3.medium"),
                tags={
                    "Project": "CloudPilot",
                    "Environment": "staging",
                    "ManagedBy": "Terraform",
                },
                imds_v2_enforced=True,
            ),
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00003",
                name="cloudpilot-prod-api",
                environment="prod",
                instance_type="m6i.xlarge",
                state="running",
                avg_cpu_7d=46.5,
                p95_cpu_7d=74.0,
                monthly_cost_usd=ec2_monthly_cost("m6i.xlarge"),
                tags={
                    "Project": "CloudPilot",
                    "Environment": "prod",
                    "ManagedBy": "Terraform",
                },
                imds_v2_enforced=True,
            ),
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00004",
                name="legacy-untagged-sandbox",
                environment="lab",
                instance_type="t3.small",
                state="running",
                avg_cpu_7d=8.5,
                p95_cpu_7d=18.0,
                monthly_cost_usd=ec2_monthly_cost("t3.small"),
                tags={"Name": "legacy-untagged-sandbox"},
                imds_v2_enforced=False,
            ),
        ],
        ebs_volumes=[
            EBSVolumeInfo(
                volume_id="vol-01112223334440001",
                size_gb=100,
                volume_type="gp2",
                state="available",
                encrypted=False,
                monthly_cost_usd=ebs_monthly_cost("gp2", 100),
                environment="lab",
                tags={"Project": "CloudPilot", "Environment": "lab"},
            ),
            EBSVolumeInfo(
                volume_id="vol-01112223334440002",
                size_gb=250,
                volume_type="gp2",
                state="in-use",
                encrypted=True,
                monthly_cost_usd=ebs_monthly_cost("gp2", 250),
                environment="staging",
                tags={
                    "Project": "CloudPilot",
                    "Environment": "staging",
                    "ManagedBy": "Terraform",
                },
            ),
            EBSVolumeInfo(
                volume_id="vol-01112223334440003",
                size_gb=80,
                volume_type="gp3",
                state="in-use",
                encrypted=True,
                monthly_cost_usd=ebs_monthly_cost("gp3", 80),
                environment="prod",
                tags={
                    "Project": "CloudPilot",
                    "Environment": "prod",
                    "ManagedBy": "Terraform",
                },
            ),
        ],
        elastic_ips=[
            ElasticIPInfo(
                allocation_id="eipalloc-0abc1234567890001",
                public_ip="13.53.100.42",
                associated=False,
                monthly_cost_usd=IDLE_EIP_MONTHLY_USD,
                environment="lab",
            ),
            ElasticIPInfo(
                allocation_id="eipalloc-0abc1234567890002",
                public_ip="13.53.100.99",
                associated=True,
                monthly_cost_usd=0.0,
                environment="prod",
            ),
        ],
        drift_items=[
            DriftItem(
                environment="staging",
                resource_address="module.security.aws_security_group.app",
                action="update",
                summary="Manual console ingress rule detected outside Terraform state",
            )
        ],
    )


def _create_boto3_session(region: str, profile: str | None, role_arn: str | None) -> Any:
    try:
        import boto3  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "boto3 is required for live AWS collection. Install it with: pip install boto3"
        ) from exc

    base_session = boto3.Session(profile_name=profile, region_name=region)
    if not role_arn:
        return base_session

    sts = base_session.client("sts")
    assumed = sts.assume_role(
        RoleArn=role_arn,
        RoleSessionName="cloudpilot-finops-collector",
        DurationSeconds=3600,
    )
    creds = assumed["Credentials"]
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=region,
    )


def _fetch_cpu_stats(cw_client: Any, instance_id: str) -> tuple[float, float]:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=7)
    resp = cw_client.get_metric_statistics(
        Namespace="AWS/EC2",
        MetricName="CPUUtilization",
        Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
        StartTime=start,
        EndTime=end,
        Period=3600,
        Statistics=["Average", "Maximum"],
    )
    points = resp.get("Datapoints", [])
    if not points:
        return 0.0, 0.0
    avgs = [p["Average"] for p in points if "Average" in p]
    maxes = sorted(p["Maximum"] for p in points if "Maximum" in p)
    avg_cpu = round(sum(avgs) / len(avgs), 2) if avgs else 0.0
    p95_idx = min(len(maxes) - 1, int(0.95 * len(maxes)))
    p95_cpu = round(maxes[p95_idx], 2) if maxes else 0.0
    return avg_cpu, p95_cpu


def collect_live_inventory(
    region: str = "eu-north-1",
    profile: str | None = "cloudpilot",
    role_arn: str | None = None,
) -> CloudInventory:
    """Collect live AWS inventory using the least-privilege CloudPilot read-only role."""
    session = _create_boto3_session(region=region, profile=profile, role_arn=role_arn)
    sts = session.client("sts")
    account_id = sts.get_caller_identity()["Account"]

    ec2 = session.client("ec2", region_name=region)
    cw = session.client("cloudwatch", region_name=region)

    instances: list[EC2InstanceMetric] = []
    for res in ec2.describe_instances().get("Reservations", []):
        for inst in res.get("Instances", []):
            state = inst["State"]["Name"]
            if state == "terminated":
                continue
            tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
            avg_cpu, p95_cpu = _fetch_cpu_stats(cw, inst["InstanceId"]) if state == "running" else (0.0, 0.0)
            itype = inst["InstanceType"]
            imds_v2 = inst.get("MetadataOptions", {}).get("HttpTokens") == "required"
            instances.append(
                EC2InstanceMetric(
                    instance_id=inst["InstanceId"],
                    name=tags.get("Name", inst["InstanceId"]),
                    environment=tags.get("Environment", "unknown"),
                    instance_type=itype,
                    state=state,
                    avg_cpu_7d=avg_cpu,
                    p95_cpu_7d=p95_cpu,
                    monthly_cost_usd=ec2_monthly_cost(itype) if state == "running" else 0.0,
                    tags=tags,
                    imds_v2_enforced=imds_v2,
                )
            )

    volumes: list[EBSVolumeInfo] = []
    for vol in ec2.describe_volumes().get("Volumes", []):
        tags = {t["Key"]: t["Value"] for t in vol.get("Tags", [])}
        vtype = vol["VolumeType"]
        size_gb = int(vol["Size"])
        volumes.append(
            EBSVolumeInfo(
                volume_id=vol["VolumeId"],
                size_gb=size_gb,
                volume_type=vtype,
                state=vol["State"],
                encrypted=bool(vol.get("Encrypted", False)),
                monthly_cost_usd=ebs_monthly_cost(vtype, size_gb),
                environment=tags.get("Environment", "unknown"),
                tags=tags,
            )
        )

    eips: list[ElasticIPInfo] = []
    for addr in ec2.describe_addresses().get("Addresses", []):
        associated = bool(addr.get("AssociationId"))
        eips.append(
            ElasticIPInfo(
                allocation_id=addr.get("AllocationId", addr.get("PublicIp", "unknown")),
                public_ip=addr.get("PublicIp", ""),
                associated=associated,
                monthly_cost_usd=0.0 if associated else IDLE_EIP_MONTHLY_USD,
            )
        )

    return CloudInventory(
        account_id=account_id,
        region=region,
        mode="live",
        ec2_instances=instances,
        ebs_volumes=volumes,
        elastic_ips=eips,
    )
