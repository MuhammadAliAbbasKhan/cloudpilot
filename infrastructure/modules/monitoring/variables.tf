variable "name_prefix" {
  description = "Prefix for monitoring resources"
  type        = string
}

variable "instance_id" {
  description = "EC2 instance ID monitored for both reliability and idle waste"
  type        = string
}

variable "high_cpu_threshold" {
  description = "CPU percentage threshold for high-load reliability alarm"
  type        = number
  default     = 80
}

variable "idle_cpu_threshold" {
  description = "CPU percentage threshold below which an instance is flagged as idle"
  type        = number
  default     = 5
}
