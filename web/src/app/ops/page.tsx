"use client";
import { useEffect, useRef, useState } from "react";
import { useDashboard } from "@/components/use-dashboard";
import { zoneMeta, type State, type Zone } from "@/lib/mock";
import { usePromotions } from "@/lib/promotions";
import { serverBase } from "@/lib/server";

const tierStyle = {
  normal: { color: "#79e5b3", label: "Normal", icon: "●" },
  advisory: { color: "#f4c95d", label: "Advisory", icon: "▲" },
  warning: { color: "#ff9866", label: "Warning", icon: "◆" },
  critical: { color: "#ff657a", label: "Critical", icon: "✦" },
};
// Zone color on the map = how full the zone is: load now = people / planned capacity. Every zone
// in saturday.json is planned at 2 people/m2, so 150% is 3 people/m2, the density where the risk
// tiers start (advisory, vision/tiers.py). The risk level itself (density, z-score, camera) is a
// separate label: a zone can be at 108% and still "normal", or at 45% and "warning" (the camera).
const loadBands = [
  { color: "#79e5b3", label: "< 70%" },
  { color: "#f4c95d", label: "70–100%" },
  { color: "#ff9866", label: "100–150%" },
  { color: "#ff657a", label: "≥ 150% (3/m²)" },
];
// By the % shown (rounded), so a zone shown at "70%" is never green.
const loadColor = (load: number) => {
  const shown = Math.round(load * 100);
  return loadBands[shown >= 150 ? 3 : shown >= 100 ? 2 : shown >= 70 ? 1 : 0].color;
};
const fmt = (n: number) => new Intl.NumberFormat("en-US").format(n);
const pct = (load: number) => `${Math.round(load * 100)}%`;
// 15-minute forecast from the engine (sim/forecast.py: EWMA + trend); absent on old servers
const ahead = (zone: { load_15m?: number }) => zone.load_15m == null ? null : `in 15 min: ${pct(zone.load_15m)}`;

// Scenario buttons for the presenter, only on the laptop that runs the server. The server answers
// GET /api/control only to requests that do not come through the tunnel (403 there, as for the
// POST), so through the tunnel the buttons never show, and the actions would be refused anyway.
function ScenarioControls() {
  const [local, setLocal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    fetch(`${serverBase().http}/api/control`).then((r) => (r.ok ? r.json() : null))
      .then((body) => setLocal(Boolean(body?.local))).catch(() => setLocal(false));
  }, []);
  if (!local) return null;
  const send = async (action: "reset" | "test_boost") => {
    if (action === "reset" && !window.confirm("Reset: seara reia de la 18:00, iar ofertele si limitele telefoanelor pornesc de la zero. Continui?")) return;
    setBusy(true);
    try {
      const r = await fetch(`${serverBase().http}/api/control`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action }),
      });
      const body = await r.json();
      if (!r.ok) setNote(`Refuzat de server (${r.status})`);
      else if (action === "reset") setNote(`Seara reia de la ${body.clock}`);
      else if (!body.ok) setNote(body.reason === "target_blocked" ? "Food Court e in warning: oferta de test nu pleaca (regula 1)" : `Oferta nu a plecat: ${body.reason}`);
      else setNote(`Oferta ${body.boost_id} trimisa: ${body.waiting_phones} ${body.waiting_phones === 1 ? "telefon o primeste" : "telefoane o primesc"} acum`);
    } catch {
      setNote("Serverul nu raspunde");
    }
    setBusy(false);
  };
  const button = "rounded-full border px-3 py-2 text-xs font-medium disabled:opacity-50";
  return <div aria-label="Scenario controls" className="flex flex-col items-end gap-1">
    <div className="flex items-center gap-2">
      <span className="text-[10px] uppercase tracking-wider text-slate-500" title="Visible only on the laptop that runs the server">Scenario · local</span>
      <button type="button" disabled={busy} onClick={() => send("test_boost")} className={`${button} border-emerald-700 bg-emerald-950/40 text-emerald-200 hover:bg-emerald-900/50`}>Trimite oferta de test</button>
      <button type="button" disabled={busy} onClick={() => send("reset")} className={`${button} border-slate-600 text-slate-200 hover:bg-slate-800`}>Reset</button>
    </div>
    {note && <div role="status" className="text-[11px] text-slate-400">{note}</div>}
  </div>;
}

