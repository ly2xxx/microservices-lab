# Sets global variables for this Terraform project.

variable "app_name" {
  description = "Name used for the ECR repository, EKS cluster, and related IAM roles. Keep it lowercase for ECR compatibility."
  type        = string
  default     = "flixtube"
}

variable "aws_region" {
  description = "AWS region in which to create the infrastructure."
  type        = string
  default     = "eu-west-1"
}

variable "kubernetes_version" {
  description = "A currently supported EKS minor version, for example the version selected with aws eks describe-cluster-versions."
  type        = string
  default     = "1.37"
}

variable "ecr_repositories" {
  description = "Names of the ECR repositories to create, one per custom microservice image."
  type        = list(string)
  default     = ["video-streaming", "s3-storage", "gco"]
}

variable "node_instance_type" {
  description = "EC2 instance type for the EKS default node group."
  type        = string
  default     = "c7i-flex.large"
}

variable "node_count" {
  description = "Desired/minimum/maximum node count for the EKS default node group."
  type        = number
  default     = 1
}
