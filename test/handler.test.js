'use strict';
const test = require('node:test');
const assert = require('node:assert');

process.env.ALLOWED_CALLERS = 'svc-a, svc-b';
const { main } = require('../src/handler');

test('allowed caller gets 200', async () => {
  const res = await main({ headers: { 'x-caller-id': 'svc-a' } });
  assert.strictEqual(res.statusCode, 200);
});

test('header lookup is case-insensitive', async () => {
  const res = await main({ headers: { 'X-Caller-Id': 'svc-b' } });
  assert.strictEqual(res.statusCode, 200);
});

test('unknown caller gets 403', async () => {
  const res = await main({ headers: { 'x-caller-id': 'svc-x' } });
  assert.strictEqual(res.statusCode, 403);
});

test('missing header gets 403', async () => {
  const res = await main({ headers: {} });
  assert.strictEqual(res.statusCode, 403);
});
