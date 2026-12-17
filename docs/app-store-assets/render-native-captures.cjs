#!/usr/bin/env node
'use strict';

/** Compose genuine simulator/device PNGs with the existing local artwork studio.
 * Nothing is uploaded, no app UI is synthesized, and no app screenshot is cropped.
 * Outputs remain review artwork until checked against the intended public build.
 */
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');

const SLIDES = ['discover', 'swipe', 'concierge', 'scenedna', 'picks', 'teams'];
const SIZES = {
  iphone: { output: [1206, 2622], input: [[1179, 2556], [1206, 2622]] },
  ipad: { output: [2064, 2752], input: [[2064, 2752], [2048, 2732]] },
};
const KIT = __dirname;
const sha256 = bytes => crypto.createHash('sha256').update(bytes).digest('hex');

function fail(message) { throw new Error(message); }
function dimensions(bytes) {
  if (bytes.length < 33 || !bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])) || bytes.toString('ascii', 12, 16) !== 'IHDR') {
    fail('Expected an original PNG screenshot with an IHDR header.');
  }
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
}

function loadCaptures(captureDir, deviceKinds = ['iphone', 'ipad']) {
  const root = fs.realpathSync(captureDir);
  const manifestPath = path.join(root, 'capture-manifest.json');
  const raw = fs.readFileSync(manifestPath);
  const manifest = JSON.parse(raw);
  if (manifest.schema_version !== 1) fail('capture-manifest.json needs schema_version: 1.');
  if (!/^[a-f0-9]{40}$/.test(manifest.source_commit || '')) fail('Capture provenance must identify the full source commit.');
  if (!['ios-simulator', 'ios-device'].includes(manifest.capture_kind)) fail('Only actual iOS simulator or iOS device captures are accepted. Web screenshots are not native captures.');
  if (!['synthetic-fixture', 'controlled-test-account'].includes(manifest.data_kind)) fail('Use a synthetic fixture or controlled test account without personal customer information.');
  const files = [];
  for (const kind of deviceKinds) {
    if (!SIZES[kind]) fail('Unknown device: ' + kind);
    const device = manifest.devices?.[kind];
    if (!device || !device.name || !device.runtime) fail('Missing device name/runtime for ' + kind);
    if (Object.keys(device.captures || {}).sort().join(',') !== [...SLIDES].sort().join(',')) fail(kind + ' must provide exactly the six named native screens.');
    const hashes = new Set();
    for (const id of SLIDES) {
      const relative = device.captures[id];
      if (typeof relative !== 'string' || path.isAbsolute(relative)) fail('Capture paths must be relative to the capture directory.');
      const file = fs.realpathSync(path.resolve(root, relative));
      if (!file.startsWith(root + path.sep)) fail('Capture path escapes its directory.');
      const bytes = fs.readFileSync(file);
      if (bytes.length > 40 * 1024 * 1024) fail(relative + ' exceeds 40 MB.');
      const size = dimensions(bytes);
      if (!SIZES[kind].input.some(([w, h]) => w === size[0] && h === size[1])) fail(relative + ': unsupported native dimensions ' + size.join(' × ') + '. Do not stretch a capture from another device.');
      const digest = sha256(bytes);
      const evidence = device.evidence?.[id];
      if (evidence && (evidence.sha256 !== digest || evidence.width !== size[0] || evidence.height !== size[1])) fail(relative + ': bytes do not match the native capture job evidence.');
      if (hashes.has(digest)) fail(kind + ': two screen slots contain identical screenshots. Capture each actual screen.');
      hashes.add(digest);
      files.push({ kind, id, relative, bytes, sha256: digest, width: size[0], height: size[1], device: device.name, runtime: device.runtime });
    }
  }
  return { manifest, manifestSha256: sha256(raw), files };
}

function parseArgs(argv) {
  const result = { devices: ['iphone', 'ipad'] };
  for (let i = 0; i < argv.length; i++) {
    const flag = argv[i];
    if (flag === '--validate-only') result.validateOnly = true;
    else if (flag === '--help') result.help = true;
    else if (['--captures', '--output', '--chromium', '--devices', '--expected-source-commit'].includes(flag)) {
      const value = argv[++i];
      if (!value || value.startsWith('--')) fail('Missing value for ' + flag);
      result[flag.slice(2)] = flag === '--devices' ? value.split(',') : value;
    } else fail('Unknown option: ' + flag);
  }
  if (new Set(result.devices).size !== result.devices.length) fail('Do not repeat a device.');
  return result;
}

