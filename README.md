# api-caller-registry

讓其他服務自助申請呼叫這支 API。

**用 issue 申請 → AI 改設定並開 PR → 值班人員 review、merge → 自動部署 → AI 更新文件並通知申請人。**

AI 只負責修改 `callers.json` 和寫文件，產出都要先通過腳本檢查。AI 只會開 PR，不會 merge；能不能部署，由 review 的人決定。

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

紫色是 AI 步驟，綠色是文件。已註冊清單見 [docs/CALLERS.md](docs/CALLERS.md)，值班班表見 [docs/ON_CALL.md](docs/ON_CALL.md)。

## 給 Caller

1. **申請**：Issues → New issue → **Register API caller**，填 Caller ID（小寫英數與 `-`，3~40 字元）和用途。結果會留言在 issue。
2. **提供 public key**：註冊完成後 API 管理員會另外聯絡你。**不要在 issue 貼任何 key**；設定好之前呼叫一律回 `403`。
3. **呼叫 API**：用自己的 private key 簽 JWT：

```bash
curl -H "Authorization: Bearer <jwt>" https://zp67kqnsp3.execute-api.ap-northeast-1.amazonaws.com/hello
```

| JWT 欄位 | 值 |
|---|---|
| `alg` | 依 key 型別：`ES256` / `ES384`（EC）、`RS256`（RSA）、`EdDSA`（Ed25519） |
| `iss`、`sub` | 都是 caller id |
| `aud` | `api-caller-registry` |
| `iat` / `exp` | 必填，有效期最長 3600 秒 |

| 回應 | 原因 |
|---|---|
| `200` | 驗證通過，回傳 caller 資訊與已驗證的 claims |
| `401` | 沒帶 token、token 格式錯誤、簽章或欄位驗證失敗 |
| `403` | caller 沒註冊，或還沒設定 public key |

## 給維護者

**AI 怎麼被把關**：兩個 AI 步驟都是 [GitHub Agentic Workflows](https://github.github.com/gh-aw/)（gh aw），用 Gemini 免費額度。申請內容可能夾帶 prompt injection，所以：

- AI 在沙箱裡執行，對 repo 唯讀，只能透過 `safeoutputs` 送出結果，拿不到 API key。
- 申請人、日期由腳本從 GitHub event 取得，不交給 AI。
- 產出一律由腳本檢查：`callers.json` 只能新增剛好一筆、不能動既有資料；`CALLERS.md` 必須與 `callers.json` 逐行一致。不通過就不寫檔、不開 PR。
- 只有對 repo 有 write 權限的人開的 issue 才會觸發註冊。

**架構**：註冊流程（AI、PR、值班、文件、通知）與部署方式分開，兩者只透過 `callers/callers.json` 銜接。

- 通用設定（時區、部署目標的說明文字）在 `registry.config.json`。
- 部署方式在 `adapters/`，目前是 [AWS Lambda adapter](adapters/aws-lambda/README.md)。換成其他 infra 時，替換 adapter 目錄與 `.github/workflows/adapter.yml` 即可。

**修改 AI 的行為**：prompt 就是 `.github/workflows/register-caller.md` 和 `update-callers-doc.md` 的內文。只改內文不用重新編譯；改了 frontmatter 要執行 `gh aw compile`，並把 `.md` 和 `.lock.yml` 一起 commit。

**移除 caller**：發 PR 刪掉 `callers/callers.json` 裡的項目，merge 後自動部署。

**初次設定**

1. Settings → Actions → General：勾選 **Allow GitHub Actions to create and approve pull requests**；建立 label `caller-registration`。
2. 修改 `registry.config.json` 的時區。
3. 依 [adapter 的說明](adapters/aws-lambda/README.md#初次設定) 設定雲端環境與 repo variables。
4. 設定 repo secret `GEMINI_API_KEY`（[Google AI Studio](https://aistudio.google.com/apikey) 申請）。改 gh aw workflow 需要安裝 `gh extension install github/gh-aw --pin v1.2.2`。
5. 維護 [docs/ON_CALL.md](docs/ON_CALL.md) 的值班班表。

**注意事項**

- 目前沒有強制 review：Free 方案的私人 repo 不能開 branch protection，「值班人員 review 後才 merge」只是流程約定。
- 用預設 `GITHUB_TOKEN` 開的 PR 不會觸發 CI；需要的話設定 secret `REGISTRY_BOT_TOKEN`（GitHub App token 或 PAT）。
- gh aw 的 Gemini engine 已標為 deprecated（仍支援），之後可能需要遷移。
- Gemini 免費額度有每日上限，超過時 workflow 會失敗，等額度恢復後在 Actions 頁面重跑。

**本地開發**

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```
