# Native encryption declaration

Reviewed December 16, 2026 for the current locked iOS dependency set. The next native build declares `ITSAppUsesNonExemptEncryption=false` in both the committed iOS `Info.plist` and dynamic Expo configuration. This means **no non-exempt encryption**, not that SeenSnap uses no encryption.

## Evidence

- The iOS React Native HTTP handler uses `NSURLSession`; app API calls use HTTPS. Embedded web content uses the platform WebKit networking stack.
- Native session storage uses `expo-secure-store` 15.0.8, whose iOS module calls Apple's Security/Keychain APIs (`SecItemAdd`, `SecItemCopyMatching`, `SecItemUpdate` and `SecItemDelete`).
- `expo-auth-session` 7.0.11 uses `expo-crypto` 15.0.9 for PKCE. Its iOS digest and random-number functions call Apple CommonCrypto and `SecRandomCopyBytes`; SeenSnap does not implement an independent encryption algorithm.
- The locked `react-native-purchases` 9.6.7 podspec selects PurchasesHybridCommon 17.19.1 / RevenueCat iOS 5.48.0. That SDK's `Sources/Security/Signing.swift` imports Apple CryptoKit for signature verification. This was source inspection only, not RevenueCat configuration or purchase validation.
- `node-forge` appears under Expo CLI/code-signing build tooling in the npm lockfile. No application source imports it; its presence in the development dependency tree is not evidence of custom encryption in the shipped iOS app.
- No custom encryption, VPN or end-to-end encrypted messaging implementation was found in SeenSnap's native/application source. Server-side authentication and cloud-provider security are not a shipped client encryption implementation.

Apple says `false` is appropriate when the app and linked third-party libraries use only encryption exempt from its export-documentation requirements, and identifies OS-provided HTTPS as a typical example. This declaration is based on those observed implementation paths; it is not a conclusion about every possible country's legal obligations.

## Build and release handling

- The release checker requires one explicit Boolean `false` declaration in the **committed native** plist, because EAS uses that native project. The Expo configuration also retains it for future regeneration.
- Revisit this assessment when adding or changing cryptographic SDKs, networking implementations, secure communications features, or independent encryption code. Do not preserve `false` merely to suppress Apple's questionnaire.
- Build 5 was previously inspected and did **not** contain this plist key. Source edits do not change that already-built archive. If uploading Build 5, answer its App Store Connect encryption questionnaire based on its actual OS-only implementation. For a newly built candidate, inspect the resulting archive to confirm the key is present and false.
- This declaration does not complete App Privacy, age-rating answers, content rights, in-app purchases or device acceptance.

## Primary sources

- [Apple: Complying with Encryption Export Regulations](https://developer.apple.com/documentation/security/complying-with-encryption-export-regulations)
- [Apple: ITSAppUsesNonExemptEncryption](https://developer.apple.com/documentation/bundleresources/information-property-list/itsappusesnonexemptencryption)
- [Apple: Determine and upload app encryption documentation](https://developer.apple.com/help/app-store-connect/manage-app-information/determine-and-upload-app-encryption-documentation/)
- [RevenueCat iOS 5.48.0 signing implementation](https://github.com/RevenueCat/purchases-ios/blob/5.48.0/Sources/Security/Signing.swift)
- Local installed sources: `react-native/Libraries/Network/RCTHTTPRequestHandler.mm`, `expo-secure-store/ios/SecureStoreModule.swift`, and `expo-auth-session/node_modules/expo-crypto/ios/CryptoModule.swift` under `apps/mobile/node_modules`.
