"""DEMONSTRATION-ONLY telemetry generator.

Every row it writes is tagged source='simulation', is_simulated=True and linked
to a TelemetryBatch(kind='simulation'). The UI labels it DEMONSTRATION DATA.
This is a physically-motivated synthetic signal (bearing/motor-like vibration
with harmonics, thermal inertia, load cycles and an optional injected fault),
not a simulation of any real machine. It must never be presented as real
equipment telemetry.
"""
from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta

import numpy as np


def generate_series(
    channels: list[str],
    hours: int,
    points_per_hour: int = 4,
    seed: int = 7,
    fault: str | None = None,  # None | "bearing" | "overheat" | "imbalance" | "pressure_drop"
) -> list[dict]:
    rng = np.random.default_rng(seed)
    random.seed(seed)
    n = hours * points_per_hour
    t0 = (datetime.now(UTC) - timedelta(hours=hours)).replace(minute=0, second=0, microsecond=0)
    out: list[dict] = []
    phase = rng.uniform(0, 2 * math.pi)

    for i in range(n):
        ts = t0 + timedelta(minutes=int(i * 60 / points_per_hour))
        frac = i / max(1, n - 1)
        load_cycle = 0.5 + 0.5 * math.sin(i / points_per_hour / 5 + phase)  # slow load oscillation
        row = {"ts": ts}
        fault_progress = max(0.0, (frac - 0.55) / 0.45) if fault else 0.0  # fault develops over last 45%

        for ch in channels:
            if ch == "vibration":
                base = 1.1 + 0.35 * load_cycle
                noise = rng.normal(0, 0.07)
                fault_term = {"bearing": 2.6 * fault_progress**1.4, "imbalance": 1.8 * fault_progress, "overheat": 0.3 * fault_progress}.get(fault, 0)
                row[ch] = round(max(0.05, base + noise + fault_term * (1 + 0.15 * math.sin(i / 3))), 3)
            elif ch == "temperature":
                base = 46 + 9 * load_cycle + 3 * math.sin(i / points_per_hour / 9)
                noise = rng.normal(0, 0.6)
                fault_term = {"overheat": 22 * fault_progress**1.2, "bearing": 6 * fault_progress}.get(fault, 0)
                row[ch] = round(base + noise + fault_term, 2)
            elif ch == "pressure":
                base = 4.8 + 0.4 * load_cycle
                noise = rng.normal(0, 0.05)
                fault_term = -1.6 * fault_progress if fault == "pressure_drop" else 0
                row[ch] = round(base + noise + fault_term, 3)
            elif ch == "current":
                base = 11.5 + 2.2 * load_cycle
                noise = rng.normal(0, 0.25)
                fault_term = {"bearing": 2.4 * fault_progress, "imbalance": 1.9 * fault_progress}.get(fault, 0)
                row[ch] = round(base + noise + fault_term, 2)
            elif ch == "speed":
                base = 1480 + 12 * math.sin(i / 4)
                noise = rng.normal(0, 3)
                row[ch] = round(base + noise - (18 * fault_progress if fault == "imbalance" else 0), 1)
            elif ch == "runtime":
                row[ch] = float(i * (60 / points_per_hour) / 60)
            elif ch == "state":
                row[ch] = 1.0 if load_cycle > 0.15 else 0.0
            else:
                row[ch] = round(rng.normal(10, 1), 3)
        out.append(row)
    return out
