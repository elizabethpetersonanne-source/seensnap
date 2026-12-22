const config = require('../app.json').expo;
const fs = require('node:fs');
const path = require('node:path');

function checkRelease(env, options = {}) {
  const failures = [];
  if (!env.SEENSNAP_EXPO_OWNER?.trim()) failures.push('Set SEENSNAP_EXPO_OWNER to the confirmed Expo account/organization.');
  if (!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(env.SEENSNAP_EAS_PROJECT_ID || '')) failures.push('Link the SeenSnap Expo project and set SEENSNAP_EAS_PROJECT_ID.');
  try {
    const api = new URL(env.EXPO_PUBLIC_API_BASE_URL);
    if (api.protocol !== 'https:' || !api.pathname.endsWith('/api/v1') || ['localhost', '127.0.0.1'].includes(api.hostname)) throw new Error();
  } catch { failures.push('Set an HTTPS EXPO_PUBLIC_API_BASE_URL ending in /api/v1.'); }
  if (env.EXPO_PUBLIC_ENABLE_DEV_AUTH === 'true') failures.push('Test sign-in must be disabled in release builds.');
  const appleKey = env.EXPO_PUBLIC_REVENUECAT_APPLE_KEY;
  if ((appleKey || env.SEENSNAP_REQUIRE_APPLE_PURCHASES === 'true' || env.EAS_BUILD_PROFILE === 'testflight')
      && !/^appl_[A-Za-z0-9_-]{20,60}$/.test(appleKey || '')) {
    failures.push('Use only the public RevenueCat Apple SDK key in EXPO_PUBLIC_REVENUECAT_APPLE_KEY.');
  }
  if (!/^[\w-]+\.apps\.googleusercontent\.com$/.test(env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID || "")) failures.push('Set EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID so existing Google users can sign in. Use an iOS OAuth client, not a web client.');
  if (config.ios.bundleIdentifier !== 'com.seensnap.app') failures.push('Bundle ID must match the registered Apple app.');
  const nativeInfoPlist = options.nativeInfoPlist ?? fs.readFileSync(path.join(__dirname, '../ios/SeenSnap/Info.plist'), 'utf8');
  const encryptionDeclarations = [...nativeInfoPlist.matchAll(/<key>\s*ITSAppUsesNonExemptEncryption\s*<\/key>\s*(<[^>]+>)/g)];
  if (encryptionDeclarations.length !== 1 || !/^<false\s*\/>$/.test(encryptionDeclarations[0][1])) {
    failures.push('Native Info.plist must retain the reviewed exempt-encryption declaration. Re-review docs/EXPORT_ENCRYPTION_REVIEW.md before changing encryption or SDKs.');
  }
  return failures;
}

if (require.main === module && (process.env.SEENSNAP_RELEASE_BUILD === 'true' || process.argv.includes('--release'))) {
  const failures = checkRelease(process.env);
  if (failures.length) {
    console.error('Native release configuration is incomplete:\n' + failures.map(x => `- ${x}`).join('\n'));
    process.exitCode = 1;
  } else console.log('Native release configuration passed. Signing, provider credentials and device acceptance still need verification.');
}
module.exports = { checkRelease };
