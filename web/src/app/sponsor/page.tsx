"use client";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { useDashboard } from "@/components/use-dashboard";
import { zoneMeta } from "@/lib/mock";
import { deactivatePromotion, postPromotion, savePromotion, usePromotions, type Promotion, type PromotionCategory } from "@/lib/promotions";

const money = (value: number) => `€${new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value)}`;
const lei = (value: number) => `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value)} lei`;
const categories: { id: PromotionCategory; label: string }[] = [
  { id: "non_alcoholic", label: "Non-alcoholic" }, { id: "alcoholic", label: "Alcoholic" },
  { id: "food", label: "Food" }, { id: "merch", label: "Merch" }, { id: "fast_lane", label: "Fast lane" },
];

export default function SponsorPage() {
  const { state, connected } = useDashboard();
  const promotions = usePromotions();
  const [sponsorName, setSponsorName] = useState("");
  const [rewardLabel, setRewardLabel] = useState("");
  const [category, setCategory] = useState<PromotionCategory>("non_alcoholic");
  const [cost, setCost] = useState("2.5");
  const [budget, setBudget] = useState("500");
  const [sourceZones, setSourceZones] = useState<string[]>([]);
  const [targetZone, setTargetZone] = useState("");
  const [fraction, setFraction] = useState("0.10");
  const [containsAlcohol, setContainsAlcohol] = useState(false);
  const [minAge, setMinAge] = useState<16 | 18>(16);
  const [safetyError, setSafetyError] = useState("");
  const [formError, setFormError] = useState("");
  const [savedMode, setSavedMode] = useState("");
  const alcoholReward = containsAlcohol || category === "alcoholic";
  const target = state.zones.find((zone) => zone.id === targetZone);
  const targetUnsafe = !!target && (target.tier === "warning" || target.tier === "critical" || target.load > 0.70);
  const effectiveMinAge: 16 | 18 = alcoholReward ? 18 : minAge;
  const activePromotions = promotions.filter((promotion) => promotion.status === "active");
  const costPerVisit = state.metrics.sponsor_visits ? state.metrics.reward_cost_lei / state.metrics.sponsor_visits : 0;

  useEffect(() => {
    if (alcoholReward) setMinAge(18);
  }, [alcoholReward]);

  const sortedZones = useMemo(() => [...state.zones].sort((a, b) => a.id.localeCompare(b.id)), [state.zones]);
  const toggleSource = (id: string) => setSourceZones((selected) => selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id]);
  const setTargetFraction = (value: string) => {
    const parsed = Number(value);
    setFraction(Number.isFinite(parsed) ? String(Math.min(0.20, Math.max(0.01, parsed))) : "0.01");
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSafetyError(""); setFormError(""); setSavedMode("");
    if (targetUnsafe) {
      setSafetyError("Safety block: this destination is not available. Choose a zone below 70% load with a normal or advisory tier.");
      return;
    }
    if (!targetZone || !target) { setFormError("Choose a target zone to continue."); return; }
    if (!sourceZones.length) { setFormError("Select at least one source zone."); return; }
    if (!sponsorName.trim() || !rewardLabel.trim()) { setFormError("Add a sponsor name and reward label."); return; }
    const targetFraction = Number(fraction);
    const costPerVisitEur = Number(cost);
    const maxBudgetEur = Number(budget);
    if (!Number.isFinite(targetFraction) || targetFraction <= 0 || targetFraction > 0.20) { setFormError("Target fraction must be above 0 and no greater than 20%."); return; }
    if (!Number.isFinite(costPerVisitEur) || costPerVisitEur <= 0 || !Number.isFinite(maxBudgetEur) || maxBudgetEur <= 0) { setFormError("Cost and budget must be positive euro amounts."); return; }
    if (effectiveMinAge < 16 || (alcoholReward && effectiveMinAge !== 18)) { setFormError("Alcohol rewards require an 18+ minimum age."); return; }

    const now = Math.floor(Date.now() / 1000);
    const targetCount = sourceZones.reduce((sum, id) => sum + Math.floor((state.zones.find((zone) => zone.id === id)?.count ?? 0) * targetFraction), 0);
    const promotion: Promotion = {
      id: `promo_${now}_${Math.random().toString(36).slice(2, 7)}`,
      type: "partner", from_zones: sourceZones, to_zone: targetZone,
      reward: { label: rewardLabel.trim(), value_lei: 0, sponsor_id: `sp_${sponsorName.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_")}`, alcohol: alcoholReward },
      starts_t: now, expires_t: now + 900, targets: targetCount, max_claims: targetCount, claimed: 0,
      status: "active", reason: "Optional partner promotion", sponsor_name: sponsorName.trim(), category,
      cost_per_visit_eur: costPerVisitEur, max_budget_eur: maxBudgetEur, budget_spent_eur: 0,
      verified_visits: 0, target_fraction: targetFraction, min_age: effectiveMinAge, contains_alcohol: alcoholReward,
    };
    savePromotion(promotion);
    const mode = await postPromotion(promotion);
    setSavedMode(mode === "backend" ? "Promotion sent to the server and shared with connected pages." : "Promotion saved locally and shared across this browser.");
    setSponsorName(""); setRewardLabel(""); setSourceZones([]);
  };

  return <main className="min-h-screen px-5 py-6 md:px-10 md:py-8">
    <header className="mx-auto flex max-w-6xl items-center justify-between"><a href="/ops" className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-300 text-xl font-black text-slate-950">↗</span><span><b className="block text-sm tracking-[.13em]">MOVE, PLEASE!</b><small className="text-xs text-slate-500">PARTNER VIEW</small></span></a><nav className="flex gap-2 text-xs"><a className="rounded-full px-4 py-2 text-slate-400 hover:bg-slate-800" href="/ops">Operations</a><a className="rounded-full bg-slate-700/60 px-4 py-2" href="/sponsor">Sponsors</a></nav></header>
    <section className="mx-auto mt-12 max-w-6xl"><div className="eyebrow">PARTNER CAMPAIGNS · EVENING SUMMARY</div><h1 className="mt-2 text-3xl font-semibold tracking-tight md:text-4xl">Visits you can verify.</h1><p className="mt-3 max-w-xl text-sm leading-6 text-slate-400">Create an optional promotion and follow verified visits, spend, and cost per visit.</p>
      <div className="mt-8 flex items-center gap-2 text-xs text-slate-500"><span className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-400" : "bg-amber-400"}`} />{connected ? "Live dashboard connection" : "Mock snapshot · local promotion sync"} · seed {state.seed}</div>
      <div className="mt-5 grid gap-4 md:grid-cols-3"><div className="panel p-6"><div className="eyebrow">VERIFIED VISITS · ENGINE</div><div className="metric mt-3 text-4xl font-semibold">{new Intl.NumberFormat("en-US").format(state.metrics.sponsor_visits)}</div><p className="mt-2 text-xs text-slate-500">Cost per visit {lei(costPerVisit)}</p></div><div className="panel p-6"><div className="eyebrow">ACTIVE PROMOTIONS</div><div className="metric mt-3 text-4xl font-semibold">{activePromotions.length}</div><p className="mt-2 text-xs text-slate-500">Shared across sponsor, ops, and attendee pages</p></div><div className="panel border-emerald-900 p-6"><div className="eyebrow text-emerald-300">ENGINE REWARD SPEND</div><div className="metric mt-3 text-4xl font-semibold text-emerald-300">{lei(state.metrics.reward_cost_lei)}</div><p className="mt-2 text-xs text-slate-500">Reported by current State</p></div></div>

      <div className="mt-6 grid items-start gap-5 lg:grid-cols-[minmax(0,1.05fr)_minmax(360px,.95fr)]">
        <form onSubmit={submit} className="panel p-5 md:p-6">
          <div className="eyebrow">PROMOTION BUILDER</div><h2 className="mt-1 text-xl font-semibold">Create Promotion (Boost)</h2><p className="mt-2 text-xs leading-5 text-slate-400">Destinations above the safety load limit are blocked before submission.</p>
          {safetyError && <div role="alert" className="mt-4 rounded-xl border border-rose-700 bg-rose-950/50 p-3 text-sm text-rose-200">{safetyError}</div>}
          {formError && <div role="alert" className="mt-4 rounded-xl border border-amber-700 bg-amber-950/30 p-3 text-sm text-amber-200">{formError}</div>}
          {savedMode && <div role="status" className="mt-4 rounded-xl border border-emerald-800 bg-emerald-950/30 p-3 text-sm text-emerald-200">{savedMode}</div>}
          <div className="mt-5 grid gap-4 sm:grid-cols-2"><label className="text-xs text-slate-400">Sponsor name<input required value={sponsorName} onChange={(e) => setSponsorName(e.target.value)} placeholder="Fictional sponsor" className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white outline-none focus:border-emerald-300" /></label><label className="text-xs text-slate-400">Reward label<input required value={rewardLabel} onChange={(e) => setRewardLabel(e.target.value)} placeholder="50% off Cold Brew" className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white outline-none focus:border-emerald-300" /></label></div>
          <label className="mt-4 block text-xs text-slate-400">Category<select value={category} onChange={(e) => setCategory(e.target.value as PromotionCategory)} className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white outline-none focus:border-emerald-300">{categories.map((item) => <option value={item.id} key={item.id}>{item.label}</option>)}</select></label>
          <div className="mt-4 grid gap-4 sm:grid-cols-2"><label className="text-xs text-slate-400">Cost per verified visit (EUR)<input type="number" min="0.01" step="0.01" required value={cost} onChange={(e) => setCost(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white outline-none focus:border-emerald-300" /></label><label className="text-xs text-slate-400">Maximum budget (EUR)<input type="number" min="0.01" step="0.01" required value={budget} onChange={(e) => setBudget(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white outline-none focus:border-emerald-300" /></label></div>
          <fieldset className="mt-5"><legend className="text-xs text-slate-400">Source hot zones · select one or more</legend><div className="mt-2 grid gap-2 sm:grid-cols-2">{sortedZones.map((zone) => <label key={zone.id} className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-xs"><input type="checkbox" checked={sourceZones.includes(zone.id)} onChange={() => toggleSource(zone.id)} className="accent-emerald-300" /><span className="flex-1 text-slate-200">{zoneMeta[zone.id]?.name ?? zone.id}</span><span className={zone.load > 0.85 ? "text-amber-300" : "text-slate-500"}>{Math.round(zone.load * 100)}%</span></label>)}</div></fieldset>
          <label className="mt-5 block text-xs text-slate-400">Target cold zone<select required value={targetZone} onChange={(e) => { setTargetZone(e.target.value); setSafetyError(""); }} className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-3 text-sm text-white outline-none focus:border-emerald-300"><option value="">Choose a destination</option>{sortedZones.map((zone) => { const unsafe = zone.tier === "warning" || zone.tier === "critical" || zone.load > 0.70; return <option key={zone.id} value={zone.id} disabled={unsafe}>{zoneMeta[zone.id]?.name ?? zone.id} · {zone.tier} · {Math.round(zone.load * 100)}%{unsafe ? " · blocked" : ""}</option>; })}</select></label>
          {target && targetUnsafe && <div role="alert" className="mt-3 rounded-xl border border-rose-700 bg-rose-950/50 p-3 text-sm text-rose-200">Safety block: {zoneMeta[target.id]?.name ?? target.id} is {target.tier} at {Math.round(target.load * 100)}% load. Choose a safer destination.</div>}
          <div className="mt-5"><div className="flex justify-between text-xs text-slate-400"><label htmlFor="target-fraction">Target fraction</label><span className="font-semibold text-emerald-300">{Math.round(Number(fraction) * 100)}% · max 20%</span></div><input id="target-fraction" type="range" min="0.01" max="0.20" step="0.01" value={fraction} onChange={(e) => setTargetFraction(e.target.value)} className="mt-3 w-full accent-emerald-300" /><input aria-label="Target fraction as decimal" type="number" min="0.01" max="0.20" step="0.01" value={fraction} onChange={(e) => setTargetFraction(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white" /></div>
          <div className="mt-5 flex flex-wrap items-center gap-4 rounded-xl border border-slate-800 bg-slate-950/50 p-3"><label className="flex items-center gap-2 text-xs text-slate-300"><input type="checkbox" checked={alcoholReward} disabled={category === "alcoholic"} onChange={(e) => setContainsAlcohol(e.target.checked)} className="accent-emerald-300" />Contains alcohol (18+ only)</label>{alcoholReward && <span className="rounded-full bg-rose-950 px-2.5 py-1 text-[10px] font-bold tracking-wider text-rose-200">18+ ONLY</span>}<label className="ml-auto flex items-center gap-2 text-xs text-slate-400">Minimum age<select value={effectiveMinAge} disabled={alcoholReward} onChange={(e) => setMinAge(Number(e.target.value) as 16 | 18)} className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-2 text-xs text-white disabled:opacity-70"><option value={16}>16+</option><option value={18}>18+</option></select></label></div>
          <button type="submit" disabled={targetUnsafe} className="mt-5 w-full rounded-xl bg-emerald-300 px-4 py-3 text-sm font-bold text-slate-950 disabled:cursor-not-allowed disabled:bg-rose-900 disabled:text-rose-200">Create Promotion</button>
        </form>

        <section className="panel p-5 md:p-6"><div className="eyebrow">ACTIVE PROMOTIONS</div><h2 className="mt-1 text-xl font-semibold">Live partner offers</h2>{activePromotions.length === 0 ? <p className="mt-5 rounded-xl border border-dashed border-slate-700 p-5 text-sm text-slate-500">Created promotions will appear here and sync to /ops and /p.</p> : <div className="mt-4 space-y-3">{activePromotions.map((promotion) => <article key={promotion.id} className="rounded-xl border border-slate-700 bg-slate-950/50 p-4"><div className="flex items-start justify-between gap-3"><div><div className="eyebrow text-emerald-300">{promotion.sponsor_name} · {promotion.category.replaceAll("_", " ")}</div><h3 className="mt-1 font-semibold">{promotion.reward.label}</h3></div><button onClick={() => deactivatePromotion(promotion.id)} className="rounded-lg border border-slate-700 px-3 py-2 text-[10px] text-slate-300 hover:border-rose-500 hover:text-rose-200">Deactivate</button></div><div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-800 pt-3 text-xs"><div><div className="eyebrow">VERIFIED</div><b className="mt-1 block">{promotion.verified_visits}</b></div><div><div className="eyebrow">SPENT</div><b className="mt-1 block">{money(promotion.budget_spent_eur)} / {money(promotion.max_budget_eur)}</b></div><div><div className="eyebrow">PER VISIT</div><b className="mt-1 block">{money(promotion.cost_per_visit_eur)}</b></div></div><div className="mt-3 text-[10px] text-slate-500">{promotion.from_zones.map((id) => zoneMeta[id]?.name ?? id).join(", ")} → {zoneMeta[promotion.to_zone]?.name ?? promotion.to_zone} · target {Math.round(promotion.target_fraction * 100)}%{promotion.min_age === 18 ? " · 18+ ONLY" : " · 16+"}</div></article>)}</div>}
          <div className="mt-5 border-t border-slate-800 pt-4"><div className="eyebrow">ENGINE SNAPSHOT</div><div className="mt-2 flex justify-between text-xs"><span className="text-slate-500">Verified visits (State)</span><b>{new Intl.NumberFormat("en-US").format(state.metrics.sponsor_visits)}</b></div><div className="mt-2 flex justify-between text-xs"><span className="text-slate-500">Engine cost per visit</span><b>{lei(costPerVisit)}</b></div></div>
        </section>
      </div>
    </section>
  </main>;
}
