output "api_url" {
  value = aws_apigatewayv2_stage.default.invoke_url
}

output "allowed_callers" {
  value = local.allowed_callers
}
