"use client";
import { useDashboard } from "@/components/use-dashboard";
import { zoneMeta } from "@/lib/mock";
import { usePromotions } from "@/lib/promotions";

const tierStyle = {
  normal: { color: "#79e5b3", label: "Normal", icon: "●" },
  advisory: { color: "#f4c95d", label: "Advisory", icon: "▲" },
  warning: { color: "#ff9866", label: "Warning", icon: "◆" },
  critical: { color: "#ff657a", label: "Critical", icon: "✦" },
};
const fmt = (n: number) => new Intl.NumberFormat("en-US").format(n);
const pct = (load: number) => `${Math.round(load * 100)}%`;
// 15-minute forecast from the engine (sim/forecast.py: EWMA + trend); absent on old servers
const ahead = (zone: { load_15m?: number }) => zone.load_15m == null ? null : `in 15 min: ${pct(zone.load_15m)}`;

export default function OpsPage() {
  const { state, connected } = useDashboard();
  const promotions = usePromotions().filter((promotion) => promotion.status === "active");
  const polygons = Object.entries(zoneMeta);
  return <main className="min-h-screen px-5 py-6 md:px-10 md:py-8">
    <header className="mx-auto flex max-w-[1480px] items-center justify-between">
      <a href="/ops" className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-300 text-xl font-black text-slate-950">↗</span><span><b className="block text-sm tracking-[.13em]">MOVE, PLEASE!</b><small className="text-xs text-slate-500">FESTIVAL OPERATIONS</small></span></a>
      <nav className="flex items-center gap-2 text-xs"><a className="rounded-full bg-slate-700/60 px-4 py-2 text-white" href="/ops">Operations</a><a className="rounded-full px-4 py-2 text-slate-400 hover:bg-slate-800" href="/sponsor">Sponsors</a><a className="rounded-full px-4 py-2 text-slate-400 hover:bg-slate-800" href="/p">Attendee</a></nav>
    </header>
    <section className="mx-auto mt-8 max-w-[1480px]">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4"><div><div className="eyebrow">SATURDAY · LIVE CROWD MAP</div><h1 className="mt-2 text-3xl font-semibold tracking-tight md:text-4xl">Good evening, operations.</h1><p className="mt-2 text-sm text-slate-400">Seed {state.seed} · {state.clock} · simulation running at {state.speed}×</p></div><div className="flex items-center gap-2 rounded-full border border-slate-700 px-3 py-2 text-xs"><span className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-400" : "bg-amber-400"}`} />{connected ? "Live · WebSocket" : "Mock state · awaiting WebSocket"}</div></div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.65fr)_minmax(350px,.8fr)]">
        <section className="panel overflow-hidden p-4 md:p-6"><div className="flex items-center justify-between"><div><div className="eyebrow">ZONE LOAD · {state.zones.length} ZONES</div><p className="mt-1 text-xs text-slate-400">Tap a zone to inspect its current reading</p></div><span className="rounded-full border border-slate-700 px-3 py-1 text-[10px] text-slate-400">MAP VIEW</span></div>
          <div className="mt-4 overflow-x-auto"><svg viewBox="0 0 500 430" role="img" aria-label="Festival map colored by zone alert tier" className="min-w-[530px] w-full rounded-xl bg-[#0b0e14]">
            <path d="M18 178 H482 M25 307 H470 M265 16 V412" stroke="#252b38" strokeDasharray="5 8" strokeWidth="2" />
            {polygons.map(([id, meta]) => {
              const zone = state.zones.find((item) => item.id === id); if (!zone) return null;
              const status = tierStyle[zone.tier]; const points = meta.polygon.map(([x, y]) => `${x},${y}`).join(" ");
              const cx = meta.polygon.reduce((s, p) => s + p[0], 0) / meta.polygon.length;
              const cy = meta.polygon.reduce((s, p) => s + p[1], 0) / meta.polygon.length;
              return <g key={id}><polygon points={points} fill={status.color} fillOpacity={.13 + Math.min(zone.load, 1) * .2} stroke={status.color} strokeWidth="2" />
                <text x={cx} y={cy - 18} textAnchor="middle" fill={status.color} fontSize="12">{meta.type === "stage" ? "♫" : meta.type === "food" ? "✣" : meta.type === "bar" ? "◒" : meta.type === "sponsor" ? "✧" : "☼"}</text>
                <text x={cx} y={cy + 1} textAnchor="middle" fill="#f3f5f8" fontSize="11" fontWeight="600">{meta.name}</text>
                <text x={cx} y={cy + 17} textAnchor="middle" fill={status.color} fontSize="10">{pct(zone.load)} · {zone.density.toFixed(2)}/m²</text>
                {ahead(zone) && <text x={cx} y={cy + 31} textAnchor="middle" fill="#9aa6b8" fontSize="9">{ahead(zone)}</text>}
              </g>;
            })}
            <text x="24" y="414" fill="#657084" fontSize="9">N ↑ · Festival grounds · illustrative layout</text>
          </svg></div>
          <div className="mt-4 flex flex-wrap gap-3">{Object.entries(tierStyle).map(([tier, item]) => <div key={tier} className="flex items-center gap-2 text-xs text-slate-300"><span style={{ color: item.color }}>{item.icon}</span>{item.label}</div>)}</div>
        </section>
        <aside className="flex flex-col gap-5"><div className="panel p-5"><div className="eyebrow">THE EVENING · BALANCER IMPACT</div><h2 className="mt-1 text-lg font-semibold">Same crowd. Smarter flow.</h2><p className="mt-1 text-xs text-slate-500">Paired scenario · seed {state.seed}</p>
          <div className="mt-5 grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-700/80 bg-slate-950/40 p-4"><div className="eyebrow">WITHOUT</div><div className="metric mt-3 text-3xl font-semibold">{state.metrics.peak_density_without == null ? "–" : state.metrics.peak_density_without.toFixed(2)}</div><div className="text-xs text-slate-400" title="Highest zone average so far: people in a zone / its area">peak people / m²</div><div className="mt-4 text-xs text-slate-500">Moved <b className="text-slate-300">0</b></div></div>
            <div className="rounded-xl border border-emerald-900 bg-emerald-950/25 p-4"><div className="eyebrow text-emerald-300">WITH BALANCER</div><div className="metric mt-3 text-3xl font-semibold text-emerald-300">{state.metrics.peak_density.toFixed(2)}</div><div className="text-xs text-slate-400" title="Highest zone average so far: people in a zone / its area">peak people / m²</div><div className="mt-4 text-xs text-slate-500">Moved <b className="text-slate-200">{fmt(state.metrics.moved_total)}</b></div></div>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-800 pt-4"><div><div className="eyebrow">Vizite (simulate)</div><div className="mt-1 text-xl font-semibold">{fmt(state.metrics.sponsor_visits)}</div></div><div><div className="eyebrow">REWARD SPEND</div><div className="mt-1 text-xl font-semibold">{fmt(state.metrics.reward_cost_lei)} lei</div></div></div>
        </div>
        {promotions.length > 0 && <div className="panel p-5"><div className="eyebrow">ACTIVE BOOSTS</div><div className="mt-3 space-y-3">{promotions.map((promotion) => <div key={promotion.id} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3"><div className="flex items-center justify-between gap-2"><div className="text-sm font-semibold">{promotion.reward.label}</div><span className="rounded-full bg-emerald-950 px-2 py-1 text-[9px] text-emerald-300">ACTIVE</span></div><div className="mt-1 text-xs text-slate-400">{promotion.sponsor_name} → {zoneMeta[promotion.to_zone]?.name ?? promotion.to_zone}</div><div className="mt-2 text-[10px] text-slate-500">{promotion.from_zones.map((id) => zoneMeta[id]?.name ?? id).join(", ")} · {Math.round(promotion.target_fraction * 100)}% target{promotion.min_age === 18 ? " · 18+ ONLY" : ""}</div></div>)}</div></div>}
        <div className="panel p-5"><div className="flex items-center justify-between"><div className="eyebrow">ZONE SNAPSHOT</div><span className="text-[10px] text-slate-500">updates at 2 Hz</span></div><div className="mt-3 divide-y divide-slate-800">{state.zones.map((zone) => { const status = tierStyle[zone.tier]; const name = zoneMeta[zone.id]?.name ?? zone.id; return <div key={zone.id} className="flex items-center justify-between py-3"><div><div className="text-sm font-medium">{name}</div><div className="mt-1 text-xs text-slate-500">{fmt(zone.count)} people · wait {Math.round(zone.wait_s / 60)}m</div></div><div className="text-right"><div className="text-sm font-semibold tabular-nums">{pct(zone.load)}</div>{ahead(zone) && <div className="text-[10px] tabular-nums text-slate-500">{ahead(zone)}</div>}<div className="mt-1 text-[10px]" style={{ color: status.color }}>{status.icon} {status.label}</div></div></div>; })}</div></div>
        </aside>
      </div>
      <footer className="mx-auto mt-6 flex max-w-[1480px] justify-between text-[10px] text-slate-600"><span>Fictional demo data · Safety tiers from engine</span><span>MOVE, PLEASE! · seed {state.seed}</span></footer>
    </section>
  </main>;
}
