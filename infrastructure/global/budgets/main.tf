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
# Monthly AWS Cost Budget with Email Alerts
# --------------------------------------------
resource "aws_budgets_budget" "monthly_cost" {
  name         = "cloudpilot-monthly-budget"
  budget_type  = "COST"
  limit_amount = var.monthly_budget_limit
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Alert 1: Early warning at 50% of actual spend
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  # Alert 2: High warning at 80% of actual spend
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  # Alert 3: Proactive alert if AWS forecasts you will exceed 100%
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }

  tags = {
    Project     = "CloudPilot"
    Environment = "global"
    ManagedBy   = "Terraform"
    Purpose     = "Cost Protection"
  }
}

# --------------------------------------------
# Outputs
# --------------------------------------------
output "budget_name" {
  description = "Name of the AWS monthly cost budget"
  value       = aws_budgets_budget.monthly_cost.name
}

output "budget_limit_usd" {
  description = "Monthly spending limit in USD"
  value       = aws_budgets_budget.monthly_cost.limit_amount
}
