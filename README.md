# api-caller-registry

透過 GitHub Actions 自助註冊 API caller，自動發 PR 修改 infra。Caller 用自己的 private key 簽 JWT 呼叫 API；Lambda 依環境變數 `ALLOWED_CALLERS` 判斷是否放行，再用該 caller 的 public key 驗證 JWT。未註冊或還沒設定 key 的 caller 一律回 `403`。

Lambda 與腳本用 Python 3.12，infra 用 Terraform。

## Flow

註冊與 key 交換是分開的兩段：

```
【註冊：全自動】
Caller 開 issue（Register API caller 表單：只填 Caller ID 與說明）
或手動觸發 workflow_dispatch
        │
        ▼
register-caller.yml ── 驗證 caller id 格式、是否重複、4KB 上限
        │               └─ 失敗 → 在 issue 留言說明原因
        ▼
更新 callers/callers.json → 開 PR
        │
        ▼
管理員核准並 merge 到 main
        │
        ▼
deploy.yml ── terraform apply：caller id 加入 ALLOWED_CALLERS
             （此時 caller 呼叫 API 仍會收到 403：還沒有 key）

【Key 交換：管理員與 caller 私下進行】
管理員與 caller 私下溝通，取得 caller 的 public key
（key pair 由 caller 產生，private key 不交出）
        │
        ▼
管理員執行 scripts/set_caller_key.py set → 寫入 SSM Parameter Store
        │
        ▼
最晚 5 分鐘內生效，caller 可以開始呼叫 API
```

Public key 不會出現在 issue、PR 或 git 歷史裡。

## JWT 規格

Caller 簽 token 的方式由各 caller 自行實作，只要符合以下規格即可：

| 欄位 | 值 |
|---|---|
| `alg` | 必須符合該 caller 設定的 key：`ES256` / `ES384`（EC）、`RS256`（RSA）、`EdDSA`（Ed25519） |
| `iss` | caller id |
| `sub` | caller id（必須等於 `iss`） |
| `aud` | `api-caller-registry` |
| `iat` / `exp` | 必填，有效期最長 3600 秒 |

Lambda 的判斷順序：

1. 沒有 `Authorization: Bearer <jwt>`，或 token 格式錯誤 → `401`
2. `iss` 不在 `ALLOWED_CALLERS` → `403`（不會去查 SSM）
3. SSM 裡沒有這個 caller 的 public key → `403`
4. 用該 public key 驗簽章、`aud`、`exp`、`sub` 等 → 失敗回 `401`
5. 通過 → `200`；handler 可以拿到已驗證的 claims 與 caller 資訊（id、owner）

驗簽只接受由 key 型別推導出的 algorithm，不信任 token header 的 `alg`，避免 algorithm confusion。

## 管理員：設定 caller 的 key

Key 存在 SSM Parameter Store：`/api-caller-registry/prod/callers/<caller id>/public-key`。

```bash
pip install -r requirements-dev.txt

# 設定或更換（caller 註冊 PR 必須已經 merge）
python scripts/set_caller_key.py set --caller-id my-service --public-key-file public.pem

# 查看目前的 key
python scripts/set_caller_key.py show --caller-id my-service

# 撤銷 key：caller 之後會收到 403，但仍保留註冊
python scripts/set_caller_key.py delete --caller-id my-service
```

Lambda 會快取 key 300 秒（`infra/app` 的 `key_cache_seconds`），所以設定、更換、撤銷最晚 5 分鐘後生效，不需要重新部署。

**移除 caller**：發 PR 刪掉 `callers.json` 裡對應的項目，merge 後就會重新部署。也記得用 `set_caller_key.py delete` 清掉 key。

## 目錄

| 路徑 | 用途 |
|---|---|
| `callers/callers.json` | 已註冊的 caller 清單（不含 key） |
| `src/caller_registry/handler.py` | Lambda：JWT 驗證與授權，從 SSM 讀 public key |
| `src/caller_registry/registry.py` | callers.json 讀寫與驗證、public key 解析（共用） |
| `scripts/register_caller.py` | Action 用來新增 caller |
| `scripts/set_caller_key.py` | 管理員用來設定、查看、撤銷 caller 的 public key |
| `scripts/build_lambda.py` | 打包 `build/lambda.zip`（含 Linux 版 cryptography wheel，zip 內容固定可重現） |
| `infra/app/` | Terraform：Lambda、IAM role、Log group、HTTP API（由 GitHub Actions 部署） |
| `infra/bootstrap/` | Terraform：state bucket、GitHub OIDC provider、deploy role、Lambda 讀 key 的 policy（管理員在本機執行） |
| `.github/workflows/` | register / CI / deploy |

