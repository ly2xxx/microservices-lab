output "aws_region" {
  description = "Region containing the infrastructure."
  value       = var.aws_region
}

output "cluster_name" {
  description = "Name of the EKS cluster."
  value       = aws_eks_cluster.cluster.name
}

output "cluster_endpoint" {
  description = "HTTPS endpoint of the EKS Kubernetes API."
  value       = aws_eks_cluster.cluster.endpoint
}

data "aws_caller_identity" "current" {}

output "ecr_registry_url" {
  description = "Registry host used by docker login, e.g. 123456789012.dkr.ecr.eu-west-1.amazonaws.com."
  value       = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.aws_region}.amazonaws.com"
}

output "ecr_repository_urls" {
  description = "Map of image name to full ECR repository URL."
  value       = { for name, repo in aws_ecr_repository.app : name => repo.repository_url }
}

output "kubeconfig_command" {
  description = "Command that configures kubectl for this cluster."
  value       = "aws eks update-kubeconfig --name ${aws_eks_cluster.cluster.name} --region ${var.aws_region}"
}

output "ecr_login_command" {
  description = "Command that authenticates Docker to ECR for the next 12 hours."
  value       = "aws ecr get-login-password --region ${var.aws_region} | docker login --username AWS --password-stdin ${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.aws_region}.amazonaws.com"
}
