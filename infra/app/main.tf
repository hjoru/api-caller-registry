data "aws_caller_identity" "current" {}

locals {
  name       = "api-caller-registry-${var.stage}"
  key_prefix = "/api-caller-registry/${var.stage}/callers"

  # caller 清單的來源是 callers/callers.json；新增/移除 caller 後 apply 就會更新 Lambda env
  callers         = jsondecode(file("${path.module}/../../callers/callers.json")).callers
  allowed_callers = join(",", [for c in local.callers : c.id])
}

# ---------- Lambda 執行角色 ----------
data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "lambda" {
  name               = "${local.name}-lambda"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# 由 infra/bootstrap 建立：只能讀 SSM 裡的 caller public key
resource "aws_iam_role_policy_attachment" "lambda_read_caller_keys" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/api-caller-registry-lambda-read-caller-keys"
}

# ---------- Lambda ----------
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.name}"
  retention_in_days = 30
}

resource "aws_lambda_function" "api" {
  function_name    = local.name
  role             = aws_iam_role.lambda.arn
  runtime          = "python3.12"
  architectures    = ["x86_64"]
  handler          = "caller_registry.handler.main"
  filename         = "${path.module}/${var.lambda_zip}"
  source_code_hash = filebase64sha256("${path.module}/${var.lambda_zip}")
  memory_size      = 256
  timeout          = 10

  environment {
    variables = {
      ALLOWED_CALLERS          = local.allowed_callers
      CALLERS_FILE             = "/var/task/callers.json"
      JWT_AUDIENCE             = var.jwt_audience
      JWT_MAX_LIFETIME_SECONDS = tostring(var.jwt_max_lifetime_seconds)
      KEY_PARAMETER_PREFIX     = local.key_prefix
      KEY_CACHE_SECONDS        = tostring(var.key_cache_seconds)
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.api,
    aws_iam_role_policy_attachment.lambda_basic,
    aws_iam_role_policy_attachment.lambda_read_caller_keys,
  ]
}

# ---------- HTTP API ----------
resource "aws_apigatewayv2_api" "http" {
  name          = local.name
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.http.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "hello" {
  api_id    = aws_apigatewayv2_api.http.id
  route_key = "GET /hello"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.http.id
  name        = "$default"
  auto_deploy = true
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowHttpApiInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.http.execution_arn}/*/*"
}
