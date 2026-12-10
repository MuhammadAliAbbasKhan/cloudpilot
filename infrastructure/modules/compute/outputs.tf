output "instance_id" {
  description = "EC2 instance ID"
  value       = aws_instance.workload.id
}

output "instance_type" {
  description = "Provisioned EC2 instance type"
  value       = aws_instance.workload.instance_type
}

output "private_ip" {
  description = "Private IP address of the instance"
  value       = aws_instance.workload.private_ip
}
