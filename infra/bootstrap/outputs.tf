output "deploy_role_arn" {
  description = "填到 GitHub repo variable AWS_DEPLOY_ROLE_ARN"
  value       = aws_iam_role.deploy.arn
}

output "state_bucket" {
  value = aws_s3_bucket.state.bucket
}

output "lambda_read_caller_keys_policy_arn" {
  value = aws_iam_policy.lambda_read_caller_keys.arn
}
