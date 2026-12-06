# 這些資源在改用 Terraform 前就已經用 AWS CLI 建好，第一次 apply 時接管進 state。
# 接管完成後可以刪掉這個檔案（保留也不會有影響）。
import {
  to = aws_s3_bucket.state
  id = "api-caller-registry-tfstate-262969866776"
}

import {
  to = aws_iam_openid_connect_provider.github
  id = "arn:aws:iam::262969866776:oidc-provider/token.actions.githubusercontent.com"
}

import {
  to = aws_iam_role.deploy
  id = "GitHubActions-api-caller-registry-deploy"
}
