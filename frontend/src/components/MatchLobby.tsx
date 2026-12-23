"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { MatchListItem, MatchState } from "@/lib/types";

export function MatchLobby({ onSelect }: { onSelect: (match: MatchState) => void }) {
  const [matches, setMatches] = useState<MatchListItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const refresh = () => api.listMatches().then((rows) => { setMatches(rows); setError(null); })
    .catch(() => setError("The free server may need about a minute to wake up. Showcase replay is available now."));
  useEffect(() => {
    let cancelled = false;
    api.listMatches().then((rows) => { if (!cancelled) setMatches(rows); }).catch(() => {
      if (!cancelled) setError("Live matches are loading. Try refreshing in a minute.");
    });
    return () => { cancelled = true; };
  }, []);
  return (
    <section className="mx-auto max-w-[1480px] px-6 py-4" aria-label="Match lobby">
      <div className="flex items-center gap-4">
        <h2 className="label-caps">Your matches & public arena</h2>
        <button type="button" className="text-xs text-amber" onClick={() => void refresh()}>Refresh</button>
      </div>
      {error && <p role="status" className="mt-2 text-sm text-ink-3">{error}</p>}
      {!error && matches.length === 0 && <p className="mt-2 text-sm text-ink-3">No matches yet. Start your own private match.</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {matches.map((match) => (
          <button key={match.match_id} type="button" className="card px-4 py-3 text-left text-sm"
            onClick={() => api.getMatch(match.match_id).then(onSelect)
              .catch(() => setError("This match is private or no longer available after a server restart."))}>
            <span className="block">{match.white_label} vs {match.black_label}</span>
            <span className="text-xs text-ink-3">{match.can_control ? "Yours · " : "Spectate · "}
              {match.public ? "Public" : "Private"} · {match.status}</span>
          </button>
        ))}
      </div>
    </section>
  );
}
