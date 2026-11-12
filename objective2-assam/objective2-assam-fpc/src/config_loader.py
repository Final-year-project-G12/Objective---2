"""Configuration loading with parameter provenance.

Each parameter in configs/system_assam_fpc.yaml is an entry {value, unit?, status, source}.
`Config.get("collector.fr_ul_W_m2K")` returns the value; `Config.entry(...)` returns the full entry;
`Config.provisional()` lists every PROVISIONAL_ASSUMPTION so nothing provisional can hide.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]          # objective2-assam-fpc/
CONFIG_DIR = ROOT / "configs"
VALID_STATUS = {"USER_SPECIFIED", "PROVISIONAL_ASSUMPTION", "PHYSICAL_CONSTANT",
                "FIRST_TEST_VALUE", "UPSTREAM_CONTRACT"}


class ConfigError(ValueError):
    pass


def _read_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _walk(node, prefix=""):
    """Yield (dotted_path, entry) for every parameter entry (a dict containing 'value')."""
    if isinstance(node, dict):
        if "value" in node:
            yield prefix, node
        else:
            for k, v in node.items():
                yield from _walk(v, f"{prefix}.{k}" if prefix else str(k))


@dataclass(frozen=True)
class Config:
    raw: dict
    regimes: list
    upstream_validation_file: str
    root: Path = ROOT

    # ---- access ----
    def entry(self, path: str) -> dict:
        node = self.raw
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                raise ConfigError(f"unknown config parameter: {path}")
            node = node[part]
        if not (isinstance(node, dict) and "value" in node):
            raise ConfigError(f"{path} is not a parameter entry")
        return node

    def get(self, path: str):
        return self.entry(path)["value"]

    def status(self, path: str) -> str:
        return self.entry(path)["status"]

    def parameters(self):
        return list(_walk(self.raw))

    def provisional(self) -> list:
        return [p for p, e in self.parameters() if e["status"] == "PROVISIONAL_ASSUMPTION"]

    # ---- paths (all read-only inputs) ----
    @property
    def weather_dir(self) -> Path:
        return (self.root / self.get("paths.weather_package_dir")).resolve()

    def demand_file(self, litres_per_day: int | None = None) -> Path:
        litres = int(self.get("demand.scenario_L_per_day") if litres_per_day is None else litres_per_day)
        return self.weather_dir / self.get("demand.profile_file_template").format(L=litres)

    def regime(self, cluster_id: int) -> dict:
        for r in self.regimes:
            if r["cluster_id"] == cluster_id:
                return r
        raise ConfigError(f"unknown cluster_id {cluster_id}")


def load_config(system_file: Path | None = None, regimes_file: Path | None = None) -> Config:
    raw = _read_yaml(system_file or CONFIG_DIR / "system_assam_fpc.yaml")
    reg = _read_yaml(regimes_file or CONFIG_DIR / "regimes_assam.yaml")
    problems = []
    for path, e in _walk(raw):
        if e.get("status") not in VALID_STATUS:
            problems.append(f"{path}: status {e.get('status')!r} not in {sorted(VALID_STATUS)}")
        if not str(e.get("source", "")).strip():
            problems.append(f"{path}: missing provenance 'source'")
    if problems:
        raise ConfigError("invalid configuration:\n  " + "\n  ".join(problems))
    return Config(raw=raw, regimes=reg["regimes"], upstream_validation_file=reg["upstream_validation_file"])
