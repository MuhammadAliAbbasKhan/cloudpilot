"""Live AWS inventory & FinOps telemetry collector using AWS CLI v2 + STS Read-Only Role.

Zero third-party Python dependencies required for live collection:
uses temporary STS credentials via `aws sts assume-role` onto `cloudpilot-finops-engine-role`.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Any

from engine.models import (
    BudgetInfo,
    CloudInventory,
    DailyCostPoint,
    DriftItem,
    DynamoDBTableInfo,
    EBSVolumeInfo,
    EC2InstanceMetric,
    ElasticIPInfo,
    IAMSummaryInfo,
    S3BucketInfo,
    SecurityGroupInfo,
    ServiceCostItem,
    VPCInfo,
)
from engine.utils.pricing import IDLE_EIP_MONTHLY_USD, ebs_monthly_cost, ec2_monthly_cost


def _run_aws_json(
    args: list[str],
    env: dict[str, str],
    ignore_errors: bool = False,
) -> tuple[Any, str | None]:
    """Execute an AWS CLI v2 command and return parsed JSON output."""
    cmd = ["aws", *args, "--output", "json"]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        err = proc.stderr.strip() or f"aws {' '.join(args[:2])} exited {proc.returncode}"
        if ignore_errors:
            return None, err
        raise RuntimeError(err)
    stdout = proc.stdout.strip()
    if not stdout:
        return {}, None
    return json.loads(stdout), None


def list_aws_profiles() -> list[str]:
    """Discover all AWS CLI profiles configured on the user's machine."""
    if not shutil.which("aws"):
        return []
    proc = subprocess.run(
        ["aws", "configure", "list-profiles"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def _build_aws_env(
    region: str,
    profile: str | None,
    role_arn: str | None,
    auto_assume_role: bool = True,
    access_key_id: str | None = None,
    secret_access_key: str | None = None,
    session_token: str | None = None,
) -> dict[str, str]:
    """Build subprocess environment from profile or in-memory session keys, assuming read-only role if available."""
    env = os.environ.copy()
    env["AWS_DEFAULT_REGION"] = region

    if access_key_id and secret_access_key:
        env.pop("AWS_PROFILE", None)
        env["AWS_ACCESS_KEY_ID"] = access_key_id
        env["AWS_SECRET_ACCESS_KEY"] = secret_access_key
        if session_token:
            env["AWS_SESSION_TOKEN"] = session_token
        else:
            env.pop("AWS_SESSION_TOKEN", None)
    elif profile:
        env["AWS_PROFILE"] = profile
        env.pop("AWS_ACCESS_KEY_ID", None)
        env.pop("AWS_SECRET_ACCESS_KEY", None)
        env.pop("AWS_SESSION_TOKEN", None)

    target_role_arn = (role_arn or "").strip() or None
    explicit_role = bool(target_role_arn)

    if not target_role_arn and auto_assume_role:
        ident, err = _run_aws_json(["sts", "get-caller-identity"], env=env, ignore_errors=True)
        if not err and ident and ident.get("Account"):
            target_role_arn = f"arn:aws:iam::{ident['Account']}:role/cloudpilot-finops-engine-role"

    if not target_role_arn:
        return env

    assumed, err = _run_aws_json(
        [
            "sts",
            "assume-role",
            "--role-arn",
            target_role_arn,
            "--role-session-name",
            "cloudpilot-live-finops",
            "--duration-seconds",
            "3600",
        ],
        env=env,
        ignore_errors=not explicit_role,
    )
    if err or not assumed:
        if explicit_role:
            raise RuntimeError(f"Failed to assume role {target_role_arn}: {err}")
        # Graceful fallback for brand-new accounts that haven't deployed global/iam yet
        return env

    creds = assumed["Credentials"]
    role_env = os.environ.copy()
    role_env.pop("AWS_PROFILE", None)
    role_env["AWS_ACCESS_KEY_ID"] = creds["AccessKeyId"]
    role_env["AWS_SECRET_ACCESS_KEY"] = creds["SecretAccessKey"]
    role_env["AWS_SESSION_TOKEN"] = creds["SessionToken"]
    role_env["AWS_DEFAULT_REGION"] = region
    return role_env


def _fetch_cpu_stats_cli(env: dict[str, str], region: str, instance_id: str) -> tuple[float, float]:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=7)
    resp, _ = _run_aws_json(
        [
            "cloudwatch",
            "get-metric-statistics",
            "--region",
            region,
            "--namespace",
            "AWS/EC2",
            "--metric-name",
            "CPUUtilization",
            "--dimensions",
            f"Name=InstanceId,Value={instance_id}",
            "--start-time",
            start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "--end-time",
            end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "--period",
            "3600",
            "--statistics",
            "Average",
            "Maximum",
        ],
        env=env,
        ignore_errors=True,
    )
    points = (resp or {}).get("Datapoints", [])
    if not points:
        return 0.0, 0.0
    avgs = [float(p["Average"]) for p in points if "Average" in p]
    maxes = sorted(float(p["Maximum"]) for p in points if "Maximum" in p)
    avg_cpu = round(sum(avgs) / len(avgs), 2) if avgs else 0.0
    p95_idx = min(len(maxes) - 1, int(0.95 * len(maxes)))
    p95_cpu = round(maxes[p95_idx], 2) if maxes else 0.0
    return avg_cpu, p95_cpu


def _collect_s3_buckets(env: dict[str, str]) -> list[S3BucketInfo]:
    data, _ = _run_aws_json(["s3api", "list-buckets"], env=env, ignore_errors=True)
    buckets: list[S3BucketInfo] = []
    for b in (data or {}).get("Buckets", []):
        name = b["Name"]
        loc, _ = _run_aws_json(
            ["s3api", "get-bucket-location", "--bucket", name], env=env, ignore_errors=True
        )
        b_region = (loc or {}).get("LocationConstraint") or "us-east-1"

        ver, _ = _run_aws_json(
            ["s3api", "get-bucket-versioning", "--bucket", name], env=env, ignore_errors=True
        )
        versioning = (ver or {}).get("Status") == "Enabled"

        enc, _ = _run_aws_json(
            ["s3api", "get-bucket-encryption", "--bucket", name], env=env, ignore_errors=True
        )
        encrypted = bool((enc or {}).get("ServerSideEncryptionConfiguration", {}).get("Rules"))

        pab, _ = _run_aws_json(
            ["s3api", "get-public-access-block", "--bucket", name], env=env, ignore_errors=True
        )
        cfg = (pab or {}).get("PublicAccessBlockConfiguration", {})
        public_blocked = all(
            bool(cfg.get(k, False))
            for k in (
                "BlockPublicAcls",
                "IgnorePublicAcls",
                "BlockPublicPolicy",
                "RestrictPublicBuckets",
            )
        )

        tag_resp, _ = _run_aws_json(
            ["s3api", "get-bucket-tagging", "--bucket", name], env=env, ignore_errors=True
        )
        tags = {t["Key"]: t["Value"] for t in (tag_resp or {}).get("TagSet", [])}

        buckets.append(
            S3BucketInfo(
                name=name,
                region=b_region,
                versioning_enabled=versioning,
                encrypted=encrypted,
                public_access_blocked=public_blocked,
                tags=tags,
            )
        )
    return buckets


def _collect_dynamodb_tables(env: dict[str, str], region: str) -> list[DynamoDBTableInfo]:
    data, _ = _run_aws_json(
        ["dynamodb", "list-tables", "--region", region], env=env, ignore_errors=True
    )
    tables: list[DynamoDBTableInfo] = []
    for name in (data or {}).get("TableNames", []):
        desc, _ = _run_aws_json(
            ["dynamodb", "describe-table", "--region", region, "--table-name", name],
            env=env,
            ignore_errors=True,
        )
        t = (desc or {}).get("Table", {})
        billing = t.get("BillingModeSummary", {}).get("BillingMode", "PROVISIONED")
        tables.append(
            DynamoDBTableInfo(
                name=name,
                status=t.get("TableStatus", "UNKNOWN"),
                billing_mode=billing,
                item_count=int(t.get("ItemCount", 0)),
                size_bytes=int(t.get("TableSizeBytes", 0)),
            )
        )
    return tables


def _collect_budgets(env: dict[str, str], account_id: str) -> list[BudgetInfo]:
    data, _ = _run_aws_json(
        ["budgets", "describe-budgets", "--account-id", account_id],
        env=env,
        ignore_errors=True,
    )
    budgets: list[BudgetInfo] = []
    for b in (data or {}).get("Budgets", []):
        limit = float(b.get("BudgetLimit", {}).get("Amount", 0.0))
        calc = b.get("CalculatedSpend", {})
        actual = float(calc.get("ActualSpend", {}).get("Amount", 0.0))
        forecast = float(calc.get("ForecastedSpend", {}).get("Amount", actual))
        budgets.append(
            BudgetInfo(
                name=b.get("BudgetName", "unnamed"),
                limit_usd=round(limit, 2),
                actual_spend_usd=round(actual, 2),
                forecasted_spend_usd=round(forecast, 2),
                time_unit=b.get("TimeUnit", "MONTHLY"),
            )
        )
    return budgets


def _collect_iam_summary(env: dict[str, str]) -> IAMSummaryInfo:
    users_data, _ = _run_aws_json(["iam", "list-users"], env=env, ignore_errors=True)
    roles_data, _ = _run_aws_json(["iam", "list-roles"], env=env, ignore_errors=True)
    pol_data, _ = _run_aws_json(
        ["iam", "list-policies", "--scope", "Local"], env=env, ignore_errors=True
    )

    users = [u["UserName"] for u in (users_data or {}).get("Users", [])]
    roles = [
        r["RoleName"]
        for r in (roles_data or {}).get("Roles", [])
        if not r["RoleName"].startswith("AWSServiceRoleFor")
    ]
    policies = [p["PolicyName"] for p in (pol_data or {}).get("Policies", [])]
    return IAMSummaryInfo(users=users, roles=roles, custom_policies=policies)


def _collect_vpcs_and_sgs(env: dict[str, str], region: str) -> tuple[list[VPCInfo], list[SecurityGroupInfo]]:
    vpc_data, _ = _run_aws_json(
        ["ec2", "describe-vpcs", "--region", region], env=env, ignore_errors=True
    )
    vpcs: list[VPCInfo] = []
    for v in (vpc_data or {}).get("Vpcs", []):
        tags = {t["Key"]: t["Value"] for t in v.get("Tags", [])}
        vpcs.append(
            VPCInfo(
                vpc_id=v["VpcId"],
                cidr_block=v.get("CidrBlock", ""),
                is_default=bool(v.get("IsDefault", False)),
                state=v.get("State", "available"),
                name=tags.get("Name", "default-vpc" if v.get("IsDefault") else v["VpcId"]),
            )
        )

    sg_data, _ = _run_aws_json(
        ["ec2", "describe-security-groups", "--region", region], env=env, ignore_errors=True
    )
    sgs: list[SecurityGroupInfo] = []
    for sg in (sg_data or {}).get("SecurityGroups", []):
        perms = sg.get("IpPermissions", [])
        open_ssh = False
        for p in perms:
            from_p = p.get("FromPort")
            to_p = p.get("ToPort")
            proto = p.get("IpProtocol")
            cidrs = [r.get("CidrIp") for r in p.get("IpRanges", [])]
            if "0.0.0.0/0" in cidrs and (
                proto == "-1" or (from_p is not None and to_p is not None and from_p <= 22 <= to_p)
            ):
                open_ssh = True
        sgs.append(
            SecurityGroupInfo(
                group_id=sg["GroupId"],
                group_name=sg.get("GroupName", ""),
                vpc_id=sg.get("VpcId", ""),
                open_ssh_world=open_ssh,
                ingress_rule_count=len(perms),
            )
        )
    return vpcs, sgs


def _collect_cost_explorer(
    env: dict[str, str], days: int = 14
) -> tuple[list[DailyCostPoint], list[ServiceCostItem], str]:
    """Query AWS Cost Explorer for daily cost series and service totals."""
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=days)).isoformat()
    end = today.isoformat()

    daily_resp, daily_err = _run_aws_json(
        [
            "ce",
            "get-cost-and-usage",
            "--region",
            "us-east-1",
            "--time-period",
            f"Start={start},End={end}",
            "--granularity",
            "DAILY",
            "--metrics",
            "UnblendedCost",
        ],
        env=env,
        ignore_errors=True,
    )

    daily_points: list[DailyCostPoint] = []
    if daily_resp and daily_resp.get("ResultsByTime"):
        for row in daily_resp["ResultsByTime"]:
            dt = row["TimePeriod"]["Start"]
            amt = float(row.get("Total", {}).get("UnblendedCost", {}).get("Amount", 0.0))
            daily_points.append(DailyCostPoint(date=dt, amount_usd=round(amt, 4)))
        status = "active"
    else:
        # Provide real date spine with $0.00 when Cost Explorer is newly activating
        for offset in range(days, 0, -1):
            dt = (today - timedelta(days=offset)).isoformat()
            daily_points.append(DailyCostPoint(date=dt, amount_usd=0.0))
        status = f"activating ({daily_err.splitlines()[0]})" if daily_err else "no_data"

    svc_resp, _ = _run_aws_json(
        [
            "ce",
            "get-cost-and-usage",
            "--region",
            "us-east-1",
            "--time-period",
            f"Start={start},End={end}",
            "--granularity",
            "MONTHLY",
            "--metrics",
            "UnblendedCost",
            "--group-by",
            "Type=DIMENSION,Key=SERVICE",
        ],
        env=env,
        ignore_errors=True,
    )
    svc_totals: dict[str, float] = {}
    for row in (svc_resp or {}).get("ResultsByTime", []):
        for g in row.get("Groups", []):
            name = g["Keys"][0]
            amt = float(g.get("Metrics", {}).get("UnblendedCost", {}).get("Amount", 0.0))
            svc_totals[name] = round(svc_totals.get(name, 0.0) + amt, 4)

    services = [
        ServiceCostItem(service=k, amount_usd=v)
        for k, v in sorted(svc_totals.items(), key=lambda kv: -kv[1])
        if v > 0
    ]
    return daily_points, services, status


