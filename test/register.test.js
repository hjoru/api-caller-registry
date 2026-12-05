'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { parseIssueForm } = require('../scripts/register-caller');
const { validateCallers } = require('../scripts/callers-lib');

test('parses issue form body', () => {
  const body = '### Caller ID\n\nmy-service\n\n### Description\n\n_No response_\n';
  assert.deepStrictEqual(parseIssueForm(body), { 'Caller ID': 'my-service', Description: '' });
});

test('rejects bad ids and duplicates', () => {
  const errors = validateCallers([
    { id: 'ok-id', owner: 'a' },
    { id: 'ok-id', owner: 'a' },
    { id: 'Bad_ID', owner: 'a' },
  ]);
  assert.strictEqual(errors.length, 2);
});

test('callers.json in repo is valid', () => {
  const { loadCallers } = require('../scripts/callers-lib');
  assert.deepStrictEqual(validateCallers(loadCallers()), []);
});
