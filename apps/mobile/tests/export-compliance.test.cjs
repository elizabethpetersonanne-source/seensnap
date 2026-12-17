const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { checkRelease } = require('../scripts/check-native-release.cjs');

const env = {
  SEENSNAP_EXPO_OWNER: 'release-owner',
  SEENSNAP_EAS_PROJECT_ID: '11111111-1111-1111-1111-111111111111',
  EXPO_PUBLIC_API_BASE_URL: 'https://example.com/api/v1',
  EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID: 'example.apps.googleusercontent.com',
};

test('release check validates the committed native encryption declaration, not only Expo config', () => {
  const nativeInfoPlist = fs.readFileSync(path.join(__dirname, '../ios/SeenSnap/Info.plist'), 'utf8');
  assert.deepEqual(checkRelease(env, { nativeInfoPlist }), []);
  for (const value of ['', '<key>ITSAppUsesNonExemptEncryption</key><true/>', '<key>ITSAppUsesNonExemptEncryption</key><false/><key>ITSAppUsesNonExemptEncryption</key><true/>']) {
    assert.ok(checkRelease(env, { nativeInfoPlist: value }).some(message => message.includes('encryption')));
  }
});

test('Expo regeneration preserves existing iOS capabilities and the same encryption declaration', () => {
  const base = require('../app.json').expo;
  const config = require('../app.config.js')({ config: base });
  assert.equal(config.ios.config.usesNonExemptEncryption, false);
  assert.equal(config.ios.infoPlist.ITSAppUsesNonExemptEncryption, false);
  assert.equal(config.ios.bundleIdentifier, base.ios.bundleIdentifier);
  assert.deepEqual(config.ios.infoPlist.UIBackgroundModes, base.ios.infoPlist.UIBackgroundModes);
  assert.deepEqual(config.ios.associatedDomains, base.ios.associatedDomains);
});
