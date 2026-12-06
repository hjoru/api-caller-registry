# api-caller-registry

讓其他服務自助申請呼叫這支 API：開一張 issue 申請，AI 會自動修改設定並開 PR，值班人員審核 merge 後就完成註冊並自動部署。

## 運作流程

```mermaid
flowchart LR
    S1(["1. Caller 透過 GitHub Actions 註冊<br/>開 issue 填寫 Caller ID 與用途"])
    S2["2. AI 讀取註冊清單<br/>發 PR 修改 config"]
    S3["3. 讀取值班班表<br/>在 PR 通知值班人員 review"]
    S4["4. 值班人員 review PR 並 merge<br/>自動部署"]
    S5["5. AI 更新註冊文件<br/>並 @註冊的人通知已完成註冊"]
    DONE(["Caller 可以呼叫 API"])

    callers[("callers.json<br/>註冊清單 / config")]
    oncall[("ON_CALL.md<br/>值班班表")]
    doc[("CALLERS.md<br/>註冊文件，含聯絡窗口")]

    S1 --> S2 --> S3 --> S4 --> S5 --> DONE

    callers -. 讀取 .-> S2
    S2 -. 產出新的 .-> callers
    oncall -. 讀取 .-> S3
    callers -. 讀取 .-> S5
    S5 -. 產出 .-> doc

    classDef step fill:#e3f2fd,stroke:#1e88e5,color:#0d47a1
    classDef ai fill:#ede7f6,stroke:#7e57c2,color:#311b92
    classDef file fill:#f1f8e9,stroke:#7cb342,color:#33691e
    class S1,S3,S4 step
    class S2,S5 ai
    class callers,oncall,doc file
```

紫色是 AI 處理的步驟，藍色是其他步驟，綠色是流程讀取或產出的文件。
AI 的產出都會先經過腳本檢查才生效，不合規則的申請會在 issue 回覆原因，見下方「AI 怎麼被把關」。

已註冊的 caller 清單見 [docs/CALLERS.md](docs/CALLERS.md)，值班班表見 [docs/ON_CALL.md](docs/ON_CALL.md)。

## 給 Caller：申請與呼叫 API

### 1. 申請

到 Issues → New issue → 選 **Register API caller**，填寫：

- **Caller ID**：你的服務名稱，小寫英數與 `-`，3~40 字元，例如 `my-service`。之後簽 JWT 時 `iss` 和 `sub` 都填它。
- **Description**：用途說明。

送出後會自動開 PR，結果會留言在你的 issue。PR merge 並部署完成後，issue 會收到完成通知，並列入 [docs/CALLERS.md](docs/CALLERS.md)，聯絡窗口就是你。

### 2. 提供 public key

Public key 不在 issue 裡提供（**不要在 issue 貼任何 key**）。註冊完成後，API 管理員會另外聯絡你交換 public key；設定好之前呼叫 API 一律回 `403`。

### 3. 呼叫 API

用自己的 private key 簽 JWT，放在 `Authorization` header：

```bash
curl -H "Authorization: Bearer <jwt>" \
  https://zp67kqnsp3.execute-api.ap-northeast-1.amazonaws.com/hello
```

API 網址來自 `infra/app` 的 Terraform output `api_url`（加上路徑 `/hello`）。成功時回應：

```json
{
  "message": "hello, my-service",
  "caller": {"id": "my-service", "owner": "alice"},
  "claims": {"iss": "my-service", "sub": "my-service", "aud": "api-caller-registry", "iat": 1765000000, "exp": 1765000300}
}
```

| 狀態碼 | 意思 | 回應的 `message` 範例 |
|---|---|---|
| `200` | 驗證通過 | `hello, my-service` |
| `401` | 沒帶 token、token 格式錯誤、簽章或欄位驗證失敗 | `missing bearer token`、`malformed token`、`invalid token: ...` |
| `403` | caller 沒註冊，或還沒設定 public key | `caller is not registered`、`caller has no public key configured` |

### JWT 規格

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

## 給維護者

### AI 怎麼被把關

