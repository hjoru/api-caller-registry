'use strict';
// 給 serverless.yml 用：${file(./scripts/load-callers.js):allowedCallers}
const { loadCallers, toEnvValue, validateCallers } = require('./callers-lib');

module.exports.allowedCallers = () => {
  const callers = loadCallers();
  const errors = validateCallers(callers);
  if (errors.length) throw new Error(`callers.json invalid:\n${errors.join('\n')}`);
  return toEnvValue(callers);
};
