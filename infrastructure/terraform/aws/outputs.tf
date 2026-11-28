output "origin" {
  value = "https://${var.domain}"
}

output "load_balancer_dns" {
  value = aws_lb.app.dns_name
}

output "cluster" {
  value = aws_ecs_cluster.release.name
}

output "service" {
  value = aws_ecs_service.app.name
}

output "migration_task_definition" {
  value = aws_ecs_task_definition.release["migration"].arn
}

output "application_task_definition" {
  value = aws_ecs_task_definition.release["application"].arn
}

output "task_network_configuration" {
  value = {
    awsvpcConfiguration = {
      subnets        = sort(tolist(var.private_subnet_ids))
      securityGroups = [aws_security_group.tasks.id]
      assignPublicIp = "DISABLED"
    }
  }
}
