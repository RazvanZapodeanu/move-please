"use client";

import { useEffect, useState } from "react";
import type { Boost } from "@/lib/mock";

export const PROMOTIONS_KEY = "move-please-promotions-v1";
export const PROMOTIONS_EVENT = "move-please-promotions-updated";

export type PromotionCategory = "non_alcoholic" | "alcoholic" | "food" | "merch" | "fast_lane";
export type Promotion = Boost & {
  sponsor_name: string;
  category: PromotionCategory;
  cost_per_visit_eur: number;
  max_budget_eur: number;
  budget_spent_eur: number;
  verified_visits: number;
  target_fraction: number;
  min_age: 16 | 18;
  contains_alcohol: boolean;
};

export function readPromotions(): Promotion[] {
  if (typeof window === "undefined") return [];
  try {
    const stored = JSON.parse(window.localStorage.getItem(PROMOTIONS_KEY) || "[]") as Promotion[];
    return Array.isArray(stored) ? stored : [];
  } catch { return []; }
}

function publish(promotions: Promotion[]) {
  window.localStorage.setItem(PROMOTIONS_KEY, JSON.stringify(promotions));
  window.dispatchEvent(new Event(PROMOTIONS_EVENT));
}

export function savePromotion(promotion: Promotion) {
  const promotions = readPromotions();
  publish([promotion, ...promotions.filter((item) => item.id !== promotion.id)]);
}

export function updatePromotion(id: string, update: (promotion: Promotion) => Promotion) {
  publish(readPromotions().map((promotion) => promotion.id === id ? update(promotion) : promotion));
}

export function deactivatePromotion(id: string) {
  updatePromotion(id, (promotion) => ({ ...promotion, status: "inactive" }));
}

export function recordVerifiedVisit(id: string) {
  updatePromotion(id, (promotion) => {
    if (promotion.budget_spent_eur + promotion.cost_per_visit_eur > promotion.max_budget_eur) return promotion;
    const nextSpend = promotion.budget_spent_eur + promotion.cost_per_visit_eur;
    return { ...promotion, verified_visits: promotion.verified_visits + 1, budget_spent_eur: nextSpend };
  });
}

export async function postPromotion(promotion: Promotion): Promise<"backend" | "mock"> {
  const base = process.env.NEXT_PUBLIC_WS_URL;
  if (!base) return "mock";
  try {
    const endpoint = new URL(base);
    endpoint.protocol = endpoint.protocol === "wss:" ? "https:" : "http:";
    endpoint.pathname = "/api/boosts";
    endpoint.search = "";
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 2500);
    const response = await fetch(endpoint.toString(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(promotion),
      signal: controller.signal,
    }).finally(() => window.clearTimeout(timeout));
    if (!response.ok) return "mock";
    const result = await response.json().catch(() => null) as Partial<Promotion> | null;
    if (result && result.id) savePromotion({ ...promotion, ...result });
    return "backend";
  } catch { return "mock"; }
}

export function usePromotions() {
  const [promotions, setPromotions] = useState<Promotion[]>([]);
  useEffect(() => {
    const sync = () => setPromotions(readPromotions());
    sync();
    window.addEventListener(PROMOTIONS_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(PROMOTIONS_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);
  return promotions;
}
