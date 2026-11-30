# Creates a container registry repository for publishing Docker images.

resource "aws_ecr_repository" "app" {
  for_each = toset(var.ecr_repositories)

  name         = each.value
  force_delete = true

  image_scanning_configuration {
    scan_on_push = true
  }
}
