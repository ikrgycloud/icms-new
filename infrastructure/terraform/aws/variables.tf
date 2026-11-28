variable "region" {
  type        = string
  description = "AWS region for ECS, the listener certificate, and the existing database."
}

variable "environment" {
  type        = string
  description = "ICMS deployment tier."

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "Choose staging or production."
  }
}

variable "domain" {
  type        = string
  description = "Canonical public DNS name covered by the ACM certificate."

  validation {
    condition     = can(regex("^[a-z0-9]+([a-z0-9.-]*[a-z0-9])?\\.[a-z]{2,}$", var.domain))
    error_message = "Use a lowercase DNS hostname without a scheme or port."
  }
}

variable "route53_zone_id" {
  type        = string
  description = "Optional hosted zone for the canonical DNS record."
  default     = null
}

variable "certificate_arn" {
  type        = string
  description = "ARN of the issued ACM certificate for the application domain."
}

variable "vpc_id" {
  type        = string
  description = "Existing VPC containing the load balancer, Fargate subnets and PostgreSQL."
}

variable "public_subnet_ids" {
  type        = set(string)
  description = "Internet-facing load balancer subnets in at least two availability zones."

  validation {
    condition     = length(var.public_subnet_ids) >= 2
    error_message = "Provide at least two public subnets."
  }
}

variable "private_subnet_ids" {
  type        = set(string)
  description = "Fargate subnets in at least two availability zones, with egress for OIDC and AWS services."

  validation {
    condition     = length(var.private_subnet_ids) >= 2
    error_message = "Provide at least two private subnets."
  }
}

variable "allowed_ipv4_cidrs" {
  type        = set(string)
  description = "Client IPv4 networks allowed to reach the load balancer."

  validation {
    condition     = length(var.allowed_ipv4_cidrs) > 0 && alltrue([for cidr in var.allowed_ipv4_cidrs : can(cidrnetmask(cidr))])
    error_message = "Provide at least one valid IPv4 CIDR."
  }
}

variable "database_security_group_id" {
  type        = string
  description = "Existing private PostgreSQL or RDS security group allowing managed ingress rules."
}

variable "database_ca_pem" {
  type        = string
  description = "Public CA bundle that validates the PostgreSQL server certificate."

  validation {
    condition     = strcontains(var.database_ca_pem, "-----BEGIN CERTIFICATE-----") && length(var.database_ca_pem) <= 16384
    error_message = "Provide a trusted regional PostgreSQL CA bundle in PEM format, up to 16 KiB."
  }
}

variable "application_database_secret_arn" {
  type        = string
  description = "Secret ARN containing the full application-role PostgreSQL URL with sslmode=verify-full."
}

variable "migration_database_secret_arn" {
  type        = string
  description = "Separate secret ARN containing the schema migration URL with sslmode=verify-full."

  validation {
    condition     = var.migration_database_secret_arn != var.application_database_secret_arn
    error_message = "Store application and migration credentials in separate secrets."
  }
}

variable "database_secret_kms_key_arns" {
  type        = set(string)
  default     = []
  description = "Customer-managed KMS keys used by the database secrets, if applicable."
}

variable "release_image" {
  type        = string
  description = "Immutable ICMS release image in Amazon ECR, referenced by SHA-256 digest."

  validation {
    condition     = can(regex("^[0-9]{12}\\.dkr\\.ecr\\.[a-z0-9-]+\\.amazonaws\\.com/[a-z0-9_./-]+@sha256:[0-9a-f]{64}$", var.release_image))
    error_message = "Supply an ECR image reference ending with an immutable SHA-256 digest."
  }
}

variable "oidc" {
  type = object({
    issuer       = string
    jwks_url     = string
    client_id    = string
    audience     = string
    required_acr = string
  })
  description = "HTTPS identity provider settings for the application and browser client."

  validation {
    condition = (
      startswith(var.oidc.issuer, "https://") && startswith(var.oidc.jwks_url, "https://") &&
      alltrue([for value in [var.oidc.client_id, var.oidc.audience, var.oidc.required_acr] : trimspace(value) != ""])
    )
    error_message = "Provide HTTPS provider URLs, a client ID, API audience and MFA assurance claim."
  }
}

variable "desired_count" {
  type        = number
  description = "App task count. Keep at zero for an initial migration or an intentional maintenance rollout."
  default     = 0

  validation {
    condition     = var.desired_count >= 0 && floor(var.desired_count) == var.desired_count
    error_message = "The task count must be a nonnegative integer."
  }
}