DEFAULT_FALLBACK_REGIONS = [
    "eu-north-1",
    "eu-west-1",
    "eu-central-1",
    "us-east-1",
    "us-east-2",
    "us-west-2",
    "ap-southeast-1",
    "ap-south-1",
]


def _list_enabled_regions(env: dict[str, str], primary_region: str) -> list[str]:
    data, err = _run_aws_json(
        [
            "ec2",
            "describe-regions",
            "--region",
            primary_region,
            "--filters",
            "Name=opt-in-status,Values=opt-in-not-required,opted-in",
        ],
        env=env,
        ignore_errors=True,
    )
    if err or not data or not data.get("Regions"):
        regions = list(DEFAULT_FALLBACK_REGIONS)
        if primary_region not in regions:
            regions.insert(0, primary_region)
        return regions
    regions = sorted(r["RegionName"] for r in data["Regions"] if r.get("RegionName"))
    if primary_region in regions:
        regions.remove(primary_region)
        regions.insert(0, primary_region)
    return regions


def _collect_single_region_compute_and_net(
    env: dict[str, str], region: str
) -> dict[str, Any]:
    """Collect EC2, EBS, EIP, VPC, and Security Groups for one AWS region."""
    ec2_data, _ = _run_aws_json(
        ["ec2", "describe-instances", "--region", region], env=env, ignore_errors=True
    )
    instances: list[EC2InstanceMetric] = []
    for res in (ec2_data or {}).get("Reservations", []):
        for inst in res.get("Instances", []):
            state = inst["State"]["Name"]
            if state == "terminated":
                continue
            tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
            avg_cpu, p95_cpu = (
                _fetch_cpu_stats_cli(env, region, inst["InstanceId"])
                if state == "running"
                else (0.0, 0.0)
            )
            itype = inst["InstanceType"]
            imds_v2 = inst.get("MetadataOptions", {}).get("HttpTokens") == "required"
            instances.append(
                EC2InstanceMetric(
                    instance_id=inst["InstanceId"],
                    name=f"{tags.get('Name', inst['InstanceId'])} [{region}]",
                    environment=tags.get("Environment", "untagged"),
                    instance_type=itype,
                    state=state,
                    avg_cpu_7d=avg_cpu,
                    p95_cpu_7d=p95_cpu,
                    monthly_cost_usd=ec2_monthly_cost(itype) if state == "running" else 0.0,
                    tags=tags,
                    imds_v2_enforced=imds_v2,
                )
            )

    vol_data, _ = _run_aws_json(
        ["ec2", "describe-volumes", "--region", region], env=env, ignore_errors=True
    )
    volumes: list[EBSVolumeInfo] = []
    for vol in (vol_data or {}).get("Volumes", []):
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
                environment=tags.get("Environment", "untagged"),
                tags=tags,
            )
        )

    eip_data, _ = _run_aws_json(
        ["ec2", "describe-addresses", "--region", region], env=env, ignore_errors=True
    )
    eips: list[ElasticIPInfo] = []
    for addr in (eip_data or {}).get("Addresses", []):
        associated = bool(addr.get("AssociationId"))
        eips.append(
            ElasticIPInfo(
                allocation_id=addr.get("AllocationId", addr.get("PublicIp", "unknown")),
                public_ip=addr.get("PublicIp", ""),
                associated=associated,
                monthly_cost_usd=0.0 if associated else IDLE_EIP_MONTHLY_USD,
            )
        )

    vpcs, sgs = _collect_vpcs_and_sgs(env, region)
    zombies = (
        sum(1 for v in volumes if v.state == "available")
        + sum(1 for e in eips if not e.associated)
        + sum(1 for i in instances if i.state == "running" and i.avg_cpu_7d < 5.0)
    )
    return {
        "region": region,
        "ec2": instances,
        "ebs": volumes,
        "eips": eips,
        "vpcs": vpcs,
        "sgs": sgs,
        "summary": {
            "ec2": len(instances),
            "ebs": len(volumes),
            "eips": len(eips),
            "vpcs": len(vpcs),
            "sgs": len(sgs),
            "zombies": zombies,
        },
    }


