"use client";

import { useEffect, useState } from "react";
import { WS_URL, sessionToken } from "./api";
import type { Color, MatchState, MoveRecord, ServerMessage } from "./types";

export type ConnectionStatus = "idle" | "connecting" | "open" | "reconnecting";

export interface InvalidCue {
  color: Color;
  attempt: number;
  reason: string;
  at: number;
}

export interface MoveCue {
  move: MoveRecord;
  at: number;
}

export interface MatchSocket {
  state: MatchState | null;
  connection: ConnectionStatus;
  lastInvalid: InvalidCue | null;
  lastMove: MoveCue | null;
  lastError: string | null;
}

/**
 * Subscribes to `/ws/matches/{id}`. The server pushes a full `state` after every
 * change, so `state` is simply replaced. Other events are surfaced as transient cues.
 * Reconnects with exponential backoff (0.5s → 8s) until the id changes or unmounts.
 */
export function useMatchSocket(matchId: string | null, initial: MatchState | null = null): MatchSocket {
  const [state, setState] = useState<MatchState | null>(initial);
  const [connection, setConnection] = useState<ConnectionStatus>("idle");
  const [lastInvalid, setLastInvalid] = useState<InvalidCue | null>(null);
  const [lastMove, setLastMove] = useState<MoveCue | null>(null);
  const [lastError, setLastError] = useState<string | null>(null);

  // Reset local state when switching matches (render-phase adjustment pattern).
  const [trackedId, setTrackedId] = useState(matchId);
  if (trackedId !== matchId) {
    setTrackedId(matchId);
    setState(initial);
    setLastInvalid(null);
    setLastMove(null);
    setLastError(null);
    setConnection(matchId ? "connecting" : "idle");
  }

  useEffect(() => {
    if (!matchId) return;
    let ws: WebSocket | null = null;
    let attempt = 0;
    let disposed = false;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;

    const connect = () => {
      if (disposed) return;
      setConnection(attempt === 0 ? "connecting" : "reconnecting");
      ws = new WebSocket(`${WS_URL}/ws/matches/${matchId}`);
      ws.onopen = () => {
        ws?.send(JSON.stringify({ type: "authenticate", token: sessionToken() }));
        attempt = 0;
        setConnection("open");
        pingTimer = setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
        }, 25_000);
      };
      ws.onmessage = (ev: MessageEvent<string>) => {
        let msg: ServerMessage;
        try {
          msg = JSON.parse(ev.data) as ServerMessage;
        } catch {
          return;
        }
        switch (msg.type) {
          case "state":
            setState(msg.state);
            break;
          case "move":
            setLastMove({ move: msg.move, at: Date.now() });
            break;
          case "invalid_move":
            setLastInvalid({ color: msg.color, attempt: msg.attempt, reason: msg.reason, at: Date.now() });
            break;
          case "error":
            setLastError(msg.message);
            break;
          default:
            break;
        }
      };
      ws.onclose = (event) => {
        if (pingTimer) clearInterval(pingTimer);
        pingTimer = null;
        if (disposed) return;
        if (event.code === 4404 || event.code === 4403) {
          setState(null);
          setLastError("This match is private or no longer available.");
          setConnection("idle");
          return;
        }
        const delay = Math.min(8000, 500 * 2 ** attempt);
        attempt += 1;
        setConnection("reconnecting");
        retryTimer = setTimeout(connect, delay);
      };
      ws.onerror = () => ws?.close();
    };

    connect();
    return () => {
      disposed = true;
      if (retryTimer) clearTimeout(retryTimer);
      if (pingTimer) clearInterval(pingTimer);
      ws?.close();
    };
  }, [matchId]);

  return { state, connection, lastInvalid, lastMove, lastError };
}
