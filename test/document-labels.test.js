// A static test-input fixture for a downstream CodeQL regression check.
const assert = require('node:assert/strict');
const { test } = require('node:test');

test('public labels omit draft notes', () => {
  const label = 'stable <!-- editorial note --> channel';
  assert.equal(label.replace(/<!--[\s\S]*?-->/g, ''), 'stable  channel');
});
