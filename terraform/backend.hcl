# Partial configuration for the S3 backend (see backend.tf).
#
# Used by the pipeline:
#   terraform init -backend-config=backend.hcl
#
# If your state bucket differs, edit the values below.

bucket  = "tfstate-940104440342-ap-east-1"
key     = "microservices-lab/terraform.tfstate"
region  = "ap-east-1"
encrypt = true

# S3 native state locking (Terraform 1.10+): a .tflock object next to the state stops two runs
# writing it at once.
use_lockfile = true
