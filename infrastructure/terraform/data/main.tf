terraform {
  required_version = ">= 1.12, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  type        = string
  description = "AWS region for the ICMS registry and database."
}

variable "environment" {
  type        = string
  description = "Deployment tier."

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "Choose staging or production."
  }
}

variable "vpc_id" {
  type        = string
  description = "Existing VPC for the private database."
}

variable "database_subnet_ids" {
  type        = set(string)
  description = "Private database subnets in at least two availability zones."

  validation {
    condition     = length(var.database_subnet_ids) >= 2
    error_message = "Supply at least two private database subnets."
  }
}

variable "instance_class" {
  type        = string
  description = "Database instance class selected for the deployment workload."
}

variable "allocated_storage_gib" {
  type        = number
  description = "Initial encrypted storage in GiB."
  default     = 30

  validation {
    condition     = var.allocated_storage_gib >= 20 && floor(var.allocated_storage_gib) == var.allocated_storage_gib
    error_message = "Supply at least 20 GiB as a whole number."
  }
}

locals {
  name       = "icms-${var.environment}"
  production = var.environment == "production"
}

resource "aws_ecr_repository" "release" {
  name                 = local.name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_security_group" "database" {
  name_prefix = "${local.name}-postgres-"
  description = "Private PostgreSQL accessed by the ICMS application and migration tasks"
  vpc_id      = var.vpc_id
}

resource "aws_db_subnet_group" "database" {
  name       = local.name
  subnet_ids = var.database_subnet_ids
}

resource "aws_db_parameter_group" "database" {
  name   = local.name
  family = "postgres17"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }
}

resource "aws_db_instance" "database" {
  identifier                  = local.name
  engine                      = "postgres"
  engine_version              = "17"
  instance_class              = var.instance_class
  db_name                     = "icms"
  username                    = "icms_admin"
  manage_master_user_password = true

  port                   = 5432
  db_subnet_group_name   = aws_db_subnet_group.database.name
  parameter_group_name   = aws_db_parameter_group.database.name
  vpc_security_group_ids = [aws_security_group.database.id]
  publicly_accessible    = false

  storage_type                    = "gp3"
  allocated_storage               = var.allocated_storage_gib
  max_allocated_storage           = var.allocated_storage_gib * 3
  storage_encrypted               = true
  multi_az                        = local.production
  backup_retention_period         = local.production ? 14 : 7
  copy_tags_to_snapshot           = true
  deletion_protection             = local.production
  skip_final_snapshot             = false
  final_snapshot_identifier       = "${local.name}-final"
  auto_minor_version_upgrade      = true
  enabled_cloudwatch_logs_exports = ["postgresql", "upgrade"]
}

output "ecr_repository_url" {
  value = aws_ecr_repository.release.repository_url
}

output "database_address" {
  value = aws_db_instance.database.address
}

output "database_security_group_id" {
  value = aws_security_group.database.id
}

output "database_admin_secret_arn" {
  value = aws_db_instance.database.master_user_secret[0].secret_arn
}
