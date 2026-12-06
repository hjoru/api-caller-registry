terraform {
  required_version = ">= 1.10, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.72.0"
    }
  }

  # 這份 state 也放在它自己管理的 bucket 裡（bucket 第一次要先用 AWS CLI 建，見 README）
  backend "s3" {
    bucket       = "api-caller-registry-tfstate-262969866776"
    key          = "bootstrap/terraform.tfstate"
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
    }
  }
}
