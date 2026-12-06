# AWS Lambda adapter

把 `callers/callers.json` 部署成 AWS 上的 API：Lambda 用環境變數 `ALLOWED_CALLERS` 做授權，caller 的 public key 存在 SSM Parameter Store，前面接 API Gateway HTTP API。

| 路徑 | 內容 |
|---|---|
| `infra/bootstrap` | 一次性設定：Terraform state bucket、GitHub OIDC、deploy role（本機執行） |
| `infra/app` | Lambda、API Gateway（由 Deploy workflow 執行） |
| `src/caller_registry` | Lambda 程式：驗證 JWT、查 `ALLOWED_CALLERS` |
| `scripts/build_lambda.py` | 檢查 Lambda 限制並打包 |
| `scripts/set_caller_key.py` | 管理員設定、查看、撤銷 caller 的 public key |
| `.github/workflows/adapter.yml` | CI 呼叫時只檢查，Deploy 呼叫時檢查後部署 |

## 初次設定

1. 建立 Terraform state bucket（名稱全球唯一，例如 `api-caller-registry-tfstate-<account id>`）：

   ```bash
   aws s3api create-bucket --bucket <bucket> --region <region> \
     --create-bucket-configuration LocationConstraint=<region>
   ```

   region 是 `us-east-1` 時不要加 `--create-bucket-configuration`。

2. 複製 `infra/backend.hcl.example` 成 `infra/backend.hcl`、`infra/bootstrap/terraform.tfvars.example` 成 `infra/bootstrap/terraform.tfvars`，填入自己的值。兩個檔案都已 gitignore。
   `github_oidc_subject` 用 `gh api repos/<owner>/<repo>/actions/oidc/customization/sub` 查詢格式。

3. 執行 bootstrap：

   ```bash
   cd adapters/aws-lambda/infra/bootstrap
   terraform init -backend-config=../backend.hcl
   terraform apply
   ```

4. 在 repo 設定 variables，並建立 `production` environment：

   | Variable | 值 |
   |---|---|
   | `AWS_REGION` | 與 tfvars 的 `region` 相同 |
   | `TF_STATE_BUCKET` | 與 tfvars 的 `state_bucket` 相同 |
   | `AWS_DEPLOY_ROLE_ARN` | bootstrap output 的 `deploy_role_arn` |

資源名稱前綴預設是 `api-caller-registry`；要改的話，bootstrap 與 app 的 Terraform 變數 `name`、`set_caller_key.py --name` 要一致。

## 設定 caller 的 public key

caller 完成註冊、部署後，管理員拿到對方私下提供的 public key（PEM），再執行：

```bash
python adapters/aws-lambda/scripts/set_caller_key.py set --caller-id <id> --public-key-file public.pem
```

`show` 查看、`delete` 撤銷。Lambda 會快取 key 5 分鐘。

## 限制

`ALLOWED_CALLERS` 受 Lambda 環境變數 4KB 上限限制，大約可放 100 個 caller，超過時 `build_lambda.py` 會失敗。需要更多時改存 SSM 或 DynamoDB。

## 寫一個新的 adapter

adapter 只需要做到兩件事：

1. 讀 `callers/callers.json`，把 caller 清單套用到你的 infra（例如 API Gateway usage plan、Kong、K8s ConfigMap）。
2. 提供 `.github/workflows/adapter.yml`，接受 `deploy` 輸入：`false` 時只檢查（不連雲端），`true` 時部署。失敗時 Deploy 會失敗，文件就不會更新。

然後改 `registry.config.json` 的 `deploy_target`，說明「已註冊」代表部署到哪裡。註冊流程、文件更新、值班通知都不用動。
