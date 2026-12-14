mock_provider "aws" {}
variables {
  region           = "us-east-1"
  admin_cidr       = "192.0.2.5/32"
  public_subnet_id = "subnet-0123456789abcdef0"
  vpc_id           = "vpc-0123456789abcdef0"
  key_name         = "fixture"
  ami_id           = "ami-0123456789abcdef0"
  budget_email     = "example@example.invalid"
  monthly_usd      = 10
  github_repo      = "sample/oscillator"
  github_oidc_arn  = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
}
run "plan_without_aws" {
  command = plan
  assert {
    condition     = aws_instance.node.metadata_options[0].http_tokens == "required" && aws_instance.node.root_block_device[0].encrypted
    error_message = "Node settings failed."
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.model.block_public_policy && aws_s3_bucket_versioning.model.versioning_configuration[0].status == "Enabled" && aws_s3_object.artifact.source_hash == "f336c229d886bb0f284c1c09951f7bd678f52d1a5038a37e93d0c847fbde3794"
    error_message = "Model store is inconsistent."
  }
  assert {
    condition     = aws_ecr_repository.api.image_tag_mutability == "IMMUTABLE" && aws_ecr_repository.api.image_scanning_configuration[0].scan_on_push
    error_message = "Registry protections failed."
  }
  assert {
    condition     = length(aws_security_group.node.ingress) == 1 && one(aws_security_group.node.ingress).from_port == 22 && one(aws_security_group.node.ingress).to_port == 22
    error_message = "Only SSH is allowed."
  }
}
run "reject_open_ssh" {
  command = plan
  variables { admin_cidr = "0.0.0.0/0" }
  expect_failures = [var.admin_cidr]
}
