terraform {
  required_version = ">= 1.10, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.72.0"
    }
  }

  # state bucket 由 infra/bootstrap 管理；use_lockfile 用 S3 原生鎖，不需要 DynamoDB
  # bucket 與 region 每個部署環境不同，init 時用 -backend-config 帶入（見 adapter README）
  backend "s3" {
    key          = "app/prod/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      managed-by = var.name
      stage      = var.stage
    }
  }
}
