locals {
  name = "icms-${var.environment}"

  operations = {
    application = {
      database_secret = var.application_database_secret_arn
      command         = null
      environment = {
        ICMS_ENVIRONMENT       = var.environment
        ICMS_AUTH_MODE         = "oidc"
        ICMS_PUBLIC_ORIGIN     = "https://${var.domain}"
        ICMS_OIDC_ISSUER       = var.oidc.issuer
        ICMS_OIDC_JWKS_URL     = var.oidc.jwks_url
        ICMS_OIDC_CLIENT_ID    = var.oidc.client_id
        ICMS_OIDC_AUDIENCE     = var.oidc.audience
        ICMS_OIDC_REQUIRED_ACR = var.oidc.required_acr
      }
    }
    migration = {
      database_secret = var.migration_database_secret_arn
      command         = ["alembic", "upgrade", "head"]
      environment     = {}
    }
  }
}

resource "aws_cloudwatch_log_group" "release" {
  name              = "/ecs/${local.name}"
  retention_in_days = 30
}

resource "aws_ecs_cluster" "release" {
  name = local.name
}

resource "aws_iam_role" "execution" {
  for_each = local.operations
  name     = "${local.name}-${each.key}-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "execution" {
  for_each   = local.operations
  role       = aws_iam_role.execution[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "database_secret" {
  for_each = local.operations
  name     = "read-database-secret"
  role     = aws_iam_role.execution[each.key].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [each.value.database_secret]
      }], length(var.database_secret_kms_key_arns) == 0 ? [] : [{
      Effect   = "Allow"
      Action   = ["kms:Decrypt"]
      Resource = sort(tolist(var.database_secret_kms_key_arns))
    }])
  })
}

resource "aws_ecs_task_definition" "release" {
  for_each                 = local.operations
  family                   = "${local.name}-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "512"
  memory                   = "1024"
  execution_role_arn       = aws_iam_role.execution[each.key].arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }

  volume {
    name = "runtime"
  }

  container_definitions = jsonencode([{
    name                   = "icms"
    image                  = var.release_image
    essential              = true
    readonlyRootFilesystem = true
    user                   = "10001:10001"
    linuxParameters        = { initProcessEnabled = true }
    mountPoints            = [{ sourceVolume = "runtime", containerPath = "/app/runtime" }]
    secrets                = [{ name = "DATABASE_URL", valueFrom = each.value.database_secret }]
    environment = [
      for name, value in merge(each.value.environment, { ICMS_DB_CA_PEM = var.database_ca_pem }) :
      { name = name, value = value }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.release.name
        awslogs-region        = var.region
        awslogs-stream-prefix = each.key
      }
    }
    portMappings = each.key == "application" ? [{ containerPort = 8010, protocol = "tcp" }] : []
    command      = each.value.command
  }])
}

resource "aws_ecs_service" "app" {
  name                               = local.name
  cluster                            = aws_ecs_cluster.release.arn
  task_definition                    = aws_ecs_task_definition.release["application"].arn
  desired_count                      = var.desired_count
  launch_type                        = "FARGATE"
  platform_version                   = "1.4.0"
  health_check_grace_period_seconds  = 60
  wait_for_steady_state              = true
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [aws_security_group.tasks.id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "icms"
    container_port   = 8010
  }

  depends_on = [aws_lb_listener_rule.canonical_domain, aws_wafv2_web_acl_association.app]
}
