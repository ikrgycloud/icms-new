mock_provider "aws" {}

variables {
  region                          = "us-east-1"
  environment                     = "production"
  domain                          = "icms.example.com"
  certificate_arn                 = "arn:aws:acm:us-east-1:123456789012:certificate/12345678-1234-1234-1234-123456789012"
  vpc_id                          = "vpc-00000000000000001"
  public_subnet_ids               = ["subnet-00000000000000001", "subnet-00000000000000002"]
  private_subnet_ids              = ["subnet-00000000000000003", "subnet-00000000000000004"]
  database_security_group_id      = "sg-00000000000000001"
  allowed_ipv4_cidrs              = ["192.0.2.0/24"]
  database_ca_pem                 = "-----BEGIN CERTIFICATE-----"
  application_database_secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:app-abcdef"
  migration_database_secret_arn   = "arn:aws:secretsmanager:us-east-1:123456789012:secret:migrate-abcdef"
  release_image                   = "123456789012.dkr.ecr.us-east-1.amazonaws.com/icms@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  oidc = {
    issuer       = "https://idp.example.com/realms/icms"
    jwks_url     = "https://idp.example.com/realms/icms/protocol/openid-connect/certs"
    client_id    = "icms-web"
    audience     = "icms-api"
    required_acr = "urn:icms:mfa"
  }
}

run "plan_production_release" {
  command = plan

  assert {
    condition     = aws_ecs_service.app.desired_count == 0 && !aws_ecs_service.app.network_configuration[0].assign_public_ip
    error_message = "Initial resources must use private tasks and allow migration before the service starts."
  }

  assert {
    condition     = aws_lb_listener.https.protocol == "HTTPS" && aws_lb_target_group.app.health_check[0].path == "/readyz"
    error_message = "The edge must serve HTTPS and route according to application readiness."
  }

  assert {
    condition = (
      local.operations.application.database_secret == var.application_database_secret_arn &&
      local.operations.migration.database_secret == var.migration_database_secret_arn
    )
    error_message = "The application and migration task must have separate database credentials."
  }
}

run "reject_mutable_release_tag" {
  command = plan
  variables {
    release_image = "123456789012.dkr.ecr.us-east-1.amazonaws.com/icms:latest"
  }
  expect_failures = [var.release_image]
}
