output "sns_topic_arn" {
  description = "SNS topic ARN for CloudPilot operational and FinOps alarms"
  value       = aws_sns_topic.alerts.arn
}

output "high_cpu_alarm_name" {
  description = "Name of the high-CPU reliability alarm"
  value       = aws_cloudwatch_metric_alarm.high_cpu.alarm_name
}

output "idle_cpu_alarm_name" {
  description = "Name of the low-CPU FinOps idle alarm"
  value       = aws_cloudwatch_metric_alarm.idle_cpu.alarm_name
}
