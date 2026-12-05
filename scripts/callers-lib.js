'use strict';
const fs = require('fs');
const path = require('path');

const CALLERS_FILE = path.join(__dirname, '..', 'callers', 'callers.json');
// 小寫英數與 -，3~40 字元，不能以 - 開頭或結尾
const CALLER_ID_PATTERN = /^[a-z0-9](?:[a-z0-9-]{1,38})[a-z0-9]$/;
// Lambda 所有環境變數合計上限 4KB，保留空間給其他變數
const MAX_ENV_BYTES = 3500;

function loadCallers(file = CALLERS_FILE) {
  return JSON.parse(fs.readFileSync(file, 'utf8')).callers;
}

function saveCallers(callers, file = CALLERS_FILE) {
  const sorted = [...callers].sort((a, b) => a.id.localeCompare(b.id));
  fs.writeFileSync(file, JSON.stringify({ callers: sorted }, null, 2) + '\n');
}

function toEnvValue(callers) {
  return callers.map((c) => c.id).join(',');
}

function validateCallers(callers) {
  const errors = [];
  const seen = new Set();
  for (const c of callers) {
    if (!CALLER_ID_PATTERN.test(c.id || '')) errors.push(`invalid caller id: "${c.id}"`);
    if (seen.has(c.id)) errors.push(`duplicate caller id: "${c.id}"`);
    if (!c.owner) errors.push(`caller "${c.id}" has no owner`);
    seen.add(c.id);
  }
  const size = Buffer.byteLength(toEnvValue(callers));
  if (size > MAX_ENV_BYTES) {
    errors.push(`ALLOWED_CALLERS is ${size} bytes, exceeds ${MAX_ENV_BYTES} (Lambda env limit is 4KB)`);
  }
  return errors;
}

module.exports = { CALLERS_FILE, CALLER_ID_PATTERN, loadCallers, saveCallers, toEnvValue, validateCallers };
