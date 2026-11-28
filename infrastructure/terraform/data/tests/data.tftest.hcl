mock_provider "aws" {}

variables {
  region              = "us-east-1"
  environment         = "production"
  instance_class      = "db.m7g.large"
  vpc_id              = "vpc-00000000000000001"
  database_subnet_ids = ["subnet-00000000000000001", "subnet-00000000000000002"]
}

run "plan_private_database_and_registry" {
  command = plan

  assert {
    condition = (
      !aws_db_instance.database.publicly_accessible && aws_db_instance.database.storage_encrypted &&
      aws_db_instance.database.deletion_protection && aws_db_instance.database.multi_az &&
      aws_db_instance.database.manage_master_user_password &&
      aws_db_instance.database.backup_retention_period >= 14
    )
    error_message = "Production requires a private encrypted database, managed admin secret and backups."
  }

  assert {
    condition     = aws_ecr_repository.release.image_tag_mutability == "IMMUTABLE"
    error_message = "Published release tags must be immutable."
  }
}
