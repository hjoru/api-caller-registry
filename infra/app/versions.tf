terraform {
  required_version = ">= 1.10, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.72.0"
    }
  }

  # state bucket 由 infra/bootstrap 管理；use_lockfile 用 S3 原生鎖，不需要 DynamoDB
  backend "s3" {
    bucket       = "api-caller-registry-tfstate-262969866776"
    key          = "app/prod/terraform.tfstate"
    region       = "ap-northeast-1"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      managed-by = "api-caller-registry"
      stage      = var.stage
    }
  }
}
