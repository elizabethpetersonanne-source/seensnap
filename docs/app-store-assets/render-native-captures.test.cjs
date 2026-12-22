'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { loadCaptures, SLIDES } = require('./render-native-captures.cjs');

// Header-only test bytes exercise input rejection, never generate artwork.
// The browser independently decodes each complete image during actual rendering.
function header(width, height, marker) {
  const bytes = Buffer.alloc(34);
  Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]).copy(bytes);
  bytes.writeUInt32BE(13, 8); bytes.write('IHDR', 12);
  bytes.writeUInt32BE(width, 16); bytes.writeUInt32BE(height, 20); bytes[33] = marker;
  return bytes;
}
function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'artwork-input-test-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  fs.mkdirSync(path.join(root, 'iphone'));
  const manifest = { schema_version: 1, source_commit: 'a'.repeat(40), capture_kind: 'ios-simulator', data_kind: 'synthetic-fixture', devices: { iphone: { name: 'iPhone 17', runtime: 'iOS test runtime', captures: {} } } };
  SLIDES.forEach((id, i) => { const file = 'iphone/' + id + '.png'; manifest.devices.iphone.captures[id] = file; fs.writeFileSync(path.join(root, file), header(1206, 2622, i)); });
  const write = () => fs.writeFileSync(path.join(root, 'capture-manifest.json'), JSON.stringify(manifest));
  write(); return { root, manifest, write };
}
test('accepts six distinct native headers and records exact provenance', t => {
  const { root } = fixture(t), result = loadCaptures(root, ['iphone']);
  assert.equal(result.files.length, 6); assert.equal(result.files[0].width, 1206);
  assert.match(result.files[0].sha256, /^[a-f0-9]{64}$/);
  assert.match(result.manifestSha256, /^[a-f0-9]{64}$/);
});
test('missing screen blocks the complete set', t => {
  const f = fixture(t); delete f.manifest.devices.iphone.captures.teams; f.write();
  assert.throws(() => loadCaptures(f.root, ['iphone']), /exactly the six/);
});
test('web and absent source identity cannot masquerade as native evidence', t => {
  const f = fixture(t); f.manifest.capture_kind = 'web'; f.write();
  assert.throws(() => loadCaptures(f.root, ['iphone']), /Web screenshots are not native/);
  f.manifest.capture_kind = 'ios-simulator'; f.manifest.source_commit = ''; f.write();
  assert.throws(() => loadCaptures(f.root, ['iphone']), /full source commit/);
});
test('wrong device dimensions are rejected instead of stretched', t => {
  const f = fixture(t); fs.writeFileSync(path.join(f.root, 'iphone/swipe.png'), header(2064, 2752, 1));
  assert.throws(() => loadCaptures(f.root, ['iphone']), /unsupported native dimensions/);
});
test('reusing one screenshot for several pages is rejected', t => {
  const f = fixture(t); fs.copyFileSync(path.join(f.root, 'iphone/discover.png'), path.join(f.root, 'iphone/swipe.png'));
  assert.throws(() => loadCaptures(f.root, ['iphone']), /identical screenshots/);
});
test('capture job evidence must match the actual PNG bytes', t => {
  const f = fixture(t);
  f.manifest.devices.iphone.evidence = { discover: { width: 1206, height: 2622, sha256: '0'.repeat(64) } };
  f.write();
  assert.throws(() => loadCaptures(f.root, ['iphone']), /native capture job evidence/);
});
test('capture cannot escape its input directory via a symlink', t => {
  const f = fixture(t), outside = fs.mkdtempSync(path.join(os.tmpdir(), 'artwork-outside-'));
  t.after(() => fs.rmSync(outside, { recursive: true, force: true }));
  const image = path.join(outside, 'elsewhere.png'); fs.writeFileSync(image, header(1206, 2622, 42));
  fs.unlinkSync(path.join(f.root, 'iphone/discover.png')); fs.symlinkSync(image, path.join(f.root, 'iphone/discover.png'));
  assert.throws(() => loadCaptures(f.root, ['iphone']), /escapes its directory/);
});
