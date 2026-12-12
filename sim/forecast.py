"""15-minute load forecast per zone: EWMA level plus trend (Holt's linear method).

Each step, for every zone:
    level = ALPHA * load + (1 - ALPHA) * (level + trend)        # EWMA, alpha 0.3 (CLAUDE.md)
    trend = BETA * (level - previous level) + (1 - BETA) * trend
    load in 15 min = level + trend * (900 s / step length)

Shown on /ops for the team ("in 15 min: X%"); the balancer starts on the load now (sim/run.py).

Why Holt and not a plain EWMA: an EWMA alone lags behind a crowd that keeps growing, so the
forecast would show a headliner filling the main stage late. The trend term extrapolates that
growth. BETA is smaller than ALPHA so one noisy step does not swing a
15-minute extrapolation (one step of 10 s is multiplied by 90).
"""

import numpy as np

ALPHA = 0.3       # level smoothing, per step
BETA = 0.1        # trend smoothing, per step
HORIZON_S = 900   # 15 minutes


class LoadForecast:
    """Feed it every step's loads (one per zone, same order); read load_15m and trend_per_min."""

    def __init__(self, dt_s, alpha=ALPHA, beta=BETA, horizon_s=HORIZON_S):
        self.dt_s = dt_s
        self.alpha = alpha
        self.beta = beta
        self.steps_ahead = horizon_s / dt_s
        self.level = None
        self.trend = None

    def update(self, loads):
        """One step. Returns the 15-minute forecast after it."""
        x = np.asarray(loads, dtype=float)
        if self.level is None:
            self.level, self.trend = x.copy(), np.zeros_like(x)  # no history yet: flat
        else:
            previous = self.level
            self.level = self.alpha * x + (1 - self.alpha) * (previous + self.trend)
            self.trend = self.beta * (self.level - previous) + (1 - self.beta) * self.trend
        return self.load_15m

    @property
    def load_15m(self):
        """Forecast load (count / capacity_plan) in 15 minutes, never below 0."""
        return np.maximum(0.0, self.level + self.trend * self.steps_ahead)

    @property
    def trend_per_min(self):
        """Smoothed load change per minute (contract #2, zone.trend)."""
        return self.trend * (60 / self.dt_s)
