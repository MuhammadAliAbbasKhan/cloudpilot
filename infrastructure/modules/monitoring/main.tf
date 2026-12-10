resource "aws_sns_topic" "alerts" {
  name = "${var.name_prefix}-ops-alerts"

  tags = {
    Name = "${var.name_prefix}-ops-alerts"
  }
}

# Reliability Guardrail: Alert on sustained high CPU
resource "aws_cloudwatch_metric_alarm" "high_cpu" {
  alarm_name          = "${var.name_prefix}-high-cpu"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 2
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = 300
  statistic           = "Average"
  threshold           = var.high_cpu_threshold
  alarm_description   = "Reliability guardrail: EC2 CPU utilization exceeded threshold"
  alarm_actions       = [aws_sns_topic.alerts.arn]

  dimensions = {
    InstanceId = var.instance_id
  }
}

# FinOps Signal: Detect idle compute running below threshold
resource "aws_cloudwatch_metric_alarm" "idle_cpu" {
  alarm_name          = "${var.name_prefix}-idle-cpu"
  comparison_operator = "LessThanThreshold"
  evaluation_periods  = 12
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = 300
  statistic           = "Average"
  threshold           = var.idle_cpu_threshold
  alarm_description   = "FinOps signal: EC2 instance stayed idle and is a candidate for rightsizing or scheduling"
  alarm_actions       = [aws_sns_topic.alerts.arn]

  dimensions = {
    InstanceId = var.instance_id
  }
}
