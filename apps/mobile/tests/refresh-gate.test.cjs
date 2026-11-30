const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), vm = require('node:vm'), ts = require('typescript');
function gate() {
  const exports = {}; let now = 0;
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(require('node:path').join(__dirname,
    '../src/lib/refresh-gate.ts'), 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText,
    { exports, Date: { now: () => now } });
  return { value: exports.createRefreshGate(), tick: value => { now += value; } };
}
test('deduplicates in-flight requests, reuses successful loads, and retries failures', () => {
  const {value, tick} = gate();
  const finish = value.start('alice:movie', 60000);
  assert.equal(value.start('alice:movie', 60000), null);
  finish(true); assert.equal(value.start('alice:movie', 60000), null);
  tick(60001); value.start('alice:movie', 60000)(false);
  assert.equal(typeof value.start('alice:movie', 60000), 'function');
});
test('account/media resets cannot be marked fresh by an obsolete request', () => {
  const {value} = gate();
  const old = value.start('alice:movie', 60000);
  assert.equal(typeof value.start('bob:movie', 60000), 'function');
  value.clear(); old(true);
  const next = value.start('alice:movie', 60000); assert.equal(typeof next, 'function');
  next(true); assert.equal(typeof value.start('alice:movie', 60000, true), 'function');
});
