'use strict';

const CALLER_HEADER = 'x-caller-id';

// 在 cold start 時解析一次；env 變更會產生新的 Lambda 版本/執行環境
const allowedCallers = new Set(
  (process.env.ALLOWED_CALLERS || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
);

function json(statusCode, body) {
  return {
    statusCode,
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  };
}

function getCallerId(event) {
  const headers = event.headers || {};
  // HTTP API (payload v2) 的 header 都是小寫；保險起見做大小寫不敏感查找
  for (const [k, v] of Object.entries(headers)) {
    if (k.toLowerCase() === CALLER_HEADER) return String(v).trim();
  }
  return '';
}

module.exports.main = async (event) => {
  const callerId = getCallerId(event);
  if (!callerId || !allowedCallers.has(callerId)) {
    return json(403, { message: 'Forbidden: caller is not registered' });
  }

  // ---- 實際的 API 邏輯放這裡 ----
  return json(200, { message: `hello, ${callerId}` });
};
