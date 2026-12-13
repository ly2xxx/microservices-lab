# Creates a container registry repository for publishing Docker images.

resource "aws_ecr_repository" "app" {
  for_each = toset(var.ecr_repositories)

  name         = each.value
  force_delete = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "gco" {
  repository = aws_ecr_repository.app["gco"].name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep only the newest 30 gco images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 30
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

resource "aws_ecr_lifecycle_policy" "aws_assist_tools" {
  repository = aws_ecr_repository.app["aws-assist-tools"].name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep the newest 10 images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

resource "aws_ecr_lifecycle_policy" "aws_assist_ui" {
  repository = aws_ecr_repository.app["aws-assist-ui"].name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep only the newest 10 aws-assist-ui images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}
