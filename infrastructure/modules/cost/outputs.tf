output "anomaly_monitor_arn" {
  description = "ARN of the AWS Cost Anomaly Detection monitor"
  value       = aws_ce_anomaly_monitor.service_spend.arn
}

output "resource_group_arn" {
  description = "ARN of the FinOps environment resource group"
  value       = aws_resourcegroups_group.environment_resources.arn
}
