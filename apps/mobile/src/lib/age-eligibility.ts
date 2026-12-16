export const AGE_POLICY_VERSION = "2026-12-16";
export type AgeEligibility = "required" | "eligible" | "restricted";

/** Missing/old cached fields must not grant app access. The server checks too. */
export function isAgeEligible(user: { age_eligibility?: AgeEligibility; age_policy_version?: string } | null): boolean {
  return user?.age_eligibility === "eligible" && user.age_policy_version === AGE_POLICY_VERSION;
}
