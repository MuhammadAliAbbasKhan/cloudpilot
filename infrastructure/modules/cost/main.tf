resource "aws_ce_anomaly_monitor" "service_spend" {
  name              = "${var.name_prefix}-service-anomaly-monitor"
  monitor_type      = "DIMENSIONAL"
  monitor_dimension = "SERVICE"
}

resource "aws_ce_anomaly_subscription" "daily_alerts" {
  name      = "${var.name_prefix}-anomaly-subscription"
  frequency = "DAILY"

  monitor_arn_list = [
    aws_ce_anomaly_monitor.service_spend.arn
  ]

  subscriber {
    type    = "EMAIL"
    address = var.alert_email
  }

  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      match_options = ["GREATER_THAN_OR_EQUAL"]
      values        = [tostring(var.anomaly_threshold_usd)]
    }
  }
}

resource "aws_resourcegroups_group" "environment_resources" {
  name        = "${var.name_prefix}-finops-group"
  description = "All CloudPilot resources belonging to ${var.environment} for FinOps inventory tracking"

  resource_query {
    query = jsonencode({
      ResourceTypeFilters = ["AWS::AllSupported"]
      TagFilters = [
        {
          Key    = "Project"
          Values = ["CloudPilot"]
        },
        {
          Key    = "Environment"
          Values = [var.environment]
        }
      ]
    })
  }
}