兩個 AI 步驟（處理註冊申請、更新註冊文件）都是 [GitHub Agentic Workflows](https://github.github.com/gh-aw/)（gh aw）的 workflow，AI 用 Gemini（Google AI Studio 免費額度，模型 `gemini-3.5-flash-lite`）。申請內容是外部輸入，可能夾帶 prompt injection，所以 **AI 的產出不直接被信任**：

- **AI 拿不到寫入權限**：在 gh aw 的沙箱裡執行，對 repo 唯讀；shell 只允許 gh aw 預設的唯讀指令（`cat`、`ls`、`grep` 等）和送出結果用的 `safeoutputs`；網路只能連 Gemini API 與 gh aw 需要的少數基礎設施網域。API key 只給沙箱外的 proxy，AI 拿不到。
- **關鍵資料不交給 AI 決定**：申請人、日期由腳本從 GitHub event 取得。
- **產出一律由腳本檢查**，不通過就不寫檔、不開 PR：

| AI 產出 | 腳本強制檢查 |
|---|---|
| 新的 `callers.json` | 既有 caller 不得修改或刪除；只能新增剛好一筆；id 必須等於申請的 Caller ID；owner 必須是開 issue 的人；`registeredAt` 必須是 issue 建立日期（台北時間）；不得有額外欄位（例如 key）；description 單行且不超過 200 字 |
| `docs/CALLERS.md` | 與 `callers.json` 推導出的內容逐行比對，任何漏列、改字、多出的內容都會失敗；通過後寫入的是腳本產生的標準內容，所以直接 commit 到 `main`，不另外開 PR |

只有對 repo 有 write 以上權限的人開的 issue 才會觸發註冊（gh aw 預設的 `on.roles`），避免外部人士消耗 AI 額度。

其他取捨：

- gh aw 內建的 AI 威脅偵測在 Gemini 下需要 Copilot 方案，所以關掉（`threat-detection: false`），改由上表的腳本把關。
- gh aw 的 Gemini engine 已標為 deprecated（仍支援、沒有移除日期），之後可能需要遷移。
- 免費額度的內容可能被 Google 用來改善產品；送出的只有 caller id、owner、說明與 callers.json，不含任何 key。
- 免費額度有每日次數限制，超過時 workflow 會失敗。等額度恢復（太平洋時間午夜重置）後，在 Actions 頁面手動重跑，或修改 issue 內容讓註冊流程重試。

### 修改 AI 的行為

Prompt 就是 workflow `.md` 檔的內文（frontmatter 下方的 Markdown）：

| 流程 | Workflow |
|---|---|
| 處理註冊申請 | `.github/workflows/register-caller.md` |
| 更新註冊文件 | `.github/workflows/update-callers-doc.md` |

- 只改內文：不用重新編譯，下次執行就生效。
- 改了 frontmatter：執行 `gh aw compile`，把 `.md` 和產生的 `.lock.yml` 一起 commit（Actions 實際執行的是 `.lock.yml`）。
- 改了輸出格式：同步調整 `scripts/register_caller.py` 或 `scripts/callers_doc.py` 裡的檢查。

### 移除 caller

發 PR 刪掉 `callers/callers.json` 裡對應的項目，merge 後就會重新部署。

### 初次設定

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
8. 到 [Google AI Studio](https://aistudio.google.com/apikey) 申請 API key，設成 repo secret：`gh secret set GEMINI_API_KEY`。
   本機要修改 gh aw workflow 時，安裝 CLI：`gh extension install github/gh-aw --pin v1.2.2`。
9. （建議）用 GitHub App token 或 PAT 設定 secret `REGISTRY_BOT_TOKEN`。用預設 `GITHUB_TOKEN` 開的 PR 不會觸發 CI。
10. 維護 [docs/ON_CALL.md](docs/ON_CALL.md) 的值班班表，註冊 PR 會請當週值班人員 review。

> **目前沒有強制 review。** Free 方案的私人 repo 不能開 branch protection，所以「值班人員 review 後才 merge」只是流程約定，任何有 write 權限的人都能直接 merge。
> 要強制的話，需要升級方案或改成 public repo，再為 `main` 開 branch protection 要求 review；同時要讓 `github-actions[bot]` 可以略過規則，否則文件更新的直接 commit 會被擋下。

### 注意事項

- 只改到 `docs/` 或 `*.md` 的 push 不會觸發 Deploy。文件更新是用 `GITHUB_TOKEN` 直接 commit 到 `main`，本來就不會觸發其他 workflow，所以不會造成「部署 → 更新文件 → 部署」的循環。
- Lambda 所有環境變數合計上限 4KB。`ALLOWED_CALLERS` 只放 id，validate 會在超過 3500 bytes 時擋下；public key 在 SSM，不佔 env。caller 很多時可以改存 SSM Parameter Store 或 DynamoDB。
- Token 在有效期內可以重複使用。建議 caller 簽短效 token；需要防 replay 的話可以再加 `jti` 檢查。
- `403` 跟 `401` 的差別會讓外部知道某個 `iss` 有沒有註冊。caller id 本來就公開在 repo 裡，所以這裡不視為問題。

### 本地開發

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
python scripts/build_lambda.py

cd infra/app
terraform init
terraform plan        # 看會改什麼；正式部署交給 GitHub Actions
```