def collect_live_inventory(
    region: str = "eu-north-1",
    profile: str | None = None,
    role_arn: str | None = None,
    auto_assume_role: bool = True,
    access_key_id: str | None = None,
    secret_access_key: str | None = None,
    session_token: str | None = None,
    scan_all_regions: bool = False,
) -> CloudInventory:
    """Collect 100% live AWS telemetry across one or ALL enabled AWS regions."""
    env = _build_aws_env(
        region=region,
        profile=profile,
        role_arn=role_arn,
        auto_assume_role=auto_assume_role,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        session_token=session_token,
    )
    identity, err = _run_aws_json(["sts", "get-caller-identity"], env=env)
    if err or not identity:
        raise RuntimeError(f"Failed AWS STS get-caller-identity: {err}")

    account_id = identity["Account"]
    identity_arn = identity["Arn"]

    target_regions = _list_enabled_regions(env, region) if scan_all_regions else [region]

    instances: list[EC2InstanceMetric] = []
    volumes: list[EBSVolumeInfo] = []
    eips: list[ElasticIPInfo] = []
    vpcs: list[VPCInfo] = []
    security_groups: list[SecurityGroupInfo] = []
    regional_breakdown: dict[str, dict[str, int]] = {}

    if len(target_regions) == 1:
        res = _collect_single_region_compute_and_net(env, target_regions[0])
        instances.extend(res["ec2"])
        volumes.extend(res["ebs"])
        eips.extend(res["eips"])
        vpcs.extend(res["vpcs"])
        security_groups.extend(res["sgs"])
        regional_breakdown[res["region"]] = res["summary"]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = {
                pool.submit(_collect_single_region_compute_and_net, env, r): r
                for r in target_regions
            }
            for fut in concurrent.futures.as_completed(futures):
                res = fut.result()
                instances.extend(res["ec2"])
                volumes.extend(res["ebs"])
                eips.extend(res["eips"])
                vpcs.extend(res["vpcs"])
                security_groups.extend(res["sgs"])
                regional_breakdown[res["region"]] = res["summary"]

    s3_buckets = _collect_s3_buckets(env)
    dynamodb_tables = _collect_dynamodb_tables(env, region)
    budgets = _collect_budgets(env, account_id)
    iam_summary = _collect_iam_summary(env)
    daily_costs, service_costs, ce_status = _collect_cost_explorer(env)

    # Sort regional breakdown with primary region first
    ordered_breakdown = {r: regional_breakdown[r] for r in target_regions if r in regional_breakdown}

    return CloudInventory(
        account_id=account_id,
        region=region,
        mode="live",
        identity_arn=identity_arn,
        ec2_instances=instances,
        ebs_volumes=volumes,
        elastic_ips=eips,
        s3_buckets=s3_buckets,
        dynamodb_tables=dynamodb_tables,
        budgets=budgets,
        vpcs=vpcs,
        security_groups=security_groups,
        iam_summary=iam_summary,
        daily_costs=daily_costs,
        service_costs=service_costs,
        cost_explorer_status=ce_status,
        scanned_regions=target_regions,
        regional_breakdown=ordered_breakdown,
        drift_items=[],
    )


