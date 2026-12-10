terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Partial backend configuration:
  # Pass bucket/region/table at init time via:
  #   terraform init -backend-config=backend.hcl
  backend "s3" {}
}

provider "aws" {
  region = var.aws_region

  # Automatically applied to every AWS resource created in this environment
  default_tags {
    tags = {
      Project     = "CloudPilot"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

# --------------------------------------------
# Smoke-test data sources (zero cost)
# --------------------------------------------
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# --------------------------------------------
# Outputs
# --------------------------------------------
output "aws_account_id" {
  description = "AWS Account ID currently targeted by the lab environment"
  value       = data.aws_caller_identity.current.account_id
}

output "aws_region" {
  description = "AWS Region currently targeted by the lab environment"
  value       = data.aws_region.current.name
}

output "environment" {
  description = "Active CloudPilot environment name"
  value       = var.environment
}
