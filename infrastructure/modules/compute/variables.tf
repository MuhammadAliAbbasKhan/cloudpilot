variable "name_prefix" {
  description = "Prefix for compute resources"
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type (default t3.micro is Free Tier eligible in eu-north-1)"
  type        = string
  default     = "t3.micro"
}

variable "subnet_id" {
  description = "Subnet ID where the instance will be launched"
  type        = string
}

variable "security_group_ids" {
  description = "Security group IDs attached to the instance"
  type        = list(string)
}

variable "root_volume_size_gb" {
  description = "Root gp3 EBS volume size in GiB"
  type        = number
  default     = 16
}

variable "enable_detailed_monitoring" {
  description = "Enable 1-minute CloudWatch detailed monitoring (additional AWS cost)"
  type        = bool
  default     = false
}

variable "workload_role" {
  description = "Logical role tag for FinOps attribution"
  type        = string
  default     = "api-worker"
}

variable "cost_center" {
  description = "Cost center tag for FinOps allocation"
  type        = string
  default     = "platform-engineering"
}
