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
  default     = ["video-streaming", "s3-storage", "gco", "aws-assist-ui", "aws-assist-tools"]
}

variable "node_instance_type" {
  description = "EC2 instance type for the EKS default node group."
  type        = string
  default     = "c7i-flex.large"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]*\\.[a-z0-9]+$", var.node_instance_type))
    error_message = "node_instance_type must be a valid EC2 instance type name, for example c7i-flex.large."
  }
}

variable "node_count" {
  description = "Desired node count of the EKS default node group when it is created; the Cluster Autoscaler changes it afterwards."
  type        = number
  default     = 1
}

variable "node_min_count" {
  description = "Minimum number of nodes in the EKS default node group."
  type        = number
  default     = 1
}

variable "node_max_count" {
  description = "Maximum number of nodes in the EKS default node group (the Cluster Autoscaler's ceiling, and the cost cap)."
  type        = number
  default     = 3

  validation {
    condition     = var.node_max_count >= 1
    error_message = "node_max_count must be greater than or equal to 1."
  }
}
