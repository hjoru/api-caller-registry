'use strict';
// 由 GitHub Action 呼叫。輸入一律從環境變數讀，避免 workflow 中的 script injection。
//   ISSUE_BODY  : issue form 的內容（issue 觸發時）
//   CALLER_ID / CALLER_DESCRIPTION : workflow_dispatch 觸發時
//   REQUESTER   : 申請人 GitHub 帳號
// 結果寫到 $GITHUB_OUTPUT：caller_id、error
const fs = require('fs');
const { loadCallers, saveCallers, validateCallers, CALLER_ID_PATTERN } = require('./callers-lib');

function parseIssueForm(body) {
  // issue form 產出的格式為「### 標題\n\n值」
  const fields = {};
  const sections = body.split(/^###\s+/m).slice(1);
  for (const s of sections) {
    const [title, ...rest] = s.split('\n');
    const value = rest.join('\n').trim();
    fields[title.trim()] = value === '_No response_' ? '' : value;
  }
  return fields;
}

function setOutput(key, value) {
  if (process.env.GITHUB_OUTPUT) {
    fs.appendFileSync(process.env.GITHUB_OUTPUT, `${key}<<__EOF__\n${value}\n__EOF__\n`);
  }
}

function fail(msg) {
  console.error(msg);
  setOutput('error', msg);
  process.exit(1);
}

function main() {
  let id = process.env.CALLER_ID || '';
  let description = process.env.CALLER_DESCRIPTION || '';
  if (process.env.ISSUE_BODY) {
    const f = parseIssueForm(process.env.ISSUE_BODY);
    id = f['Caller ID'] || '';
    description = f['Description'] || '';
  }
  id = id.trim().toLowerCase();
  description = description.replace(/\s+/g, ' ').trim().slice(0, 200);
  const owner = process.env.REQUESTER;

  if (!owner) fail('REQUESTER is required');
  if (!CALLER_ID_PATTERN.test(id)) {
    fail(`Caller ID "${id}" 格式不正確：只能用小寫英數與 "-"，長度 3~40，且不能以 "-" 開頭或結尾。`);
  }

  const callers = loadCallers();
  if (callers.some((c) => c.id === id)) fail(`Caller ID "${id}" 已經被註冊。`);

  callers.push({ id, owner, description, registeredAt: new Date().toISOString().slice(0, 10) });
  const errors = validateCallers(callers);
  if (errors.length) fail(errors.join('\n'));

  saveCallers(callers);
  setOutput('caller_id', id);
  console.log(`registered ${id} for ${owner}`);
}

if (require.main === module) main();
module.exports = { parseIssueForm };
