import * as AppleAuthentication from "expo-apple-authentication";
import Constants from "expo-constants";
import * as WebBrowser from "expo-web-browser";
import { exchangeCodeAsync, ResponseType } from "expo-auth-session";
import { useAuthRequest, discovery as googleDiscovery } from "expo-auth-session/providers/google";
import { Platform } from "react-native";
import { createContext, PropsWithChildren, useContext, useEffect, useRef, useState } from "react";

import { deactivatePushToken } from "@/lib/notifications";
import { ONBOARDING_COMPLETED_KEY } from "@/lib/onboarding";
import { setAnalyticsToken } from "@/lib/analytics";
import { publishTasteChange } from "@/lib/taste-events";
import { clearTitleStateCache } from "@/lib/title-state";
import { clearRecentSearches } from "@/lib/recent-searches";
import * as SessionStorage from "@/lib/session-storage";

import { ApiError, apiRequest } from "@/lib/api";
import { AGE_POLICY_VERSION, type AgeEligibility } from "@/lib/age-eligibility";

WebBrowser.maybeCompleteAuthSession();

const SESSION_TOKEN_KEY = "session_token";
const SESSION_USER_KEY = "session_user";
const EXPLICIT_SIGN_OUT_KEY = "auth_signed_out";
export const DEV_AUTH_ENABLED = __DEV__ && process.env.EXPO_PUBLIC_ENABLE_DEV_AUTH === "true";
const DEMO_SESSION_TOKEN = "expo-go-demo-session";

type SessionUser = {
  user_id: string;
  email: string;
  display_name: string;
  avatar_url?: string | null;
  account_status?: string;
  age_eligibility?: AgeEligibility;
  age_policy_version?: string;
};

type SessionResponse = {
  access_token: string;
  token_type: "bearer";
  user: SessionUser;
};

const EXPO_GO_FALLBACK_USER: SessionUser = {
  user_id: "expo-demo",
  email: "seensnap.demo@demo.seensnap.local",
  display_name: "SeenSnap Demo",
  avatar_url: null,
};

