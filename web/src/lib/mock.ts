export type Zone = { id: string; count: number; density: number; load: number; wait_s: number; tier: "normal" | "advisory" | "warning" | "critical"; trend: number; pressure: number; load_15m?: number };
export type Boost = { id: string; type: string; from_zones: string[]; to_zone: string; reward: { label: string; value_lei: number; sponsor_id: string | null; alcohol: boolean }; starts_t: number; expires_t: number; targets: number; max_claims: number; claimed: number; status: string; reason: string };
export type State = { t: number; clock: string; seed: number; speed: number; zones: Zone[]; boosts: Boost[]; alerts: { id: string; zone_id: string; tier: string; reason: string; ts: number; needs_ack: boolean }[]; metrics: { peak_density: number; minutes_over_4: number; avg_wait_bar_s: number; exit_rate_ppm: number; moved_total: number; reward_cost_lei: number; sponsor_visits: number; accept_rate: number; peak_density_without?: number | null } };

export const mockState: State = {
  t: 8460, clock: "20:21", seed: 42, speed: 60,
  zones: [
    { id: "stage_main", count: 41200, density: 1.37, load: .69, wait_s: 0, tier: "normal", trend: .004, pressure: .003, load_15m: .75 },
    { id: "stage_east", count: 18800, density: 1.12, load: .56, wait_s: 0, tier: "normal", trend: -.002, pressure: .001, load_15m: .53 },
    { id: "food_court_a", count: 9600, density: 1.2, load: .6, wait_s: 240, tier: "normal", trend: .001, pressure: .002, load_15m: .61 },
    { id: "bar_east", count: 7200, density: .6, load: .3, wait_s: 180, tier: "normal", trend: .001, pressure: .001, load_15m: .31 },
    { id: "chill_garden", count: 12800, density: .64, load: .32, wait_s: 0, tier: "normal", trend: 0, pressure: .001, load_15m: .32 },
    { id: "sponsor_lounge", count: 4100, density: .41, load: .205, wait_s: 0, tier: "normal", trend: .002, pressure: .001, load_15m: .23 },
  ], boosts: [], alerts: [],
  metrics: { peak_density: 3.1, minutes_over_4: 0, avg_wait_bar_s: 240, exit_rate_ppm: 0, moved_total: 5200, reward_cost_lei: 8400, sponsor_visits: 3100, accept_rate: .12, peak_density_without: null },
};

export const zoneMeta: Record<string, { name: string; type: string; polygon: [number, number][] }> = {
  stage_main: { name: "Main stage", type: "stage", polygon: [[40, 35], [245, 35], [245, 150], [40, 150]] },
  stage_east: { name: "East stage", type: "stage", polygon: [[290, 35], [440, 35], [440, 145], [290, 145]] },
  food_court_a: { name: "Food court", type: "food", polygon: [[52, 205], [172, 205], [172, 288], [52, 288]] },
  bar_east: { name: "East bar", type: "bar", polygon: [[205, 205], [310, 205], [310, 288], [205, 288]] },
  chill_garden: { name: "Chill garden", type: "chill", polygon: [[342, 190], [455, 190], [455, 290], [342, 290]] },
  sponsor_lounge: { name: "Partner lounge", type: "sponsor", polygon: [[175, 325], [315, 325], [315, 395], [175, 395]] },
};
