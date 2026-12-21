"use client";

import { useEffect, useState } from "react";

/**
 * Returns Date.now(), refreshed every `intervalMs` while `active`.
 * Starts at 0 (so prerendering stays deterministic); callers must treat 0 as "unknown".
 */
export function useNow(active: boolean, intervalMs = 100): number {
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [active, intervalMs]);
  return now;
}
