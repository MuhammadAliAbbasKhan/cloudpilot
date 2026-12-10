"""AWS eu-north-1 reference pricing & rightsizing ladder for CloudPilot FinOps."""

HOURS_PER_MONTH = 730

# Reference on-demand hourly rates (USD) for eu-north-1 (Stockholm)
EC2_HOURLY_USD: dict[str, float] = {
    "t3.nano": 0.0054,
    "t3.micro": 0.0108,
    "t3.small": 0.0216,
    "t3.medium": 0.0432,
    "t3.large": 0.0864,
    "t3.xlarge": 0.1728,
    "m6i.large": 0.1000,
    "m6i.xlarge": 0.2000,
    "c6i.large": 0.0890,
    "c6i.xlarge": 0.1780,
}

# Safe one-step downsize mapping within the same architecture family
DOWNSIZE_MAP: dict[str, str] = {
    "t3.xlarge": "t3.large",
    "t3.large": "t3.medium",
    "t3.medium": "t3.small",
    "t3.small": "t3.micro",
    "t3.micro": "t3.nano",
    "m6i.xlarge": "m6i.large",
    "c6i.xlarge": "c6i.large",
}

# EBS monthly per-GB rates (USD)
EBS_GB_MONTHLY_USD: dict[str, float] = {
    "gp2": 0.105,
    "gp3": 0.084,
    "io1": 0.131,
    "st1": 0.047,
}

# Public IPv4 idle Elastic IP charge ($0.005/hr * 730 hrs)
IDLE_EIP_MONTHLY_USD = 3.65


def ec2_monthly_cost(instance_type: str) -> float:
    hourly = EC2_HOURLY_USD.get(instance_type, 0.0432)
    return round(hourly * HOURS_PER_MONTH, 2)


def ebs_monthly_cost(volume_type: str, size_gb: int) -> float:
    rate = EBS_GB_MONTHLY_USD.get(volume_type, 0.10)
    return round(rate * size_gb, 2)


def recommended_downsize(instance_type: str) -> str | None:
    return DOWNSIZE_MAP.get(instance_type)
