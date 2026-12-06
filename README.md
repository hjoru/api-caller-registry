# api-caller-registry

透過 [GitHub Agentic Workflows](https://github.github.com/gh-aw/)（gh aw）自助註冊 API caller：由 AI（Gemini）依 prompt 規則更新設定檔並自動發 PR，部署後再由 AI 更新已註冊 caller 文件。Caller 用自己的 private key 簽 JWT 呼叫 API；Lambda 依環境變數 `ALLOWED_CALLERS` 判斷是否放行，再用該 caller 的 public key 驗證 JWT。未註冊或還沒設定 key 的 caller 一律回 `403`。

Lambda 與腳本用 Python 3.12，infra 用 Terraform。

## Flow

```mermaid
flowchart TD
    A(["Caller 開 issue<br/>Register API caller 表單：Caller ID + 說明"])

    subgraph REG["register-caller.md（gh aw）"]
        R1["前置步驟：腳本整理申請資料<br/>申請人、日期、申請內容、callers.json"]
        R2["Gemini agent（沙箱、唯讀）<br/>依 prompt 產出新的 callers.json 或拒絕原因<br/>用 submit_registration 送出"]
        R3{"safe-output job<br/>腳本驗證 AI 產出"}
        R1 --> R2 --> R3
    end

    A --> R1
    R3 -- 不通過 --> F["在 issue 留言說明原因"]
    R3 -- 通過 --> PR["開 PR（只改 callers/callers.json）<br/>請本週值班人員 review 並 tag"]

    OC[("docs/ON_CALL.md<br/>每週值班人員")]
    OC -. 查值班人員 .-> PR

    PR --> M{"管理員核准<br/>merge 到 main"}
    M --> N["notify-on-call.yml<br/>在 PR 留言 @值班人員<br/>提醒部署後聯絡申請人設定 key"]
    OC -. 查值班人員 .-> N
    M --> D["deploy.yml<br/>terraform apply：caller id 加入 ALLOWED_CALLERS"]

    subgraph DOC["update-callers-doc.md（gh aw，Deploy 成功後觸發）"]
        U1["Gemini agent 依 prompt 產出 docs/CALLERS.md<br/>用 submit_callers_doc 送出"]
        U2{"safe-output job<br/>逐行比對 callers.json"}
        U1 --> U2
    end

    D --> U1
    U2 -- 一致且有變化 --> C["直接 commit 到 main（不開 PR）"]
    U2 -- 不一致 --> X["workflow 失敗，不寫入"]

    classDef ai fill:#ede7f6,stroke:#7e57c2,color:#311b92
    classDef check fill:#fff3e0,stroke:#fb8c00,color:#e65100
    classDef bad fill:#ffebee,stroke:#e53935,color:#b71c1c
    class R2,U1 ai
    class R3,U2,M check
    class F,X bad
```

紫色是 AI（Gemini）步驟，橘色是把關點（腳本驗證或人工核准），紅色是失敗時的結果。

已註冊完成（已部署到 `ALLOWED_CALLERS`）的 caller 清單見 [docs/CALLERS.md](docs/CALLERS.md)。

**移除 caller**：發 PR 刪掉 `callers.json` 裡對應的項目，merge 後就會重新部署。

## AI 產出的驗證

兩個 AI 步驟都是 gh aw 的 agentic workflow，engine 用 Gemini CLI（Google AI Studio 免費額度，模型 `gemini-3.5-flash-lite`）。
API key 放在 repo secret `GEMINI_API_KEY`，只傳給沙箱外的 API proxy，agent 本身拿不到。要換模型，改 workflow `.md` 的 `engine.model` 後重新編譯。

每個 workflow 由三段組成：

1. **前置步驟**（`steps:`）：用腳本把需要的資料整理成 `build/*.txt`，申請人與日期取自 GitHub event，不交給 AI 決定。
2. **agent**：在 gh aw 的沙箱裡執行，權限唯讀、網路只開放 Gemini API，shell 只能 `cat` 那份資料。
   結果只能透過自訂的 safe-output 工具送出，不能直接改 repo。
3. **safe-output job**（`safe-outputs.jobs`）：用 `scripts/agent_output.py` 取出 AI 送出的內容，交給驗證腳本，通過才開 PR 或 commit。

gh aw 內建的 AI 威脅偵測在 Gemini engine 下會改用 Copilot（需要 Copilot 方案），所以設成 `threat-detection: false`，
改由下表的驗證腳本把關。另外，gh aw 的 Gemini engine 已標為 deprecated（仍支援、沒有移除日期），之後可能需要遷移到其他 engine。

免費額度的內容可能被 Google 用來改善產品；這裡送出的只有 caller id、owner、說明與 callers.json，不含任何 key。

AI 只負責依 prompt 解讀與產出內容，**不直接被信任**。申請內容（issue）是外部輸入，可能夾帶 prompt injection，
所以每次產出都由腳本強制檢查，不通過就不會寫檔、不會開 PR：

| 步驟 | Prompt | 腳本強制檢查 |
|---|---|---|
| 更新 `callers.json` | `.github/workflows/register-caller.md` 內文 | 既有 caller 不得修改或刪除；只能新增剛好一筆；id 必須等於申請表單填的 Caller ID；owner 必須是開 issue 的人（取自 GitHub event，不由 AI 決定）；`registeredAt` 必須是 issue 建立日期（台北時間）；不得有額外欄位（例如 key）；description 單行且不超過 200 字 |
| 更新 `docs/CALLERS.md` | `.github/workflows/update-callers-doc.md` 內文 | 與 `callers.json` 推導出的內容逐行比對（忽略空白、表格對齊與日期），漏列、改字、多出任何內容（例如被注入的連結）都會失敗；只有日期變動時不更新。通過後寫入的是腳本產生的標準內容，直接 commit 到 `main`，`callers.json` 也已經在註冊 PR 審核過，所以不另外開 PR |

要調整 AI 的行為，修改 workflow `.md` 的內文（frontmatter 下方的 Markdown）即可。內文在執行時才載入，只改內文不需要重新編譯；
改了 frontmatter 就要執行 `gh aw compile`，並把 `.md` 與產生的 `.lock.yml` 一起 commit（Actions 實際執行的是 `.lock.yml`）。
若改變了輸出格式，也要同步調整 `scripts/register_caller.py` 或 `scripts/callers_doc.py` 裡的檢查。

只有對 repo 有 write 以上權限的人開的 issue 才會觸發註冊（gh aw 預設的 `on.roles`），避免外部人士消耗 AI 額度。

免費額度有每日次數限制（依 project 計算，實際數字在 AI Studio 的 rate limit 頁面）。超過時 workflow 會失敗，等額度恢復（太平洋時間午夜重置）後，在 Actions 頁面手動重跑
（`update-callers-doc` 也可以用 workflow_dispatch 觸發），或修改 issue 內容讓註冊流程重試。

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

## 目錄

| 路徑 | 用途 |
|---|---|
| `callers/callers.json` | 已註冊的 caller 清單（不含 key），infra 的設定來源 |
| `docs/CALLERS.md` | 已註冊完成的 caller 文件（由 AI 自動更新，請勿手動編輯） |
| `docs/ON_CALL.md` | 每週值班人員（手動維護，週一開始；註冊 PR 的 reviewer 與 merge 後的通知對象） |
| `src/caller_registry/handler.py` | Lambda：JWT 驗證與授權，從 SSM 讀 public key |
| `src/caller_registry/registry.py` | callers.json 讀寫與驗證、public key 解析（共用） |
| `scripts/register_caller.py` | 註冊流程：整理給 AI 的申請資料、驗證 AI 產出並寫入 callers.json |
| `scripts/callers_doc.py` | 文件流程：整理給 AI 的資料、驗證 AI 產出並寫入 docs/CALLERS.md |
| `scripts/on_call.py` | 從 `docs/ON_CALL.md` 查出某天的值班人員 |
| `scripts/agent_output.py` | 從 gh aw 的 agent 輸出取出 safe-output 工具的參數 |
| `scripts/set_caller_key.py` | 管理員用來設定、查看、撤銷 caller 的 public key |
| `scripts/build_lambda.py` | 打包 `build/lambda.zip`（含 Linux 版 cryptography wheel，zip 內容固定可重現） |
| `infra/app/` | Terraform：Lambda、IAM role、Log group、HTTP API（由 GitHub Actions 部署） |
| `infra/bootstrap/` | Terraform：state bucket、GitHub OIDC provider、deploy role、Lambda 讀 key 的 policy（管理員在本機執行） |
| `.github/workflows/*.md` | gh aw workflow（frontmatter 設定 + 內文就是 prompt）：register-caller、update-callers-doc |
| `.github/workflows/*.lock.yml` | `gh aw compile` 產生，Actions 實際執行的檔案，請勿手動編輯 |
| `.github/workflows/*.yml` | 一般 workflow：CI、deploy、notify-on-call |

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
8. 到 [Google AI Studio](https://aistudio.google.com/apikey) 申請 API key，設成 repo secret：`gh secret set GEMINI_API_KEY`。
   本機要修改 gh aw workflow 時，安裝 CLI：`gh extension install github/gh-aw --pin v1.2.2`。
9. （建議）用 GitHub App token 或 PAT 設定 secret `REGISTRY_BOT_TOKEN`。用預設 `GITHUB_TOKEN` 開的 PR 不會觸發 CI。
10. 為 `main` 開 branch protection，要求 PR 經過 review，這一步才是真正的核准關卡。

## 注意事項

- 只改到 `docs/` 或 `*.md` 的 push 不會觸發 Deploy。文件更新是用 `GITHUB_TOKEN` 直接 commit 到 `main`，本來就不會觸發其他 workflow，所以不會造成「部署 → 更新文件 → 部署」的循環。
- 之後若為 `main` 開 branch protection，要讓 `github-actions[bot]` 可以略過規則直接 push，或改用有權限的 token，否則文件更新會被擋下。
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
