"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { recordVerifiedVisit, usePromotions, type Promotion } from "@/lib/promotions";

type AgeBand = "<16" | "16-17" | "18+";
// What the server sends to a phone (server/README.md, "Telefonul"): reward, place and time only (rule 5).
type Offer = { id: string; type: string; to_zone: string; to_zone_name: string; reward: { label: string; value_lei: number };
  expires_t: number; expires_clock: string; text: string; accepted?: boolean };
type ServerMessage =
  | { type: "hello"; offers: Offer[] }
  | { type: "boost"; boost: Offer }
  | { type: "boost_end"; boost_id: string; text: string };
// One card on screen: an offer from the server, or a promotion saved by /sponsor in this browser.
type Shown = { id: string; label: string; place: string; until: string; source: "server" | "local" };
type Joined = { age_band: AgeBand; opt_in: boolean };
type Phase = "new" | "accepted" | "declined" | "claimed";

const ID_KEY = "move-attendee-id";
const JOIN_KEY = "move-attendee-join";
// Server refusals from POST /api/event, in neutral words (rule 5).
const REFUSED: Record<string, string> = {
  ended: "This offer has ended.",
  full: "All rewards for this offer have been claimed.",
  not_verified: "We could not confirm the visit yet. Try again in a moment, at the stand.",
  not_accepted: "Tap “Sounds good” first.",
  not_offered: "This offer is not available on this phone.",
};

function makeId() {
  let id = localStorage.getItem(ID_KEY);
  if (!id) { id = `a_${Math.random().toString(36).slice(2, 8)}`; localStorage.setItem(ID_KEY, id); }
  return id;
}
function claimCode() { return Math.floor(100000 + Math.random() * 900000).toString(); }

/** Where the server is. Served by the server itself (:8000, or the quick tunnel's https URL), the page
 * talks back to its own origin, so one static build works on the laptop and through any tunnel URL.
 * Only `next dev` on :3000 has no server behind it: there NEXT_PUBLIC_WS_URL is used. */
function serverBase() {
  const { protocol, host, origin, port } = window.location;
  if (port !== "3000") return { http: origin, ws: `${protocol === "https:" ? "wss:" : "ws:"}//${host}` };
  const ws = (process.env.NEXT_PUBLIC_WS_URL || "ws://127.0.0.1:8000").replace(/\/$/, "");
  return { http: ws.replace(/^ws/, "http"), ws };
}

const fromOffer = (offer: Offer): Shown =>
  ({ id: offer.id, label: offer.reward.label, place: offer.to_zone_name, until: offer.expires_clock, source: "server" });
