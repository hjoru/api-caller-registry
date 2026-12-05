# api-caller-registry

透過 GitHub Actions 自助註冊 API caller，自動發 PR 修改 infra；Lambda 依環境變數 `ALLOWED_CALLERS` 判斷是否放行，未註冊的 caller 直接回 `403`。

## Flow

```
User 開 issue（Register API caller 表單）或手動觸發 workflow_dispatch
        │
        ▼
register-caller.yml ── 驗證 caller id（格式 / 重複 / 4KB 上限）
        │               └─ 失敗 → 在 issue 留言說明原因
        ▼
更新 callers/callers.json → peter-evans/create-pull-request 開 PR
        │
        ▼
Reviewer 核准並 merge 到 main
        │
        ▼
deploy.yml ── serverless deploy（OIDC）
        │       └─ scripts/load-callers.js 把 callers.json 轉成 ALLOWED_CALLERS
        ▼
Lambda：x-caller-id 在 ALLOWED_CALLERS → 200，否則 → 403
```

## 呼叫方式

```bash
curl -H "x-caller-id: my-service" https://<api-id>.execute-api.<region>.amazonaws.com/hello
```

## 目錄

| 路徑 | 用途 |
|---|---|
| `callers/callers.json` | caller 清單（source of truth） |
| `scripts/register-caller.js` | Action 用來新增 caller |
| `scripts/load-callers.js` | serverless.yml 讀取 callers 產生 env |
| `src/handler.js` | Lambda，檢查 `x-caller-id` |
| `.github/workflows/` | register / CI / deploy |

## 初次設定

1. Settings → Actions → General → 勾選 **Allow GitHub Actions to create and approve pull requests**。
2. 建立 label `caller-registration`。
3. AWS 建立給 GitHub OIDC assume 的 IAM role，填到 repo variable `AWS_DEPLOY_ROLE_ARN`（可選 `AWS_REGION`，預設 `ap-northeast-1`）。
4. 建立 `production` environment（可加 required reviewers）。
5. （建議）用 GitHub App token 或 PAT 設定 secret `REGISTRY_BOT_TOKEN`：用預設 `GITHUB_TOKEN` 開的 PR 不會觸發 CI。
6. 用 branch protection 要求 `main` 的 PR 必須經過 review，這一步才是真正的核准關卡。

## 注意事項

- **`x-caller-id` 只是識別，不是驗證**：任何人知道別人的 caller id 就能冒用。正式環境應搭配 API key、IAM auth 或 JWT authorizer，再用本機制做授權白名單。
- Lambda 所有環境變數合計上限 4KB，`validateCallers` 會在 3500 bytes 時擋下。caller 數量變多時，改存 SSM Parameter Store / DynamoDB。
- 移除 caller：發 PR 刪掉 `callers.json` 對應項目，merge 後重新部署即生效。

## 本地

```bash
npm ci
npm test
npm run validate
npx serverless deploy --stage dev
```
