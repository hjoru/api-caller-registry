variable "region" {
  description = "部署的 AWS region（Deploy workflow 由 repo variable AWS_REGION 帶入）"
  type        = string
}

variable "name" {
  description = "資源名稱前綴，必須與 infra/bootstrap 的 name 相同"
  type        = string
  default     = "api-caller-registry"
}

variable "stage" {
  type    = string
  default = "prod"
}

variable "lambda_zip" {
  description = "scripts/build_lambda.py 產生的 zip"
  type        = string
  default     = "../../../../build/lambda.zip"
}

variable "callers_file" {
  description = "註冊流程維護的 caller 清單（相對於本目錄）"
  type        = string
  default     = "../../../../callers/callers.json"
}

variable "jwt_audience" {
  type    = string
  default = "api-caller-registry"
}

variable "jwt_max_lifetime_seconds" {
  type    = number
  default = 3600
}

variable "key_cache_seconds" {
  description = "Lambda 快取 caller public key 的秒數；換 key 或撤銷最晚在這段時間後生效"
  type        = number
  default     = 300
}
