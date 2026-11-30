/** Screen-local freshness and in-flight deduplication; never persistent storage. */
export function createRefreshGate() {
  const entries = new Map<string, { pending: boolean; at: number }>();
  return {
    clear() { entries.clear(); },
    start(key: string, maxAgeMs: number, force = false): ((success: boolean) => void) | null {
      const previous = entries.get(key);
      if (previous?.pending || (!force && previous && Date.now() - previous.at < maxAgeMs)) return null;
      const entry = { pending: true, at: previous?.at ?? -Infinity };
      entries.set(key, entry);
      return success => {
        if (entries.get(key) !== entry) return;
        entry.pending = false;
        if (success) entry.at = Date.now();
      };
    },
  };
}