const fromPromotion = (promotion: Promotion): Shown => ({
  id: promotion.id, label: promotion.reward.label, place: promotion.to_zone.replaceAll("_", " "), source: "local",
  until: new Date((promotion.expires_t || 0) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
});

export default function AttendeePage() {
  const [attendeeId, setAttendeeId] = useState("");
  const [joined, setJoined] = useState<Joined | null>(null);
  const [ageChoice, setAgeChoice] = useState<AgeBand | "">("");
  const [connected, setConnected] = useState(false);
  const [boost, setBoost] = useState<Shown | null>(null);
  const [phase, setPhase] = useState<Phase>("new");
  const [status, setStatus] = useState("");
  const [note, setNote] = useState("");
  const [soundReady, setSoundReady] = useState(false);
  const [wakeReady, setWakeReady] = useState(false);
  const [flash, setFlash] = useState(false);
  const [code, setCode] = useState("------");
  const soundRef = useRef(false);
  const boostRef = useRef<Shown | null>(null);
  const previousTitle = useRef("MOVE, PLEASE!");
  const promotions = usePromotions();
  const ageBand = joined?.age_band ?? (ageChoice || "18+");
  const visiblePromotions = !joined || ageBand === "<16" ? [] : promotions.filter((promotion) => promotion.status === "active" &&
    (ageBand === "18+" || (!promotion.contains_alcohol && !promotion.reward.alcohol && promotion.min_age < 18)));

  const show = useCallback((next: Shown | null, nextPhase: Phase = "new") => {
    boostRef.current = next; setBoost(next); setPhase(nextPhase); setStatus("");
  }, []);

  useEffect(() => {
    setAttendeeId(makeId());
    try { const saved = JSON.parse(localStorage.getItem(JOIN_KEY) || "null") as Joined | null; if (saved?.age_band) setJoined(saved); } catch { /* start over */ }
  }, []);
  useEffect(() => { soundRef.current = soundReady; }, [soundReady]);

  const ring = useCallback(() => {
    setFlash(true); window.setTimeout(() => setFlash(false), 700);
    document.title = "New festival bonus · MOVE, PLEASE!";
    window.setTimeout(() => { document.title = previousTitle.current; }, 5000);
    if (!soundRef.current) return; // iOS: sound only after a first tap on the page
    try { const AudioContextClass = window.AudioContext || (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext; if (AudioContextClass) { const ctx = new AudioContextClass(); const oscillator = ctx.createOscillator(); const gain = ctx.createGain(); oscillator.frequency.value = 660; gain.gain.value = .12; oscillator.connect(gain); gain.connect(ctx.destination); oscillator.start(); oscillator.stop(ctx.currentTime + .16); oscillator.onended = () => void ctx.close(); } } catch { /* audio is optional */ }
  }, []);

  // Join, then listen. Every (re)connect joins again first: join is idempotent on the server, and after
  // a server restart the socket would be refused until the attendee is known again.
  const joinKey = joined ? `${joined.age_band}|${joined.opt_in}` : "";
  useEffect(() => {
    if (!attendeeId || !joined) return;
    let active = true;
    let socket: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout>;
    const zone = new URLSearchParams(window.location.search).get("zone"); // from the QR, if it names a zone
    const join = async (zoneId: string | null): Promise<Response> => fetch(`${serverBase().http}/api/join`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ attendee_id: attendeeId, age_band: joined.age_band, opt_in: joined.opt_in, zone_id: zoneId }),
    });
    const connect = async () => {
      if (!active) return;
      try {
        let response = await join(zone);
        if (response.status === 422 && zone) response = await join(null); // a QR with an unknown zone
        if (!response.ok) throw new Error(`join ${response.status}`);
        const result = await response.json() as { age_band: AgeBand; opt_in: boolean };
        if (result.age_band !== joined.age_band) { // the server keeps the band of the first join (rule 4)
          const fixed = { age_band: result.age_band, opt_in: result.opt_in };
          localStorage.setItem(JOIN_KEY, JSON.stringify(fixed)); setJoined(fixed); return;
        }
      } catch { if (active) retry = setTimeout(connect, 1600); return; }
      if (!active) return;
      const ws = new WebSocket(`${serverBase().ws}/ws/attendee/${encodeURIComponent(attendeeId)}`);
      socket = ws;
      ws.onopen = () => setConnected(true);
      ws.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data) as ServerMessage;
          if (message.type === "hello") { // offers still open, e.g. after a reload
            const open = message.offers[message.offers.length - 1];
            if (open) show(fromOffer(open), open.accepted ? "accepted" : "new");
          } else if (message.type === "boost") {
            show(fromOffer(message.boost)); setNote(""); ring();
          } else if (message.type === "boost_end" && boostRef.current?.source === "server" && boostRef.current.id === message.boost_id) {
            show(null); setNote(message.text);
          }
        } catch { /* ignore malformed frames */ }
      };
      ws.onclose = () => { setConnected(false); if (active) retry = setTimeout(connect, 1600); };
      ws.onerror = () => ws.close();
    };
    void connect();
    return () => { active = false; clearTimeout(retry); socket?.close(); };
    // joinKey stands for `joined`: reconnect only when the age band or the opt-in changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attendeeId, joinKey, ring, show]);

  useEffect(() => {
    if (phase !== "accepted") return;
    setCode(claimCode());
    const timer = window.setInterval(() => setCode(claimCode()), 30000);
    return () => window.clearInterval(timer);
  }, [phase, boost?.id]);

  const start = (optIn: boolean) => {
    if (!ageChoice) return;
    const next = { age_band: ageChoice, opt_in: optIn };
    localStorage.setItem(JOIN_KEY, JSON.stringify(next)); setJoined(next);
  };
  const toggleOffers = () => {
    if (!joined) return;
    const next = { ...joined, opt_in: !joined.opt_in };
    localStorage.setItem(JOIN_KEY, JSON.stringify(next)); setJoined(next);
  };

  const enablePhone = useCallback(async () => {
    setSoundReady(true);
    try { const AudioContextClass = window.AudioContext || (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext; if (AudioContextClass) { const ctx = new AudioContextClass(); await ctx.resume(); await ctx.close(); } } catch { /* Safari may block audio until a later gesture */ }
    try { const requestWakeLock = (navigator as Navigator & { wakeLock?: { request: (type: "screen") => Promise<{ release: () => Promise<void> }> } }).wakeLock; if (requestWakeLock) { await requestWakeLock.request("screen"); setWakeReady(true); } } catch { setWakeReady(false); }
  }, []);

  const sendDecision = async (choice: "accept" | "decline" | "claim") => {
    if (!boost) return;
    const done: Phase = choice === "accept" ? "accepted" : choice === "decline" ? "declined" : "claimed";
    if (boost.source === "local") { // a /sponsor promotion of this browser: no server behind it
      if (choice === "claim") recordVerifiedVisit(boost.id);
      setPhase(done); return;
    }
    try {
      const response = await fetch(`${serverBase().http}/api/event`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ attendee_id: attendeeId, type: choice, boost_id: boost.id, ...(choice === "claim" ? { code } : {}) }),
      });
      const result = await response.json() as { ok?: boolean; reason?: string };
      if (result.ok) { setPhase(done); setStatus(""); } else setStatus(REFUSED[result.reason ?? ""] ?? "Something went wrong. Try again.");
    } catch { setStatus("No connection right now. Try again in a moment."); }
  };

  return <main onClick={enablePhone} className={`min-h-[100svh] bg-[#090b10] px-5 pb-10 pt-5 text-white ${flash ? "phone-flash" : ""}`}>
    <header className="mx-auto flex max-w-md items-center justify-between"><a href="/p/" className="flex items-center gap-2"><span className="grid h-9 w-9 place-items-center rounded-xl bg-emerald-300 font-black text-slate-950">↗</span><span className="text-xs font-bold tracking-[.12em]">MOVE, PLEASE!</span></a><span className="flex items-center gap-2 text-[10px] text-slate-400"><i className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-400" : "bg-amber-400"}`} />{connected ? "CONNECTED" : joined ? "CONNECTING" : "NOT STARTED"}</span></header>
    <section className="mx-auto mt-10 max-w-md">
      <div className="eyebrow">YOUR FESTIVAL COMPANION</div><h1 className="mt-2 text-3xl font-semibold tracking-tight">A little more room<br />for your next stop.</h1><p className="mt-3 text-sm leading-6 text-slate-400">Optional nearby picks arrive here. You choose what works for you.</p>
      {!joined ? <div className="panel mt-6 p-5">
        <label className="block text-xs text-slate-400">Your age band<select value={ageChoice} onChange={(event) => setAgeChoice(event.target.value as AgeBand | "")} className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white"><option value="">Choose…</option><option value="&lt;16">&lt;16</option><option value="16-17">16-17</option><option value="18+">18+</option></select></label>
        <p className="mt-4 text-sm leading-6 text-slate-300">Would you like optional offers on this page tonight? At most 3, at least 30 minutes apart.</p>
        <div className="mt-4 grid grid-cols-2 gap-3"><button disabled={!ageChoice} onClick={(e) => { e.stopPropagation(); start(false); }} className="rounded-xl border border-slate-700 py-3 text-sm font-medium text-slate-300 disabled:opacity-40">No thanks</button><button disabled={!ageChoice} onClick={(e) => { e.stopPropagation(); start(true); }} className="rounded-xl bg-emerald-300 py-3 text-sm font-semibold text-slate-950 disabled:opacity-40">Yes, send offers</button></div>
      </div> : <div className="mt-5 flex items-center justify-between rounded-xl border border-slate-800 px-4 py-3 text-xs text-slate-400"><span>Age band {joined.age_band} · offers {joined.opt_in ? "on" : "off"}</span><button onClick={(e) => { e.stopPropagation(); toggleOffers(); }} className="rounded-full border border-slate-700 px-3 py-1 text-slate-300">{joined.opt_in ? "Turn off" : "Turn on"}</button></div>}
      {joined && (ageBand === "<16" ? <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-400">Promotional notifications are unavailable for this age band.</div> : visiblePromotions.length > 0 && <div className="mt-4 space-y-2"><div className="eyebrow">ACTIVE PROMOTIONS</div>{visiblePromotions.map((promotion) => <button key={promotion.id} onClick={(event) => { event.stopPropagation(); show(fromPromotion(promotion)); }} className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-700 bg-slate-950/60 p-3 text-left"><span><b className="block text-sm">{promotion.reward.label}</b><small className="mt-1 block text-slate-500">{promotion.sponsor_name} · {promotion.category.replaceAll("_", " ")}</small></span><span className="text-[10px] text-emerald-300">VIEW</span></button>)}</div>)}
      {!soundReady && <button onClick={(event) => { event.stopPropagation(); void enablePhone(); }} className="mt-5 rounded-full border border-slate-700 px-4 py-2 text-xs text-slate-300">Tap to enable sound & screen stay-on</button>}
      {soundReady && <div className="mt-4 flex gap-2 text-[10px] text-slate-500"><span>Sound ready</span><span>·</span><span>{wakeReady ? "Screen stay-on enabled" : "Keep this page open for updates"}</span></div>}
      {boost ? <article className="panel mt-8 overflow-hidden"><div className="h-1 bg-emerald-300"/><div className="p-5"><div className="flex items-center justify-between"><span className="eyebrow text-emerald-300">OPTIONAL FESTIVAL BONUS</span><span className="rounded-full bg-slate-800 px-2.5 py-1 text-[10px] text-slate-300">Until {boost.until}</span></div><h2 className="mt-4 text-2xl font-semibold">{boost.label}</h2><p className="mt-2 text-sm text-slate-400">A quick stop at <b className="text-slate-200">{boost.place}</b>.</p>
        <div className="mt-5 rounded-2xl border border-slate-700 bg-[#0b0e14] p-4 text-center"><div className="eyebrow">ROTATING CLAIM CODE · 30 SEC</div><div className="metric mt-2 text-4xl font-bold tracking-[.2em] text-emerald-300">{phase === "accepted" ? code : "------"}</div><div className="mt-2 text-[10px] text-slate-500">Show at the partner stand after your visit</div></div>
        {phase === "new" && <div className="mt-5 grid grid-cols-2 gap-3"><button onClick={(e) => { e.stopPropagation(); void sendDecision("decline"); }} className="rounded-xl border border-slate-700 py-3 text-sm font-medium text-slate-300">Not now</button><button onClick={(e) => { e.stopPropagation(); void sendDecision("accept"); }} className="rounded-xl bg-emerald-300 py-3 text-sm font-semibold text-slate-950">Sounds good</button></div>}
        {phase === "accepted" && <div className="mt-5 rounded-xl bg-slate-800/70 p-4 text-center text-sm text-slate-200">Added to your evening<button onClick={(e) => { e.stopPropagation(); void sendDecision("claim"); }} className="mt-3 block w-full rounded-xl bg-emerald-300 py-3 font-semibold text-slate-950">Confirm visit</button></div>}
        {phase === "declined" && <div className="mt-5 rounded-xl bg-slate-800/70 p-4 text-center text-sm text-slate-200">No problem — enjoy the festival</div>}
        {phase === "claimed" && <div className="mt-5 rounded-xl bg-slate-800/70 p-4 text-center text-sm text-slate-200">Visit recorded. Enjoy your bonus!</div>}
        {status && <div role="status" className="mt-3 text-center text-xs text-amber-200">{status}</div>}
      </div></article> : <div className="panel mt-8 p-6"><div className="grid h-12 w-12 place-items-center rounded-2xl bg-slate-800 text-xl">✧</div><h2 className="mt-4 text-lg font-semibold">{joined ? "You’re all set" : "Almost there"}</h2><p className="mt-2 text-sm leading-6 text-slate-400">{note || (joined ? "When there’s an optional bonus nearby, it will appear here. Keep this page open." : "Choose your age band and whether you’d like offers.")}</p><div className="mt-5 rounded-xl bg-slate-950 p-4"><div className="eyebrow">YOUR PRIVATE DEMO ID</div><div className="mt-1 font-mono text-sm text-slate-300">{attendeeId || "…"}</div></div></div>}
      <div className="mt-6 rounded-xl border border-slate-800 px-4 py-3 text-xs leading-5 text-slate-500">Every suggestion is optional. Your screen stays private, and this demo uses an anonymous attendee ID.</div>
    </section>
  </main>;
}
