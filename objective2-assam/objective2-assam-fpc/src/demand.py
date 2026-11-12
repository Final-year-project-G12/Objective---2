"""Hot-water demand scheduling on IST hour-of-day.

The demand profile has one row per IST hour (column `hour`, 0-23) with the mass drawn during that
row's one-hour interval. A weather row labelled hour_ist = 7 covers 06:30-07:30 IST, so the 07:00 IST
draw is spread uniformly over 06:30-07:30 (likewise 19 -> 18:30-19:30). The UTC hour is never used.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config_loader import Config

REQUIRED = ["hour", "draw_fraction", "draw_volume_L", "draw_mass_kg"]


class DemandError(ValueError):
    pass


@dataclass(frozen=True)
class DemandModel:
    draw_mass_kg_by_hour: tuple      # 24 values, index = hour_ist
    interval_s: float = 3600.0

    def draw_mass_kg(self, hour_ist: int) -> float:
        if not 0 <= int(hour_ist) <= 23:
            raise DemandError(f"hour_ist out of range: {hour_ist}")
        return self.draw_mass_kg_by_hour[int(hour_ist)]

    def mass_flow_kg_s(self, hour_ist: int) -> float:
        """Mean draw rate during the weather row labelled hour_ist."""
        return self.draw_mass_kg(hour_ist) / self.interval_s

    @property
    def daily_mass_kg(self) -> float:
        return float(sum(self.draw_mass_kg_by_hour))


def from_masses(masses_by_hour: dict, interval_s: float = 3600.0) -> DemandModel:
    arr = [0.0] * 24
    for h, m in masses_by_hour.items():
        arr[int(h)] = float(m)
    return DemandModel(tuple(arr), float(interval_s))


def load_demand(cfg: Config, litres_per_day: int | None = None, path: Path | None = None) -> DemandModel:
    """Load a frozen demand profile (read only) and check it against the configured scenario."""
    litres = int(cfg.get("demand.scenario_L_per_day") if litres_per_day is None else litres_per_day)
    p = Path(path) if path else cfg.demand_file(litres)
    d = pd.read_csv(p)
    bad = []
    if list(d.columns) != REQUIRED: bad.append(f"columns {list(d.columns)} != {REQUIRED}")
    else:
        if list(d.hour) != list(range(24)): bad.append("hour column must be 0..23 (IST hours)")
        if (d.draw_mass_kg < 0).any(): bad.append("negative draw mass")
        total = float(d.draw_mass_kg.sum())
        if abs(total - litres * 1.0) > 1e-9: bad.append(f"daily mass {total} kg != scenario {litres} L/day (1 kg/L)")
        if litres == int(cfg.get("demand.scenario_L_per_day")):     # baseline: also match the explicit brief
            hours = [int(h) for h in d.loc[d.draw_mass_kg > 0, "hour"]]
            masses = [float(m) for m in d.loc[d.draw_mass_kg > 0, "draw_mass_kg"]]
            if hours != list(cfg.get("demand.draw_hours_ist")): bad.append(f"draw hours {hours} != configured IST hours")
            if masses != [float(cfg.get("demand.draw_mass_kg"))] * len(hours): bad.append(f"draw masses {masses} != configured")
    if bad:
        raise DemandError(f"{p}: " + "; ".join(bad))
    return DemandModel(tuple(float(x) for x in d.draw_mass_kg), float(cfg.get("demand.draw_interval_s")))
