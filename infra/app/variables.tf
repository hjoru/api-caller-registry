variable "region" {
  type    = string
  default = "ap-northeast-1"
}

variable "stage" {
  type    = string
  default = "prod"
}

variable "lambda_zip" {
  description = "scripts/build_lambda.py 產生的 zip"
  type        = string
  default     = "../../build/lambda.zip"
}

variable "jwt_audience" {
  type    = string
  default = "api-caller-registry"
}

variable "jwt_max_lifetime_seconds" {
  type    = number
  default = 3600
}
