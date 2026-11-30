# Remote state so the setup, deploy, and destroy jobs all read/write the same
# Terraform state. The bucket/key/region live in backend.hcl and are supplied
# with `terraform init -backend-config=backend.hcl` (the workflow does this).

terraform {
  backend "s3" {}
}
