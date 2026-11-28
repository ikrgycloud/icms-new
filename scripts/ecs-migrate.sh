#!/usr/bin/env bash
set -euo pipefail

[[ $# -eq 3 ]] || { printf 'Usage: %s cluster task-definition-arn network-config.json\n' "$0" >&2; exit 2; }
cluster=$1
task_definition=$2
network_file=$3
task_arn=$(aws ecs run-task --cluster "$cluster" --launch-type FARGATE \
  --task-definition "$task_definition" --network-configuration "file://$network_file" --output json |
  python3 -c 'import json,sys; r=json.load(sys.stdin); t=r["tasks"]; sys.exit("ECS did not launch the migration task") if r["failures"] or len(t)!=1 else print(t[0]["taskArn"])')
printf 'Started migration task %s\n' "$task_arn"
aws ecs wait tasks-stopped --cluster "$cluster" --tasks "$task_arn"
exit_code=$(aws ecs describe-tasks --cluster "$cluster" --tasks "$task_arn" \
  --query 'tasks[0].containers[?name==`icms`].exitCode | [0]' --output text)
if [[ "$exit_code" != 0 ]]; then
  printf 'Migration task did not exit successfully. Check the migration log stream.\n' >&2
  exit 1
fi
printf 'Database migration succeeded.\n'
