terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# --------------------------------------------
# Get current AWS Account ID dynamically
# --------------------------------------------
data "aws_caller_identity" "current" {}

# --------------------------------------------
# 1. FinOps Engine Read-Only Policy Document
# --------------------------------------------
data "aws_iam_policy_document" "finops_readonly" {
  statement {
    sid    = "CostAndBillingRead"
    effect = "Allow"
    actions = [
      "ce:GetCostAndUsage",
      "ce:GetCostForecast",
      "ce:GetRightsizingRecommendation",
      "budgets:ViewBudget",
      "budgets:DescribeBudgets",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "CloudWatchMetricsRead"
    effect = "Allow"
    actions = [
      "cloudwatch:GetMetricData",
      "cloudwatch:GetMetricStatistics",
      "cloudwatch:ListMetrics",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "ResourceInventoryRead"
    effect = "Allow"
    actions = [
      "ec2:DescribeRegions",
      "ec2:DescribeInstances",
      "ec2:DescribeVolumes",
      "ec2:DescribeAddresses",
      "ec2:DescribeSnapshots",
      "ec2:DescribeVpcs",
      "ec2:DescribeSubnets",
      "ec2:DescribeSecurityGroups",
      "rds:DescribeDBInstances",
      "s3:ListAllMyBuckets",
      "s3:GetBucketLocation",
      "s3:GetBucketVersioning",
      "s3:GetEncryptionConfiguration",
      "s3:GetBucketPublicAccessBlock",
      "s3:GetBucketTagging",
      "dynamodb:ListTables",
      "dynamodb:DescribeTable",
      "dynamodb:ListTagsOfResource",
      "iam:ListRoles",
      "iam:ListPolicies",
      "iam:ListUsers",
      "tag:GetResources",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "finops_readonly" {
  name        = "cloudpilot-finops-readonly"
  description = "Least-privilege read-only permissions for the CloudPilot Python FinOps engine"
  policy      = data.aws_iam_policy_document.finops_readonly.json

  tags = {
    Project     = "CloudPilot"
    Environment = "global"
    ManagedBy   = "Terraform"
    Purpose     = "FinOps Read-Only Access"
  }
}

# --------------------------------------------
# 2. FinOps Engine IAM Role (Temporary Credentials)
# --------------------------------------------
data "aws_iam_policy_document" "finops_assume_role" {
  statement {
    sid     = "AllowAccountAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"]
    }
  }
}

resource "aws_iam_role" "finops_engine" {
  name                 = "cloudpilot-finops-engine-role"
  description          = "Assumable read-only role for running CloudPilot collectors and analyzers"
  assume_role_policy   = data.aws_iam_policy_document.finops_assume_role.json
  max_session_duration = 3600

  tags = {
    Project     = "CloudPilot"
    Environment = "global"
    ManagedBy   = "Terraform"
    Purpose     = "FinOps Engine Identity"
  }
}

resource "aws_iam_role_policy_attachment" "finops_readonly" {
  role       = aws_iam_role.finops_engine.name
  policy_arn = aws_iam_policy.finops_readonly.arn
}

# --------------------------------------------
# 3. Scoped Terraform Remote State Policy
# --------------------------------------------
data "aws_iam_policy_document" "terraform_state_access" {
  statement {
    sid       = "StateBucketList"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::cloudpilot-tfstate-${data.aws_caller_identity.current.account_id}"]
  }

  statement {
    sid    = "StateBucketObjects"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:DeleteObject",
    ]
    resources = ["arn:aws:s3:::cloudpilot-tfstate-${data.aws_caller_identity.current.account_id}/*"]
  }

  statement {
    sid    = "StateLockTable"
    effect = "Allow"
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:DeleteItem",
    ]
    resources = [
      "arn:aws:dynamodb:${var.aws_region}:${data.aws_caller_identity.current.account_id}:table/${var.lock_table_name}"
    ]
  }
}

resource "aws_iam_policy" "terraform_state_access" {
  name        = "cloudpilot-terraform-state-access"
  description = "Least-privilege access strictly to CloudPilot Terraform state bucket and lock table"
  policy      = data.aws_iam_policy_document.terraform_state_access.json

  tags = {
    Project     = "CloudPilot"
    Environment = "global"
    ManagedBy   = "Terraform"
    Purpose     = "Terraform Remote State Access"
  }
}

# --------------------------------------------
# Outputs
# --------------------------------------------
output "finops_role_arn" {
  description = "ARN of the read-only IAM role for the CloudPilot FinOps engine"
  value       = aws_iam_role.finops_engine.arn
}

output "finops_readonly_policy_arn" {
  description = "ARN of the FinOps read-only IAM policy"
  value       = aws_iam_policy.finops_readonly.arn
}

output "terraform_state_policy_arn" {
  description = "ARN of the scoped Terraform remote state IAM policy"
  value       = aws_iam_policy.terraform_state_access.arn
}
