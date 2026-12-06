variable "region" {
  description = "部署的 AWS region，必須與 repo variable AWS_REGION 相同"
  type        = string
}

variable "state_bucket" {
  description = "Terraform state bucket 名稱（全球唯一），必須與 repo variable TF_STATE_BUCKET 相同"
  type        = string
}

variable "name" {
  description = "資源名稱前綴，必須與 infra/app 的 name 相同；deploy role 只能動這個前綴的資源"
  type        = string
  default     = "api-caller-registry"
}

variable "github_repository" {
  description = "要部署的 GitHub repo，格式 owner/repo（只用在 role 說明）"
  type        = string
}

variable "github_oidc_subject" {
  description = <<-EOT
    允許 assume deploy role 的 GitHub OIDC token sub。格式依 repo 的 OIDC 設定而定，用
    `gh api repos/<owner>/<repo>/actions/oidc/customization/sub` 查詢，例如：
      repo:<owner>/<repo>:environment:production
      repo:<owner>@<owner id>/<repo>@<repo id>:environment:production（immutable subject）
  EOT
  type        = string
}
