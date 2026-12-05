'use strict';
const { loadCallers, validateCallers } = require('./callers-lib');

const errors = validateCallers(loadCallers());
if (errors.length) {
  console.error(errors.join('\n'));
  process.exit(1);
}
console.log('callers.json OK');
