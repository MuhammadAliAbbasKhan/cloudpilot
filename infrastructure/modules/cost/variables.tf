variable "name_prefix" {
  description = "Prefix for cost management resources"
  type        = string
}

variable "environment" {
  description = "Environment tag value filtered by the FinOps Resource Group"
  type        = string
}

variable "alert_email" {
  description = "Email address for AWS Cost Anomaly Detection alerts"
  type        = string
}

variable "anomaly_threshold_usd" {
  description = "Minimum dollar impact before triggering a cost anomaly email"
  type        = number
  default     = 5
}
