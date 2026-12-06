variable "region" {
  type    = string
  default = "ap-northeast-1"
}

variable "state_bucket" {
  type    = string
  default = "api-caller-registry-tfstate-262969866776"
}

variable "github_oidc_subject" {
  description = <<-EOT
    GitHub OIDC token 的 sub。新 repo 預設使用帶 owner/repo ID 的 immutable subject，
    用 `gh api repos/<owner>/<repo>/actions/oidc/customization/sub` 查 prefix。
  EOT
  type        = string
  default     = "repo:hjoru@40157987/api-caller-registry@1484830373:environment:production"
}

variable "name_prefix" {
  description = "app 建立的 AWS 資源名稱前綴，deploy role 只能動這個前綴的資源"
  type        = string
  default     = "api-caller-registry-"
}
