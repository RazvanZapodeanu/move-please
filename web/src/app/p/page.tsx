"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Boost } from "@/lib/mock";

type Incoming = { type?: string; boost?: Boost } & Partial<Boost>;
function makeId() {
  if (typeof window === "undefined") return "guest";
  const key = "move-attendee-id";
  let id = localStorage.getItem(key);
  if (!id) { id = `a_${Math.random().toString(36).slice(2, 8)}`; localStorage.setItem(key, id); }
  return id;
}
function claimCode() { return Math.floor(100000 + Math.random() * 900000).toString(); }

export default function AttendeePage() {
  const [attendeeId, setAttendeeId] = useState("guest");
  const [connected, setConnected] = useState(false);
  const [boost, setBoost] = useState<Boost | null>(null);
  const [decision, setDecision] = useState<string>("");
  const [soundReady, setSoundReady] = useState(false);
  const [wakeReady, setWakeReady] = useState(false);
  const [flash, setFlash] = useState(false);
  const [code, setCode] = useState("------");
  const socketRef = useRef<WebSocket | null>(null);
  const previousTitle = useRef("MOVE, PLEASE!");
  const base = process.env.NEXT_PUBLIC_WS_URL?.replace(/\/$/, "");

  useEffect(() => { setAttendeeId(makeId()); }, []);
  useEffect(() => {
    if (!base || attendeeId === "guest") return;
    let active = true;
    let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      if (!active) return;
      const ws = new WebSocket(`${base}/ws/attendee/${encodeURIComponent(attendeeId)}`);
      socketRef.current = ws;
      ws.onopen = () => { setConnected(true); ws.send(JSON.stringify({ type: "join", attendee_id: attendeeId })); };
      ws.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data) as Incoming;
          const incoming = message.boost ?? (message.id && message.reward ? message as Boost : null);
          if (incoming) {
            setBoost(incoming); setDecision(""); setFlash(true); window.setTimeout(() => setFlash(false), 700);
            document.title = "New festival bonus · MOVE, PLEASE!";
            window.setTimeout(() => { document.title = previousTitle.current; }, 5000);
            if (soundReady) { try { const AudioContextClass = window.AudioContext || (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext; if (AudioContextClass) { const ctx = new AudioContextClass(); const oscillator = ctx.createOscillator(); const gain = ctx.createGain(); oscillator.frequency.value = 660; gain.gain.value = .12; oscillator.connect(gain); gain.connect(ctx.destination); oscillator.start(); oscillator.stop(ctx.currentTime + .16); oscillator.onended = () => void ctx.close(); } } catch { /* audio is optional */ } }
          }
        } catch { /* ignore malformed frames */ }
      };
      ws.onclose = () => { setConnected(false); if (active) retry = setTimeout(connect, 1600); };
      ws.onerror = () => ws.close();
    };
    connect();
    return () => { active = false; clearTimeout(retry); socketRef.current?.close(); };
  }, [base, attendeeId, soundReady]);

  useEffect(() => {
    setCode(claimCode());
    const timer = window.setInterval(() => setCode(claimCode()), 30000);
    return () => window.clearInterval(timer);
  }, []);

  const enablePhone = useCallback(async () => {
    setSoundReady(true);
    try { const AudioContextClass = window.AudioContext || (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext; if (AudioContextClass) { const ctx = new AudioContextClass(); await ctx.resume(); await ctx.close(); } } catch { /* Safari may block audio until a later gesture */ }
    try { const requestWakeLock = (navigator as Navigator & { wakeLock?: { request: (type: "screen") => Promise<{ release: () => Promise<void> }> } }).wakeLock; if (requestWakeLock) { await requestWakeLock.request("screen"); setWakeReady(true); } } catch { setWakeReady(false); }
  }, []);

  const sendDecision = (choice: "accept" | "decline" | "claim") => {
    if (!boost || !socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) return;
    socketRef.current.send(JSON.stringify({ attendee_id: attendeeId, type: choice, boost_id: boost.id, zone_id: boost.from_zones?.[0] ?? "", ts: Math.floor(Date.now() / 1000), claim_code: choice === "claim" ? code : undefined }));
    setDecision(choice === "accept" ? "Added to your evening" : choice === "decline" ? "No problem — enjoy the festival" : "Claim code sent to the stand");
  };

  const expires = useMemo(() => boost ? new Date((boost.expires_t || 0) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "", [boost]);

  return <main onClick={enablePhone} className={`min-h-[100svh] bg-[#090b10] px-5 pb-10 pt-5 text-white ${flash ? "phone-flash" : ""}`}>
    <header className="mx-auto flex max-w-md items-center justify-between"><a href="/p" className="flex items-center gap-2"><span className="grid h-9 w-9 place-items-center rounded-xl bg-emerald-300 font-black text-slate-950">↗</span><span className="text-xs font-bold tracking-[.12em]">MOVE, PLEASE!</span></a><span className="flex items-center gap-2 text-[10px] text-slate-400"><i className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-400" : "bg-amber-400"}`} />{connected ? "CONNECTED" : "DEMO MODE"}</span></header>
    <section className="mx-auto mt-10 max-w-md">
      <div className="eyebrow">YOUR FESTIVAL COMPANION</div><h1 className="mt-2 text-3xl font-semibold tracking-tight">A little more room<br />for your next stop.</h1><p className="mt-3 text-sm leading-6 text-slate-400">Optional nearby picks arrive here. You choose what works for you.</p>
      {!soundReady && <button onClick={(event) => { event.stopPropagation(); void enablePhone(); }} className="mt-5 rounded-full border border-slate-700 px-4 py-2 text-xs text-slate-300">Tap to enable sound & screen stay-on</button>}
      {soundReady && <div className="mt-4 flex gap-2 text-[10px] text-slate-500"><span>Sound ready</span><span>·</span><span>{wakeReady ? "Screen stay-on enabled" : "Keep this page open for updates"}</span></div>}
      {boost ? <article className="panel mt-8 overflow-hidden"><div className="h-1 bg-emerald-300"/><div className="p-5"><div className="flex items-center justify-between"><span className="eyebrow text-emerald-300">OPTIONAL FESTIVAL BONUS</span><span className="rounded-full bg-slate-800 px-2.5 py-1 text-[10px] text-slate-300">Until {expires}</span></div><h2 className="mt-4 text-2xl font-semibold">{boost.reward.label}</h2><p className="mt-2 text-sm text-slate-400">A quick stop at <b className="text-slate-200">{boost.to_zone.replaceAll("_", " ")}</b>.</p>
        <div className="mt-5 rounded-2xl border border-slate-700 bg-[#0b0e14] p-4 text-center"><div className="eyebrow">ROTATING CLAIM CODE · 30 SEC</div><div className="metric mt-2 text-4xl font-bold tracking-[.2em] text-emerald-300">{code}</div><div className="mt-2 text-[10px] text-slate-500">Show at the partner stand after your visit</div></div>
        {decision ? <div className="mt-5 rounded-xl bg-slate-800/70 p-4 text-center text-sm text-slate-200">{decision}{decision.startsWith("Added") && <button onClick={(e) => { e.stopPropagation(); sendDecision("claim"); }} className="mt-3 block w-full rounded-xl bg-emerald-300 py-3 font-semibold text-slate-950">Use claim code</button>}</div> : <div className="mt-5 grid grid-cols-2 gap-3"><button onClick={(e) => { e.stopPropagation(); sendDecision("decline"); }} className="rounded-xl border border-slate-700 py-3 text-sm font-medium text-slate-300">Not now</button><button onClick={(e) => { e.stopPropagation(); sendDecision("accept"); }} className="rounded-xl bg-emerald-300 py-3 text-sm font-semibold text-slate-950">Sounds good</button></div>}
      </div></article> : <div className="panel mt-8 p-6"><div className="grid h-12 w-12 place-items-center rounded-2xl bg-slate-800 text-xl">✧</div><h2 className="mt-4 text-lg font-semibold">You’re all set</h2><p className="mt-2 text-sm leading-6 text-slate-400">When there’s an optional bonus nearby, it will appear here. For this demo, connect the attendee WebSocket to receive a boost.</p><div className="mt-5 rounded-xl bg-slate-950 p-4"><div className="eyebrow">YOUR PRIVATE DEMO ID</div><div className="mt-1 font-mono text-sm text-slate-300">{attendeeId}</div></div></div>}
      <div className="mt-6 rounded-xl border border-slate-800 px-4 py-3 text-xs leading-5 text-slate-500">Every suggestion is optional. Your screen stays private, and this demo uses an anonymous attendee ID.</div>
    </section>
  </main>;
}
