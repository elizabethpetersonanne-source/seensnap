import { AppState } from "react-native";
import { onMembershipChanged } from "./membership-events";
import { useEffect, useState } from "react";

import { apiRequest } from "./api";

export type EntitlementResponse = {
  tier: "premium" | "free";
  sources: string[];
  expires_at: string | null;
  verified: boolean;
  concierge_monthly_cap: number | null;
  is_beta: boolean;
  is_lifetime?: boolean; // Optional while older backend releases drain.
};

export async function fetchEntitlement(token: string): Promise<EntitlementResponse> {
  return apiRequest<EntitlementResponse>("/me/entitlement", { token });
}

export function useEntitlement(token: string | null): EntitlementResponse | null {
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const changed = () => setRevision(value => value + 1);
    const stop = onMembershipChanged(changed);
    const subscription = AppState.addEventListener("change", value => { if (value === "active") changed(); });
    return () => { stop(); subscription.remove(); };
  }, []);
  const [state, setState] = useState<EntitlementResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!token) {
      setState(null);
      return;
    }
    setState(null);
    void fetchEntitlement(token)
      .then((res) => {
        if (!cancelled) setState(res);
      })
      .catch(() => {
        if (!cancelled) {
          // Unknown access is not a confirmed Free plan. The server still
          // authorizes every protected request.
          setState({
            tier: "free",
            sources: [],
            expires_at: null,
            verified: false,
            concierge_monthly_cap: null,
            is_beta: false,
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, revision]);

  return state;
}
