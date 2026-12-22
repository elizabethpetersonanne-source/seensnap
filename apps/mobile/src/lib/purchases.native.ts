import Constants from "expo-constants";
import { Platform } from "react-native";
import type { PurchasesPackage } from "react-native-purchases";
import { getItem, setItem, deleteItem } from "./session-storage";

export type StorePackage = PurchasesPackage;
const apiKey = process.env.EXPO_PUBLIC_REVENUECAT_APPLE_KEY || "";
export const nativePurchasesAvailable = Platform.OS === "ios" && Constants.appOwnership !== "expo" && apiKey.startsWith("appl_");
let queue: Promise<unknown> = Promise.resolve();
let configured = false;
const pendingKey = (userId: string) => `seensnap.purchase-pending.${userId}`;
// Installed RevenueCat PURCHASES_ERROR_CODE values: cancellation and rejected
// payment/product/user/configuration/offer inputs. No transaction completed.
// https://www.revenuecat.com/docs/test-and-launch/errors
const rejectedPurchaseCodes = new Set(["1", "3", "4", "5", "14", "18", "19", "23", "24", "26", "28", "34"]);

// A completed/pending Apple payment must survive navigation and app restarts
// until our backend verifies it. Never unlock Premium from this local marker.
export async function hasPendingPurchase(userId: string): Promise<boolean> {
  return (await pendingPurchaseReason(userId)) !== null;
}
export async function pendingPurchaseReason(userId: string): Promise<"approval" | "verification" | null> {
  const state = await getItem(pendingKey(userId));
  return state === "approval" ? "approval" : state ? "verification" : null;
}
export async function clearPendingPurchase(userId: string): Promise<void> {
  await deleteItem(pendingKey(userId));
}

// Every operation binds to the signed-in SeenSnap UUID before touching the store.
// Serialize login + purchase/restore to prevent a concurrent account switch from
// changing the RevenueCat customer half way through an Apple purchase sheet.
function forUser<T>(userId: string, action: (sdk: typeof import("react-native-purchases").default) => Promise<T>): Promise<T> {
  const task = queue.catch(() => {}).then(async () => {
    if (!nativePurchasesAvailable || !/^[0-9a-f-]{36}$/i.test(userId)) throw new Error("Purchases are not available in this build.");
    const sdk = (await import("react-native-purchases")).default;
    if (!configured) {
      sdk.configure({ apiKey, appUserID: userId });
      configured = true;
    } else if (await sdk.getAppUserID() !== userId) {
      await sdk.logIn(userId);
    }
    return action(sdk);
  });
  queue = task;
  return task;
}

export function storePackages(userId: string, productIds: string[]): Promise<StorePackage[]> {
  return forUser(userId, async sdk => {
    const offering = (await sdk.getOfferings()).current;
    return (offering?.availablePackages || []).filter(pack => productIds.includes(pack.product.identifier)
      && ["P1M", "P1Y"].includes(pack.product.subscriptionPeriod || ""))
      .sort((a, b) => Number(b.product.subscriptionPeriod === "P1Y") - Number(a.product.subscriptionPeriod === "P1Y"));
  });
}

export async function buyPackage(userId: string, pack: StorePackage): Promise<void> {
  await forUser(userId, async sdk => {
    if (await hasPendingPurchase(userId)) throw new Error("Restore your pending purchase before starting another.");
    // Write before presenting StoreKit so app termination cannot lose this state.
    await setItem(pendingKey(userId), "verification");
    try { await sdk.purchasePackage(pack); }
    catch (error) {
      const failure = error as { userCancelled?: boolean; code?: string };
      // StoreKit/SDK rejected before payment. Network/receipt/backend failures can
      // occur after payment and must retain the restore-before-retry marker.
      if (failure.userCancelled || rejectedPurchaseCodes.has(String(failure.code))) await clearPendingPurchase(userId);
      else if (String(failure.code) === "20") await setItem(pendingKey(userId), "approval");
      throw error;
    }
  });
}

export async function restoreStorePurchases(userId: string): Promise<{ hasActiveSubscriptions: boolean }> {
  return forUser(userId, async sdk => {
    const info = await sdk.restorePurchases();
    // Missing/malformed SDK data is unknown, never proof of no purchase.
    return { hasActiveSubscriptions: !Array.isArray(info?.activeSubscriptions) || info.activeSubscriptions.length > 0 };
  });
}