## Terraform 結構

兩份設定，state 都放在 S3（`use_lockfile` 用 S3 原生鎖，不需要 DynamoDB）：

| 目錄 | 管理什麼 | 誰執行 | state key |
|---|---|---|---|
| `infra/bootstrap` | state bucket、GitHub OIDC provider、deploy role 與它的權限、Lambda 讀 key 的 policy | 管理員，本機手動 | `bootstrap/terraform.tfstate` |
| `infra/app` | Lambda、Lambda 執行 role、Log group、HTTP API | GitHub Actions（merge 到 main） | `app/prod/terraform.tfstate` |

Deploy role 只能操作名稱以 `api-caller-registry-` 開頭的 Lambda、IAM role、log group，以及 HTTP API 和 `app/*` 的 state；
Lambda 執行 role 只能掛 `AWSLambdaBasicExecutionRole` 和 bootstrap 建立的 `api-caller-registry-lambda-read-caller-keys`（只能讀 SSM 的 `/api-caller-registry/*/callers/*`）。之後 app 要用新的 AWS 服務時，要先在 `infra/bootstrap/main.tf` 補權限並 apply。

## 初次設定

1. Settings → Actions → General：勾選 **Allow GitHub Actions to create and approve pull requests**。
2. 建立 label `caller-registration`。
3. 用 AWS CLI 建立 state bucket（只有這一步不在 Terraform 裡，因為 Terraform 需要先有地方存 state）：
   ```bash
   B=api-caller-registry-tfstate-<account id>; R=ap-northeast-1
   aws s3api create-bucket --bucket $B --region $R --create-bucket-configuration LocationConstraint=$R
   aws s3api put-bucket-versioning --bucket $B --versioning-configuration Status=Enabled
   ```
   換帳號時，要一起改 `infra/*/versions.tf` 的 `bucket` 和 `infra/bootstrap/variables.tf` 的預設值。
4. 查 GitHub OIDC 的 subject prefix，填到 `infra/bootstrap/variables.tf` 的 `github_oidc_subject`：
   ```bash
   gh api repos/<owner>/<repo>/actions/oidc/customization/sub
   # 新 repo 會是 repo:<owner>@<owner id>/<repo>@<repo id>，再加上 :environment:production
   ```
5. 用管理員權限執行 bootstrap：
   ```bash
   cd infra/bootstrap
   terraform init
   terraform apply
   ```
   `imports.tf` 會接管已經存在的資源；全新帳號請先刪掉這個檔案。
6. 把 output 的 `deploy_role_arn` 設成 repo variable：
   `gh variable set AWS_DEPLOY_ROLE_ARN -b <arn>`（可選 `AWS_REGION`，預設 `ap-northeast-1`）。
7. 建立 `production` environment，可以加 required reviewers。
8. （建議）用 GitHub App token 或 PAT 設定 secret `REGISTRY_BOT_TOKEN`。用預設 `GITHUB_TOKEN` 開的 PR 不會觸發 CI。
9. 為 `main` 開 branch protection，要求 PR 經過 review，這一步才是真正的核准關卡。

## 注意事項

- Lambda 所有環境變數合計上限 4KB。`ALLOWED_CALLERS` 只放 id，validate 會在超過 3500 bytes 時擋下；public key 在 SSM，不佔 env。caller 很多時可以改存 SSM Parameter Store 或 DynamoDB。
- Token 在有效期內可以重複使用。建議 caller 簽短效 token；需要防 replay 的話可以再加 `jti` 檢查。
- `403` 跟 `401` 的差別會讓外部知道某個 `iss` 有沒有註冊。caller id 本來就公開在 repo 裡，所以這裡不視為問題。

## 本地開發

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
python scripts/build_lambda.py

cd infra/app
terraform init
terraform plan        # 看會改什麼；正式部署交給 GitHub Actions
```
