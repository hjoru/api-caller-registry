output "api_url" {
  value = aws_apigatewayv2_stage.default.invoke_url
}

output "allowed_callers" {
  value = local.allowed_callers
}

output "key_parameter_prefix" {
  description = "caller public key 在 SSM 的路徑前綴"
  value       = local.key_prefix
}