// Details of one zone, from the State only (engine numbers, nothing computed here but formatting).
function ZoneDetails({ zone, state, onClose }: { zone: Zone; state: State; onClose: () => void }) {
  const meta = zoneMeta[zone.id];
  const status = tierStyle[zone.tier];
  // Active boosts, summed per destination (leaving) or per source (arriving): one line per zone.
  const sum = (boosts: State["boosts"], key: (b: State["boosts"][number]) => string) => {
    const lines = new Map<string, { offers: number; targets: number; claimed: number }>();
    for (const b of boosts) {
      const line = lines.get(key(b)) ?? { offers: 0, targets: 0, claimed: 0 };
      lines.set(key(b), { offers: line.offers + 1, targets: line.targets + b.targets, claimed: line.claimed + b.claimed });
    }
    return Array.from(lines.entries());
  };
  const out = sum(state.boosts.filter((b) => b.from_zones.includes(zone.id)), (b) => b.to_zone);
  const into = sum(state.boosts.filter((b) => b.to_zone === zone.id), (b) => b.from_zones.join(","));
  const alerts = state.alerts.filter((a) => a.zone_id === zone.id);
  const name = (id: string) => zoneMeta[id]?.name ?? id;
  // The balancer's thresholds (sim/run.py): source over 85% now, destination under 50%, and never a
  // zone in warning or critical (rule 1). The 15-minute forecast is shown for the team only.
  const blocked = zone.tier === "warning" || zone.tier === "critical";
  const role = blocked ? "Closed to offers: tier warning or above (rule 1)"
    : zone.load > 0.85 ? "Source: over 85% now"
    : zone.load < 0.5 ? "Possible destination: under 50%" : "Neither source nor destination";
  const trend = zone.trend * 100; // load points per minute
  const facts: [string, string][] = [
    ["People", fmt(zone.count)],
    ["Density", `${zone.density.toFixed(2)} /m²`],
    ["Load now", pct(zone.load)],
    ["In 15 min", zone.load_15m == null ? "–" : pct(zone.load_15m)],
    ["Trend", `${trend >= 0 ? "+" : "−"}${Math.abs(trend).toFixed(1)} pts/min`],
  ];
  if (meta?.type === "bar" || meta?.type === "food") facts.push(["Queue wait", `${Math.round(zone.wait_s / 60)} min`]);
  if (zone.pressure > 0) facts.push(["Pressure", zone.pressure.toFixed(4)]);
  const box = useRef<HTMLElement>(null);
  // On narrow screens the panel is under the map: bring it into view when another zone is picked.
  useEffect(() => { box.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [zone.id]);
  return <section ref={box} aria-label={`${name(zone.id)} details`} aria-live="polite" className="panel border p-5" style={{ borderColor: status.color }}>
    <div className="flex items-start justify-between gap-3">
      <div><div className="eyebrow">ZONE DETAILS · {meta?.type ?? "zone"}</div><h3 className="mt-1 text-lg font-semibold">{name(zone.id)}</h3>
        <div className="mt-1 text-xs" style={{ color: status.color }}>{status.icon} {status.label} · {role}</div></div>
      <button type="button" onClick={onClose} className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800">Close</button>
    </div>
    <dl className="mt-4 grid grid-cols-3 gap-3">{facts.map(([label, value]) => <div key={label}><dt className="text-[10px] uppercase tracking-wider text-slate-500">{label}</dt><dd className="mt-1 text-sm font-semibold tabular-nums">{value}</dd></div>)}</dl>
    <div className="mt-4 grid gap-3 border-t border-slate-800 pt-4 text-xs text-slate-400">
      <div><div className="text-[10px] uppercase tracking-wider text-slate-500">Offers leaving</div>{out.length ? out.map(([to, l]) => <div key={to} className="mt-1">→ {name(to)} · {l.offers} {l.offers === 1 ? "boost" : "boosts"} · {fmt(l.targets)} targeted · {fmt(l.claimed)} came</div>) : <div className="mt-1">None now</div>}</div>
      <div><div className="text-[10px] uppercase tracking-wider text-slate-500">Offers arriving</div>{into.length ? into.map(([from, l]) => <div key={from} className="mt-1">from {from.split(",").map(name).join(", ")} · {l.offers} {l.offers === 1 ? "boost" : "boosts"} · {fmt(l.targets)} targeted · {fmt(l.claimed)} came</div>) : <div className="mt-1">None now</div>}</div>
      <div><div className="text-[10px] uppercase tracking-wider text-slate-500">Alerts</div>{alerts.length ? alerts.map((a) => <div key={a.id} className="mt-1" style={{ color: tierStyle[a.tier as Zone["tier"]]?.color }}>{a.tier} · {a.reason}{a.needs_ack ? " · needs ack" : ""}</div>) : <div className="mt-1">None</div>}</div>
    </div>
  </section>;
}

export default function OpsPage() {
  const { state, connected } = useDashboard();
  const [selected, setSelected] = useState<string | null>(null);
  const toggle = (id: string) => setSelected((current) => current === id ? null : id);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") setSelected(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const selectedZone = state.zones.find((zone) => zone.id === selected);
  const promotions = usePromotions().filter((promotion) => promotion.status === "active");
  const polygons = Object.entries(zoneMeta);
  return <main className="min-h-screen px-5 py-6 md:px-10 md:py-8">
    <header className="mx-auto flex max-w-[1480px] items-center justify-between">
      <a href="/ops" className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-300 text-xl font-black text-slate-950">↗</span><span><b className="block text-sm tracking-[.13em]">MOVE, PLEASE!</b><small className="text-xs text-slate-500">FESTIVAL OPERATIONS</small></span></a>
      <nav className="flex items-center gap-2 text-xs"><a className="rounded-full bg-slate-700/60 px-4 py-2 text-white" href="/ops">Operations</a><a className="rounded-full px-4 py-2 text-slate-400 hover:bg-slate-800" href="/sponsor">Sponsors</a><a className="rounded-full px-4 py-2 text-slate-400 hover:bg-slate-800" href="/p">Attendee</a></nav>
    </header>
    <section className="mx-auto mt-8 max-w-[1480px]">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4"><div><div className="eyebrow">SATURDAY · LIVE CROWD MAP</div><h1 className="mt-2 text-3xl font-semibold tracking-tight md:text-4xl">Good evening, operations.</h1><p className="mt-2 text-sm text-slate-400">Seed {state.seed} · {state.clock} · simulation running at {state.speed}×</p></div><div className="flex flex-col items-end gap-2"><ScenarioControls /><div className="flex items-center gap-2 rounded-full border border-slate-700 px-3 py-2 text-xs"><span className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-400" : "bg-amber-400"}`} />{connected ? "Live · WebSocket" : "Mock state · awaiting WebSocket"}</div></div></div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.65fr)_minmax(350px,.8fr)]">
        <section className="panel overflow-hidden p-4 md:p-6"><div className="flex items-center justify-between"><div><div className="eyebrow">ZONE LOAD · {state.zones.length} ZONES</div><p className="mt-1 text-xs text-slate-400">Tap a zone to see its details</p></div><span className="rounded-full border border-slate-700 px-3 py-1 text-[10px] text-slate-400">MAP VIEW</span></div>
          <div className="mt-4 overflow-x-auto"><svg viewBox="0 0 500 430" role="img" aria-label="Festival map: zone color = how full the zone is, label = risk level" className="min-w-[530px] w-full rounded-xl bg-[#0b0e14]">
            <path d="M18 178 H482 M25 307 H470 M265 16 V412" stroke="#252b38" strokeDasharray="5 8" strokeWidth="2" />
            {polygons.map(([id, meta]) => {
              const zone = state.zones.find((item) => item.id === id); if (!zone) return null;
              const status = tierStyle[zone.tier]; const color = loadColor(zone.load);
              const points = meta.polygon.map(([x, y]) => `${x},${y}`).join(" ");
              const tierText = `${status.icon} ${status.label.toUpperCase()}`; const pillW = tierText.length * 5.4 + 14;
              const cx = meta.polygon.reduce((s, p) => s + p[0], 0) / meta.polygon.length;
              const cy = meta.polygon.reduce((s, p) => s + p[1], 0) / meta.polygon.length;
              const pillY = Math.max(cy - 33, Math.min(...meta.polygon.map(([, y]) => y)) + 5); // inside short zones too
              const isSelected = id === selected;
              return <g key={id} role="button" tabIndex={0} aria-pressed={isSelected} aria-label={`${meta.name}: details`} className="cursor-pointer outline-none"
                onClick={() => toggle(id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggle(id); } }}>
                <polygon points={points} fill={color} fillOpacity={.13 + Math.min(zone.load, 1) * .2 + (isSelected ? .12 : 0)} stroke={isSelected ? "#ffffff" : color} strokeWidth={isSelected ? 3 : 2} />
                <g aria-label={`tier ${status.label}`}>
                  <rect x={cx - pillW / 2} y={pillY} width={pillW} height={15} rx={7.5} fill="#0b0e14" fillOpacity={.85} stroke={status.color} strokeOpacity={zone.tier === "normal" ? .45 : 1} />
                  <text x={cx} y={pillY + 10.5} textAnchor="middle" fill={status.color} fillOpacity={zone.tier === "normal" ? .75 : 1} fontSize="8.5" fontWeight="600" letterSpacing=".5">{tierText}</text>
                </g>
                <text x={cx} y={cy + 1} textAnchor="middle" fill="#f3f5f8" fontSize="11" fontWeight="600">{meta.type === "stage" ? "♫" : meta.type === "food" ? "✣" : meta.type === "bar" ? "◒" : meta.type === "sponsor" ? "✧" : "☼"} {meta.name}</text>
                <text x={cx} y={cy + 17} textAnchor="middle" fill={color} fontSize="10">{pct(zone.load)} · {zone.density.toFixed(2)}/m²</text>
                {ahead(zone) && <text x={cx} y={cy + 31} textAnchor="middle" fill="#9aa6b8" fontSize="9">{ahead(zone)}</text>}
              </g>;
            })}
            <text x="24" y="414" fill="#657084" fontSize="9">N ↑ · Festival grounds · illustrative layout</text>
          </svg></div>
          <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-slate-300">
            <div className="flex flex-wrap items-center gap-3"><span className="text-[10px] uppercase tracking-wider text-slate-500" title="People in the zone / its planned capacity, now">Color = how full the zone is</span>{loadBands.map((band) => <span key={band.label} className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: band.color }} />{band.label}</span>)}</div>
            <div className="flex flex-wrap items-center gap-3"><span className="text-[10px] uppercase tracking-wider text-slate-500" title="Alert tier: density, z-score and the cameras">Label = risk level</span>{Object.entries(tierStyle).map(([tier, item]) => <span key={tier} className="flex items-center gap-1.5"><span style={{ color: item.color }}>{item.icon}</span>{item.label}</span>)}</div>
          </div>
        </section>
        <aside className="flex flex-col gap-5">{selectedZone && <ZoneDetails zone={selectedZone} state={state} onClose={() => setSelected(null)} />}<div className="panel p-5"><div className="eyebrow">THE EVENING · BALANCER IMPACT</div><h2 className="mt-1 text-lg font-semibold">Same crowd. Smarter flow.</h2><p className="mt-1 text-xs text-slate-500">Paired scenario · seed {state.seed}</p>
          <div className="mt-5 grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-700/80 bg-slate-950/40 p-4"><div className="eyebrow">WITHOUT</div><div className="metric mt-3 text-3xl font-semibold">{state.metrics.peak_density_without == null ? "–" : state.metrics.peak_density_without.toFixed(2)}</div><div className="text-xs text-slate-400" title="Highest zone average so far: people in a zone / its area">peak people / m²</div><div className="mt-4 text-xs text-slate-500">Moved <b className="text-slate-300">0</b></div></div>
            <div className="rounded-xl border border-emerald-900 bg-emerald-950/25 p-4"><div className="eyebrow text-emerald-300">WITH BALANCER</div><div className="metric mt-3 text-3xl font-semibold text-emerald-300">{state.metrics.peak_density.toFixed(2)}</div><div className="text-xs text-slate-400" title="Highest zone average so far: people in a zone / its area">peak people / m²</div><div className="mt-4 text-xs text-slate-500">Moved <b className="text-slate-200">{fmt(state.metrics.moved_total)}</b></div></div>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-800 pt-4"><div><div className="eyebrow">Vizite (simulate)</div><div className="mt-1 text-xl font-semibold">{fmt(state.metrics.sponsor_visits)}</div></div><div><div className="eyebrow">REWARD SPEND</div><div className="mt-1 text-xl font-semibold">{fmt(state.metrics.reward_cost_lei)} lei</div></div></div>
        </div>
        {promotions.length > 0 && <div className="panel p-5"><div className="eyebrow">ACTIVE BOOSTS</div><div className="mt-3 space-y-3">{promotions.map((promotion) => <div key={promotion.id} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3"><div className="flex items-center justify-between gap-2"><div className="text-sm font-semibold">{promotion.reward.label}</div><span className="rounded-full bg-emerald-950 px-2 py-1 text-[9px] text-emerald-300">ACTIVE</span></div><div className="mt-1 text-xs text-slate-400">{promotion.sponsor_name} → {zoneMeta[promotion.to_zone]?.name ?? promotion.to_zone}</div><div className="mt-2 text-[10px] text-slate-500">{promotion.from_zones.map((id) => zoneMeta[id]?.name ?? id).join(", ")} · {Math.round(promotion.target_fraction * 100)}% target{promotion.min_age === 18 ? " · 18+ ONLY" : ""}</div></div>)}</div></div>}
        <div className="panel p-5"><div className="flex items-center justify-between"><div className="eyebrow">ZONE SNAPSHOT</div><span className="text-[10px] text-slate-500">updates at 2 Hz</span></div><div className="mt-3 divide-y divide-slate-800">{state.zones.map((zone) => { const status = tierStyle[zone.tier]; const name = zoneMeta[zone.id]?.name ?? zone.id; return <button type="button" key={zone.id} onClick={() => toggle(zone.id)} aria-pressed={zone.id === selected} className={`flex w-full items-center justify-between py-3 text-left hover:bg-slate-800/40 ${zone.id === selected ? "bg-slate-800/50" : ""}`}><div><div className="text-sm font-medium">{name}</div><div className="mt-1 text-xs text-slate-500">{fmt(zone.count)} people · wait {Math.round(zone.wait_s / 60)}m</div></div><div className="text-right"><div className="text-sm font-semibold tabular-nums" style={{ color: loadColor(zone.load) }}>{pct(zone.load)}</div>{ahead(zone) && <div className="text-[10px] tabular-nums text-slate-500">{ahead(zone)}</div>}<div className="mt-1 text-[10px]" style={{ color: status.color }}>{status.icon} {status.label}</div></div></button>; })}</div></div>
        </aside>
      </div>
      <footer className="mx-auto mt-6 flex max-w-[1480px] justify-between text-[10px] text-slate-600"><span>Fictional demo data · Safety tiers from engine</span><span>MOVE, PLEASE! · seed {state.seed}</span></footer>
    </section>
  </main>;
}
