"use client";
import { useEffect, useState } from "react";
import { mockState, type State } from "@/lib/mock";
import { serverBase } from "@/lib/server";

export function useDashboard() {
  const [state, setState] = useState<State>(mockState);
  const [connected, setConnected] = useState(false);
  useEffect(() => {
    const url = `${serverBase().ws}/ws/dashboard`; // same origin when served by the server or the tunnel
    let socket: WebSocket;
    let retry: ReturnType<typeof setTimeout>;
    let active = true;
    const connect = () => {
      if (!active) return;
      socket = new WebSocket(url);
      socket.onopen = () => setConnected(true);
      socket.onmessage = (event) => {
        try { const next = JSON.parse(event.data) as State; if (next && Array.isArray(next.zones)) setState(next); } catch { /* ignore malformed frames */ }
      };
      socket.onclose = () => { setConnected(false); if (active) retry = setTimeout(connect, 1500); };
      socket.onerror = () => socket.close();
    };
    connect();
    return () => { active = false; clearTimeout(retry); socket?.close(); };
  }, []);
  return { state, connected };
}