type AuthContextValue = {
  isLoading: boolean;
  sessionRecovery: "checking" | "retry" | null;
  retrySession: () => Promise<void>;
  sessionToken: string | null;
  user: SessionUser | null;
  isExpoGo: boolean;
  googleAvailable: boolean;
  signInWithGoogle: () => Promise<void>;
  signInWithApple: () => Promise<void>;
  signInWithDevEmail: (email: string, displayName?: string) => Promise<void>;
  signInDemo: () => Promise<void>;
  signOut: () => Promise<void>;
  confirmAge: (over18: boolean) => Promise<void>;
  refreshSessionUser: () => Promise<void>;
  updateSessionUser: (next: Partial<Pick<SessionUser, "display_name" | "avatar_url">>) => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: PropsWithChildren) {
  const [isLoading, setIsLoading] = useState(true);
  const [sessionRecovery, setSessionRecovery] = useState<"checking" | "retry" | null>("checking");
  const sessionGeneration = useRef(0);
  const sessionWrites = useRef<Promise<void>>(Promise.resolve());
  const pendingSignOut = useRef(false);
  const [sessionToken, setSessionToken] = useState<string | null>(null);
  const [user, setUser] = useState<SessionUser | null>(null);
  const isExpoGo = Constants.appOwnership === "expo";
  const authBusy = useRef(false);
  const activeSession = useRef({ token: sessionToken, owner: user?.user_id });
  activeSession.current = { token: sessionToken, owner: user?.user_id };

  // Keep the analytics module in sync with the current session so trackEvent can
  // attach the bearer token without needing React context.
  useEffect(() => {
    setAnalyticsToken(sessionToken);
    clearTitleStateCache();
    publishTasteChange(null);
  }, [sessionToken]);
  const webClientId = process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID;
  const iosClientId = process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID;
  const androidClientId = process.env.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID;
  const googleClientId = Platform.OS === "ios" ? iosClientId : Platform.OS === "android" ? androidClientId : webClientId;
  const googleAvailable = Boolean(googleClientId && !isExpoGo);
  const googleRedirectUri = Platform.OS === "ios" && iosClientId
    ? `com.googleusercontent.apps.${iosClientId.replace(/\.apps\.googleusercontent\.com$/, "")}:/oauthredirect`
    : undefined;
  const [googleRequest, , promptAsync] = useAuthRequest({
    iosClientId: iosClientId || "unconfigured",
    androidClientId: androidClientId || "unconfigured",
    webClientId: webClientId || "unconfigured",
    redirectUri: googleRedirectUri,
    responseType: Platform.OS === "web" ? ResponseType.IdToken : ResponseType.Code,
    shouldAutoExchangeCode: false,
    extraParams: { prompt: "select_account" },
  });

  async function requestDemoSession(): Promise<SessionResponse> {
    if (!DEV_AUTH_ENABLED) throw new Error("Demo sign-in is available only in local development.");
    const user = await apiRequest<SessionUser>("/auth/me", { token: DEMO_SESSION_TOKEN });
    return {
      access_token: DEMO_SESSION_TOKEN,
      token_type: "bearer",
      user,
    };
  }

  // Serialize writes so an earlier verification cannot persist over a later
  // sign-out/account switch. A generation guards both queued writes and UI.
  function writeSession(generation: number, write: () => Promise<void>) {
    const operation = sessionWrites.current.then(async () => {
      if (generation !== sessionGeneration.current) return;
      await write();
    });
    sessionWrites.current = operation.catch(() => {});
    return operation;
  }

  async function persistSession(session: SessionResponse, generation: number) {
    await writeSession(generation, async () => {
      await SessionStorage.setItem(SESSION_TOKEN_KEY, session.access_token);
      await SessionStorage.setItem(SESSION_USER_KEY, JSON.stringify(session.user));
      await SessionStorage.deleteItem(EXPLICIT_SIGN_OUT_KEY);
    });
    if (generation === sessionGeneration.current) pendingSignOut.current = false;
  }

  async function restoreSession() {
    const generation = ++sessionGeneration.current;
    const active = () => generation === sessionGeneration.current;
    setSessionRecovery("checking");
    setIsLoading(true);
    try {
      await sessionWrites.current;
      const signedOut = await SessionStorage.getItem(EXPLICIT_SIGN_OUT_KEY);
      if (!active()) return;
      if (signedOut === "1") {
        activeSession.current = { token: null, owner: undefined };
        setSessionToken(null);
        setUser(null);
        setSessionRecovery(null);
        return;
      }
      if (isExpoGo && DEV_AUTH_ENABLED) {
        let session: SessionResponse = {
          access_token: DEMO_SESSION_TOKEN, token_type: "bearer", user: EXPO_GO_FALLBACK_USER,
        };
        try { session = await requestDemoSession(); } catch { /* Local Expo Go demo only. */ }
        if (!active()) return;
        await persistSession(session, generation);
        if (!active()) return;
        activeSession.current = { token: session.access_token, owner: session.user.user_id };
        setSessionToken(session.access_token);
        setUser(session.user);
        setSessionRecovery(null);
        return;
      }
      const storedToken = await SessionStorage.getItem(SESSION_TOKEN_KEY);
      if (!active()) return;
      if (!storedToken || (!DEV_AUTH_ENABLED && storedToken === DEMO_SESSION_TOKEN)) {
        if (storedToken === DEMO_SESSION_TOKEN) {
          await writeSession(generation, async () => {
            await Promise.all([SessionStorage.deleteItem(SESSION_TOKEN_KEY), SessionStorage.deleteItem(SESSION_USER_KEY)]);
          });
        }
        if (!active()) return;
        activeSession.current = { token: null, owner: undefined };
        setSessionToken(null);
        setUser(null);
        setSessionRecovery(null);
        return;
      }
      // Cached identity/age is never authorization: protected providers stay
      // behind the recovery boundary until the server verifies this session.
      const verifiedUser = await apiRequest<SessionUser>("/auth/me", { token: storedToken });
      if (!active()) return;
      // A profile-cache write failure is not an authentication failure.
      await writeSession(generation, () => SessionStorage.setItem(SESSION_USER_KEY, JSON.stringify(verifiedUser))).catch(() => {});
      if (!active()) return;
      activeSession.current = { token: storedToken, owner: verifiedUser.user_id };
      setSessionToken(storedToken);
      setUser(verifiedUser);
      setSessionRecovery(null);
    } catch (error) {
      if (!active()) return;
      if (error instanceof ApiError && error.status === 401) {
        let cleared = true;
        await writeSession(generation, async () => {
          await Promise.all([SessionStorage.deleteItem(SESSION_TOKEN_KEY), SessionStorage.deleteItem(SESSION_USER_KEY)]);
        }).catch(() => { cleared = false; });
        if (!active()) return;
        activeSession.current = { token: null, owner: undefined };
        setSessionToken(null);
        setUser(null);
        setSessionRecovery(cleared ? null : "retry");
      } else {
        // Offline, timeout, rate limits, provider/server failures and temporary
        // Keychain failures must not destroy a still-valid saved session.
        activeSession.current = { token: null, owner: undefined };
        setSessionToken(null);
        setUser(null);
        setSessionRecovery("retry");
      }
    } finally {
      if (active()) setIsLoading(false);
    }
  }

  useEffect(() => {
    void restoreSession();
    return () => { sessionGeneration.current++; };
  }, [isExpoGo]);

  const signInWithGoogle = async () => {
    if (authBusy.current) return;
    if (!googleAvailable) throw new Error("Google sign-in is not available in this build.");
    if (!googleRequest) throw new Error("Sign-in is still loading. Please try again.");
    authBusy.current = true;
    const generation = ++sessionGeneration.current;
    setIsLoading(true);
    try {
      const result = await promptAsync();
      if (result.type === "cancel" || result.type === "dismiss") return;
      if (result.type !== "success") throw new Error("Google sign-in could not be completed. Please try again.");
      let idToken = result.params.id_token;
      if (!idToken && result.params.code && googleClientId) {
        const tokens = await exchangeCodeAsync({
          clientId: googleClientId, code: result.params.code,
          redirectUri: googleRequest.redirectUri,
          extraParams: { code_verifier: googleRequest.codeVerifier || "" },
        }, googleDiscovery);
        idToken = tokens.idToken || "";
      }
      if (!idToken) throw new Error("Google sign-in did not finish. Please try again.");
      const session = await apiRequest<SessionResponse>("/auth/google", {
        method: "POST", body: JSON.stringify({ id_token: idToken }),
      });
      if (generation !== sessionGeneration.current) return;
      await persistSession(session, generation);
      if (generation !== sessionGeneration.current) return;
      activeSession.current = { token: session.access_token, owner: session.user.user_id };
      setSessionToken(session.access_token);
      setUser(session.user);
      setSessionRecovery(null);
    } finally {
      if (generation === sessionGeneration.current) {
        authBusy.current = false;
        setIsLoading(false);
      }
    }
  };

  const signInWithDevEmail = async (email: string, displayName?: string) => {
    if (!DEV_AUTH_ENABLED) throw new Error("Test sign-in is available only in local development.");
    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail) {
      throw new Error("Enter an email to continue.");
    }
    const trimmedName = displayName?.trim() || trimmedEmail.split("@")[0];
    const generation = ++sessionGeneration.current;
    setIsLoading(true);
    try {
      const session = await apiRequest<SessionResponse>("/auth/dev", {
        method: "POST",
        body: JSON.stringify({ email: trimmedEmail, display_name: trimmedName }),
      });
      if (generation !== sessionGeneration.current) return;
      await persistSession(session, generation);
      if (generation !== sessionGeneration.current) return;
      activeSession.current = { token: session.access_token, owner: session.user.user_id };
      setSessionToken(session.access_token);
      setUser(session.user);
      setSessionRecovery(null);
    } finally {
      if (generation === sessionGeneration.current) setIsLoading(false);
    }
  };

  const signInWithApple = async () => {
    if (authBusy.current) return;
    authBusy.current = true;
    const generation = ++sessionGeneration.current;
    setIsLoading(true);
    try {
      const credential = await AppleAuthentication.signInAsync({
        requestedScopes: [
          AppleAuthentication.AppleAuthenticationScope.FULL_NAME,
          AppleAuthentication.AppleAuthenticationScope.EMAIL,
        ],
      });
      if (!credential.identityToken) {
        throw new Error("Apple sign-in did not return an identity token");
      }
      const displayName = credential.fullName?.givenName
        ? [credential.fullName.givenName, credential.fullName.familyName].filter(Boolean).join(" ")
        : undefined;
      const session = await apiRequest<SessionResponse>("/auth/apple", {
        method: "POST",
        body: JSON.stringify({ identity_token: credential.identityToken, display_name: displayName }),
      });
      if (generation !== sessionGeneration.current) return;
      await persistSession(session, generation);
      if (generation !== sessionGeneration.current) return;
      activeSession.current = { token: session.access_token, owner: session.user.user_id };
      setSessionToken(session.access_token);
      setUser(session.user);
      setSessionRecovery(null);
    } catch (error) {
      if ((error as { code?: string }).code !== "ERR_REQUEST_CANCELED") throw error;
    } finally {
      if (generation === sessionGeneration.current) {
        authBusy.current = false;
        setIsLoading(false);
      }
    }
  };

  const signInDemo = async () => {
    const generation = ++sessionGeneration.current;
    setIsLoading(true);
    try {
      const session = await requestDemoSession();
      if (generation !== sessionGeneration.current) return;
      await persistSession(session, generation);
      if (generation !== sessionGeneration.current) return;
      activeSession.current = { token: session.access_token, owner: session.user.user_id };
      setSessionToken(session.access_token);
      setUser(session.user);
      setSessionRecovery(null);
    } finally {
      if (generation === sessionGeneration.current) setIsLoading(false);
    }
  };

  const signOut = async () => {
    const token = sessionToken;
    if (activeSession.current.token !== token || activeSession.current.owner !== user?.user_id) return;
    const generation = ++sessionGeneration.current;
    pendingSignOut.current = true;
    activeSession.current = { token: null, owner: undefined };
    authBusy.current = false;
    setSessionToken(null);
    setUser(null);
    setSessionRecovery("checking");
    let cleared = false;
    try {
      await writeSession(generation, async () => {
        await SessionStorage.setItem(EXPLICIT_SIGN_OUT_KEY, "1");
        await Promise.all([
          SessionStorage.deleteItem(SESSION_TOKEN_KEY),
          SessionStorage.deleteItem(SESSION_USER_KEY),
          SessionStorage.deleteItem(ONBOARDING_COMPLETED_KEY),
          clearRecentSearches(),
        ]);
      });
      if (generation !== sessionGeneration.current) return;
      cleared = true;
      pendingSignOut.current = false;
      clearTitleStateCache();
      publishTasteChange(null);
      const { clearDiscoveryFilter } = await import("@/lib/discovery-filter");
      if (generation === sessionGeneration.current) clearDiscoveryFilter();
      if (token && !isExpoGo) void deactivatePushToken(token).catch(() => {});
    } finally {
      if (generation === sessionGeneration.current) {
        setSessionRecovery(cleared ? null : "retry");
        setIsLoading(false);
      }
    }
  };

  const confirmAge = async (over18: boolean) => {
    const token = sessionToken;
    const owner = user?.user_id;
    const generation = sessionGeneration.current;
    if (!token || !owner) throw new Error("Please sign in again.");
    if (activeSession.current.token !== token || activeSession.current.owner !== owner) throw new Error("Your account changed. Please try again.");
    let nextUser: SessionUser;
    try {
      nextUser = await apiRequest<SessionUser>("/auth/eligibility", {
        token, method: "POST", body: JSON.stringify({ over_18: over18, policy_version: AGE_POLICY_VERSION }),
      });
    } catch (error) {
      const code = error instanceof ApiError ? (error.detail as {error?: string} | null)?.error : null;
      if (code !== "age_restricted" && code !== "account_restricted") throw error;
      // A prior request may have saved the restriction before connectivity was
      // lost. Restore the authoritative state; never leave a retry escape hatch.
      nextUser = await apiRequest<SessionUser>("/auth/me", { token });
    }
    if (activeSession.current.token !== token || activeSession.current.owner !== owner || nextUser.user_id !== owner) {
      throw new Error("Your account changed. Please try again.");
    }
    await writeSession(generation, () => SessionStorage.setItem(SESSION_USER_KEY, JSON.stringify(nextUser)));
    if (generation === sessionGeneration.current && activeSession.current.token === token && activeSession.current.owner === owner) setUser(nextUser);
  };

  const refreshSessionUser = async () => {
    if (sessionToken && activeSession.current.token === sessionToken && activeSession.current.owner === user?.user_id) await restoreSession();
  };

  const updateSessionUser = async (next: Partial<Pick<SessionUser, "display_name" | "avatar_url">>) => {
    const token = sessionToken, owner = user?.user_id;
    if (!token || !owner || activeSession.current.token !== token || activeSession.current.owner !== owner) return;
    const generation = sessionGeneration.current;
    setUser((current) => {
      if (!current || current.user_id !== owner || generation !== sessionGeneration.current || activeSession.current.token !== token) {
        return current;
      }
      const merged = { ...current,
        ...(next.display_name !== undefined ? { display_name: next.display_name } : {}),
        ...(next.avatar_url !== undefined ? { avatar_url: next.avatar_url } : {}),
      };
      void writeSession(generation, () => SessionStorage.setItem(SESSION_USER_KEY, JSON.stringify(merged))).catch(() => {});
      return merged;
    });
  };

  return (
    <AuthContext.Provider
      value={{
        isLoading,
        sessionRecovery,
        retrySession: async () => { if (pendingSignOut.current) await signOut(); else await restoreSession(); },
        sessionToken,
        user,
        isExpoGo,
        googleAvailable,
        signInWithGoogle,
        signInWithApple,
        signInWithDevEmail,
        signInDemo,
        signOut,
        confirmAge,
        refreshSessionUser,
        updateSessionUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return context;
}