def collect_demo_inventory(
    account_id: str = "000000000000",
    region: str = "eu-north-1",
) -> CloudInventory:
    """Offline synthetic fixture used strictly for deterministic unit tests and EXP-001 benchmarks."""
    return CloudInventory(
        account_id=account_id,
        region=region,
        mode="demo",
        identity_arn=f"arn:aws:sts::{account_id}:assumed-role/cloudpilot-finops-engine-role/test",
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
                tags={"Project": "CloudPilot", "Environment": "lab", "ManagedBy": "Terraform"},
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
                tags={"Project": "CloudPilot", "Environment": "staging", "ManagedBy": "Terraform"},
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
                tags={"Project": "CloudPilot", "Environment": "prod", "ManagedBy": "Terraform"},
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
                tags={"Project": "CloudPilot", "Environment": "staging", "ManagedBy": "Terraform"},
            ),
            EBSVolumeInfo(
                volume_id="vol-01112223334440003",
                size_gb=80,
                volume_type="gp3",
                state="in-use",
                encrypted=True,
                monthly_cost_usd=ebs_monthly_cost("gp3", 80),
                environment="prod",
                tags={"Project": "CloudPilot", "Environment": "prod", "ManagedBy": "Terraform"},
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
        dynamodb_tables=[
            DynamoDBTableInfo(
                name="cloudpilot-terraform-locks",
                status="ACTIVE",
                billing_mode="PAY_PER_REQUEST",
                item_count=3,
                size_bytes=1024,
            )
        ],
        budgets=[
            BudgetInfo(
                name="cloudpilot-monthly-budget",
                limit_usd=350.0,
                actual_spend_usd=303.50,
                forecasted_spend_usd=338.20,
                time_unit="MONTHLY",
            )
        ],
        vpcs=[
            VPCInfo(
                vpc_id="vpc-0demo111122223333",
                cidr_block="10.10.0.0/16",
                is_default=False,
                state="available",
                name="cloudpilot-lab-vpc",
            )
        ],
        security_groups=[
            SecurityGroupInfo(
                group_id="sg-0demo444455556666",
                group_name="cloudpilot-app-sg",
                vpc_id="vpc-0demo111122223333",
                open_ssh_world=False,
                ingress_rule_count=1,
            )
        ],
        iam_summary=IAMSummaryInfo(
            users=["cloudpilot-admin"],
            roles=["cloudpilot-finops-engine-role"],
            custom_policies=["cloudpilot-finops-readonly", "cloudpilot-terraform-state-access"],
        ),
        daily_costs=[
            DailyCostPoint(
                date=(datetime.now(timezone.utc).date() - timedelta(days=14 - idx)).isoformat(),
                amount_usd=amt,
            )
            for idx, amt in enumerate(
                [9.4, 9.8, 10.1, 10.6, 11.2, 10.9, 10.4, 10.2, 11.5, 11.8, 10.7, 10.3, 9.9, 10.1]
            )
        ],
        cost_explorer_status="active",
        drift_items=[
            DriftItem(
                environment="staging",
                resource_address="module.security.aws_security_group.app",
                action="update",
                summary="Manual console ingress rule detected outside Terraform state",
            )
        ],
    )
