terraform {
  required_version = ">= 1.10, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.72.0"
    }
  }

  # 這份 state 也放在它自己管理的 bucket 裡（bucket 第一次要先用 AWS CLI 建，見 adapter README）
  # bucket 與 region 每個部署環境不同，init 時用 -backend-config 帶入（見 adapter README）
  backend "s3" {
    key          = "bootstrap/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      managed-by = var.name
    }
  }
}