async function serveKit() {
  const allowed = new Set([
    'composition.html', 'branding/seensnap-mark-gold.png', 'artwork/scenedna-background.png',
    'fonts/InstrumentSans-Bold.ttf', 'fonts/InstrumentSans-Regular.ttf',
  ]);
  const mime = { '.html': 'text/html; charset=utf-8', '.png': 'image/png', '.ttf': 'font/ttf' };
  const server = http.createServer((req, res) => {
    const name = new URL(req.url, 'http://localhost').pathname.slice(1);
    if (!allowed.has(name)) { res.writeHead(404); res.end(); return; }
    try {
      const bytes = fs.readFileSync(path.join(KIT, name));
      res.writeHead(200, { 'Content-Type': mime[path.extname(name)], 'Cache-Control': 'no-store' });
      res.end(bytes);
    } catch { res.writeHead(500); res.end(); }
  });
  await new Promise((resolve, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', resolve); });
  return { server, origin: 'http://127.0.0.1:' + server.address().port };
}

async function render(input, options) {
  if (!options.output) fail('Provide --output with a new directory.');
  const destination = path.resolve(options.output);
  if (fs.existsSync(destination)) fail('Output directory already exists; use a new directory to preserve prior artwork.');
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  const temporary = fs.mkdtempSync(path.join(path.dirname(destination), '.seensnap-artwork-'));
  let browser, server;
  try {
    let chromium;
    try { ({ chromium } = require('playwright')); }
    catch { fail('Install Playwright in this kit or expose it through NODE_PATH. See RENDER_NATIVE_CAPTURES.md.'); }
    const local = await serveKit(); server = local.server;
    browser = await chromium.launch({ headless: true, ...(options.chromium ? { executablePath: options.chromium } : {}) });
    const context = await browser.newContext({ serviceWorkers: 'block' });
    // The composition has no reason to contact any external service.
    await context.route('**/*', route => route.request().url().startsWith(local.origin + '/') ? route.continue() : route.abort());
    const page = await context.newPage();
    await page.goto(local.origin + '/composition.html');
    await page.waitForFunction(() => typeof assetsReady !== 'undefined' && assetsReady, null, { timeout: 15000 });
    const copied = [];
    for (const capture of input.files) {
      const data = await page.evaluate(async ({ kind, id, imageData }) => {
        const index = slides.findIndex(slide => slide[0] === id);
        if (index < 0) throw new Error('Unknown artwork slide');
        const image = await imageFrom(imageData);
        device.value = kind;
        captures[kind][index] = { image, name: id + '.png' };
        const canvas = document.createElement('canvas');
        draw(canvas, index, false);
        const blob = await rgbPng(canvas);
        return new Promise((resolve, reject) => {
          const reader = new FileReader(); reader.onload = () => resolve(reader.result.split(',')[1]); reader.onerror = reject; reader.readAsDataURL(blob);
        });
      }, { kind: capture.kind, id: capture.id, imageData: 'data:image/png;base64,' + capture.bytes.toString('base64') });
      const bytes = Buffer.from(data, 'base64');
      const expected = SIZES[capture.kind].output;
      if (dimensions(bytes).join() !== expected.join() || bytes[25] !== 2) fail('Output dimensions or opaque RGB format are invalid.');
      const output = `en-US_${capture.kind}_${String(SLIDES.indexOf(capture.id) + 1).padStart(2, '0')}-${capture.id}.png`;
      fs.writeFileSync(path.join(temporary, output), bytes);
      copied.push({ output, output_sha256: sha256(bytes), width: expected[0], height: expected[1], capture: capture.relative, capture_sha256: capture.sha256, device: capture.device, runtime: capture.runtime });
    }
    for (const kind of options.devices) {
      const data = await page.evaluate(async ({ kind, source, dataKind, configuration }) => {
        const sheet = document.createElement('canvas');
        const cellW = 410, cellH = kind === 'iphone' ? 920 : 620, pad = 36, header = 134;
        sheet.width = cellW * 3 + pad * 4; sheet.height = header + cellH * 2 + pad * 3;
        const ctx = sheet.getContext('2d', { alpha: false }); ctx.fillStyle = '#080B0E'; ctx.fillRect(0, 0, sheet.width, sheet.height);
        ctx.fillStyle = '#FFE600'; ctx.font = '700 30px Instrument'; ctx.fillText('SEENSNAP · ' + kind.toUpperCase() + ' · ARTWORK REVIEW', pad, 48);
        ctx.fillStyle = '#B8BEC3'; ctx.font = '400 18px Instrument'; ctx.fillText('Actual native captures · ' + configuration + ' · ' + dataKind + ' · source ' + source.slice(0, 12), pad, 82);
        ctx.fillText('Review content, legibility, release match and rights before public upload.', pad, 111);
        device.value = kind;
        slides.forEach((slide, index) => {
          if (!captures[kind][index]) throw new Error('Contact sheet cannot contain missing captures');
          const frame = document.createElement('canvas'); draw(frame, index, false);
          const x = pad + (index % 3) * (cellW + pad), y = header + pad + Math.floor(index / 3) * (cellH + pad);
          const scale = Math.min(cellW / frame.width, (cellH - 35) / frame.height);
          ctx.drawImage(frame, x + (cellW - frame.width * scale) / 2, y, frame.width * scale, frame.height * scale);
          ctx.fillStyle = '#B8BEC3'; ctx.font = '400 19px Instrument'; ctx.fillText(String(index + 1).padStart(2, '0') + ' · ' + slide[0], x, y + cellH - 8);
        });
        const blob = await rgbPng(sheet);
        return new Promise((resolve, reject) => { const r = new FileReader(); r.onload = () => resolve(r.result.split(',')[1]); r.onerror = reject; r.readAsDataURL(blob); });
      }, { kind, source: input.manifest.source_commit, dataKind: input.manifest.data_kind, configuration: input.manifest.configuration || 'configuration unspecified' });
      fs.writeFileSync(path.join(temporary, 'REVIEW_' + kind + '_contact-sheet.png'), Buffer.from(data, 'base64'));
    }
    const hashes = {};
    for (const file of ['composition.html', 'branding/seensnap-mark-gold.png', 'artwork/scenedna-background.png', 'fonts/InstrumentSans-Bold.ttf', 'fonts/InstrumentSans-Regular.ttf']) hashes[file] = sha256(fs.readFileSync(path.join(KIT, file)));
    const record = {
      schema_version: 1, status: 'artwork_for_review', public_upload_approved: false,
      source_commit: input.manifest.source_commit, capture_kind: input.manifest.capture_kind, data_kind: input.manifest.data_kind,
      configuration: input.manifest.configuration || null, capture_workflow_run: input.manifest.workflow_run || null,
      fixture: input.manifest.fixture || null, screen_states: input.manifest.screen_states || null,
      capture_manifest_sha256: input.manifestSha256, composition_assets_sha256: hashes,
      renderer: 'Existing composition.html rendered locally with Playwright; actual native screenshot pixels fitted proportionally, never cropped or repainted.',
      outputs: copied,
      remaining_review: ['Actual captured screen matches its named frame and the intended public build.', 'Visible content, fonts and marketing imagery have appropriate rights.', 'Claims and readability have been checked at full output size.'],
    };
    fs.writeFileSync(path.join(temporary, 'artwork-manifest.json'), JSON.stringify(record, null, 2) + '\n');
    fs.copyFileSync(path.join(path.resolve(options.captures), 'capture-manifest.json'), path.join(temporary, 'capture-manifest.json'));
    fs.writeFileSync(path.join(temporary, 'READ-ME-BEFORE-UPLOAD.txt'), 'These compositions contain actual native captures. They are review artwork, not evidence of backend, subscription or App Store approval.\nReview both contact sheets and every full-size PNG. Original captures are retained separately; artwork-manifest.json records hashes and source provenance.\n');
    fs.renameSync(temporary, destination);
    return { output: destination, images: copied.length, contact_sheets: options.devices.length, status: record.status };
  } finally {
    await browser?.close();
    if (server) await new Promise(resolve => server.close(resolve));
    if (fs.existsSync(temporary)) fs.rmSync(temporary, { recursive: true });
  }
}

async function main() {
  const options = parseArgs(process.argv.slice(2));
  if (options.help) { console.log('node render-native-captures.cjs --captures DIR --output NEW_DIR [--devices iphone,ipad] [--chromium PATH] [--expected-source-commit SHA] [--validate-only]'); return; }
  if (!options.captures) fail('Provide --captures containing capture-manifest.json and actual screenshots.');
  const input = loadCaptures(options.captures, options.devices);
  if (options['expected-source-commit'] && options['expected-source-commit'] !== input.manifest.source_commit) fail('Capture source does not match --expected-source-commit.');
  if (options.validateOnly) { console.log(JSON.stringify({ valid: true, source_commit: input.manifest.source_commit, captures: input.files.length, manifest_sha256: input.manifestSha256 })); return; }
  console.log(JSON.stringify(await render(input, options), null, 2));
}
if (require.main === module) main().catch(error => { console.error('Artwork rendering stopped: ' + error.message); process.exitCode = 1; });
module.exports = { loadCaptures, dimensions, parseArgs, SLIDES, SIZES };
