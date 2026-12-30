variable "region" { type = string }
variable "name" {
  type    = string
  default = "oscillator-lab"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,32}$", var.name))
    error_message = "Use a short lowercase project name."
  }
}
variable "admin_cidr" {
  type = string
  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && endswith(var.admin_cidr, "/32")
    error_message = "Restrict SSH to one IPv4 /32."
  }
}
variable "vpc_id" { type = string }
variable "public_subnet_id" { type = string }
variable "ami_id" { type = string }
variable "key_name" { type = string }
variable "budget_email" { type = string }
variable "monthly_usd" {
  type = number
  validation {
    condition     = var.monthly_usd > 0
    error_message = "Specify a positive monthly alert threshold."
  }
}
variable "github_repo" {
  type = string
  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repo))
    error_message = "Enter an exact owner/repository."
  }
}
variable "github_oidc_arn" { type = string }
locals {
  sha = filesha256("${path.module}/../../model/spring.onnx")
  key = "models/${local.sha}/spring.onnx"
}

resource "aws_budgets_budget" "alert" {
  name         = var.name
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }
}

resource "aws_s3_bucket" "model" {
  bucket_prefix = "${var.name}-"
  force_destroy = false
}
resource "aws_s3_bucket_public_access_block" "model" {
  bucket                  = aws_s3_bucket.model.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "model" {
  bucket = aws_s3_bucket.model.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_object" "artifact" {
  bucket                 = aws_s3_bucket.model.id
  key                    = local.key
  source                 = "${path.module}/../../model/spring.onnx"
  source_hash            = local.sha
  server_side_encryption = "AES256"
  depends_on             = [aws_s3_bucket_versioning.model, aws_s3_bucket_public_access_block.model]
  lifecycle {
    precondition {
      condition     = local.sha == jsondecode(file("${path.module}/../../model/manifest.json")).sha256
      error_message = "Incorrect model content."
    }
  }
}
resource "aws_ecr_repository" "api" {
  name                 = var.name
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
  force_delete = false
}

resource "aws_iam_role" "node" {
  name_prefix = "${var.name}-node-"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" }
  }] })
}
resource "aws_iam_role_policy" "node" {
  role = aws_iam_role.node.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "s3:GetObjectVersion", Resource = "${aws_s3_bucket.model.arn}/${local.key}" },
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"], Resource = aws_ecr_repository.api.arn }
  ] })
}
resource "aws_iam_instance_profile" "node" {
  name_prefix = "${var.name}-"
  role        = aws_iam_role.node.name
}
resource "aws_iam_role" "ci" {
  name_prefix = "${var.name}-ci-"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Principal = { Federated = var.github_oidc_arn }, Action = "sts:AssumeRoleWithWebIdentity",
    Condition = { StringEquals = {
      "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com",
      "token.actions.githubusercontent.com:sub" = "repo:${var.github_repo}:ref:refs/heads/main"
    } }
  }] })
}
resource "aws_iam_role_policy" "ci" {
  role = aws_iam_role.ci.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:DescribeImages"], Resource = aws_ecr_repository.api.arn }
  ] })
}

resource "aws_security_group" "node" {
  name_prefix = "${var.name}-"
  vpc_id      = var.vpc_id
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.admin_cidr]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "node" {
  ami                         = var.ami_id
  instance_type               = "t3.large"
  associate_public_ip_address = true
  subnet_id                   = var.public_subnet_id
  key_name                    = var.key_name
  iam_instance_profile        = aws_iam_instance_profile.node.name
  vpc_security_group_ids      = [aws_security_group.node.id]
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    encrypted             = true
    delete_on_termination = true
  }
  depends_on = [aws_budgets_budget.alert, aws_s3_object.artifact, aws_iam_role_policy.node]
}
output "ci_role" { value = aws_iam_role.ci.arn }
output "host" { value = aws_instance.node.public_ip }
output "registry_repository" { value = aws_ecr_repository.api.repository_url }
output "node_config" {
  value = {
    aws_region = var.region, model_bucket = aws_s3_bucket.model.id, model_version = aws_s3_object.artifact.version_id,
    model_sha  = local.sha, ecr_registry = split("/", aws_ecr_repository.api.repository_url)[0]
  }
}
