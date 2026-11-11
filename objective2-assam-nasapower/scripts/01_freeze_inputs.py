"""01_freeze_inputs.py -- copy + hash-verify all inputs into data/ (sources read-only).

* Phase 0 regime summary, design-basis YAML (unchanged copy), O1 cluster profiles.
* Phase 0 demand profiles -> TN DemandModel schema (column 'hour' = IST hour).
* 30 NASA POWER JSONs for the 3 medoids (byte-identical copies).
* suntimes.csv / era5_power_agreement_assam.csv: hashed and referenced only (not copied).
Never overwrites a file whose content differs; re-running is idempotent.
"""
import csv, hashlib, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
import config as C


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def safe_copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    hs = sha(src)
    if dst.exists():
        if sha(dst) != hs:
            raise RuntimeError(f"refusing to overwrite differing file: {dst}")
        return hs, "EXISTS_IDENTICAL"
    shutil.copy2(src, dst)
    if sha(dst) != hs:
        raise RuntimeError(f"hash mismatch after copy: {dst}")
    return hs, "COPIED"


def main():
    rows = []
    for name, src in C.PHASE0_FILES.items():
        h, act = safe_copy(src, C.INPUTS / name)
        rows.append([str(src), str((C.INPUTS / name).relative_to(C.ROOT)), h, h, act])
    for t, src in C.PHASE0_DEMAND.items():
        d = pd.read_csv(src).rename(columns={"hour_ist": "hour"})
        assert list(d.columns) == ["hour", "draw_fraction", "draw_volume_L", "draw_mass_kg"], d.columns
        dst = C.DEMAND / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".tmp")
        d.to_csv(tmp, index=False)
        if dst.exists() and sha(dst) != sha(tmp):
            tmp.unlink(); raise RuntimeError(f"refusing to overwrite differing file: {dst}")
        tmp.replace(dst)
        rows.append([str(src), str(dst.relative_to(C.ROOT)), sha(src), sha(dst), "TRANSFORMED: hour_ist->hour (values = IST hour)"])
    for src in (C.SUNTIMES_SRC, C.AGREEMENT_SRC):
        rows.append([str(src), "", sha(src), "", "REFERENCED_ONLY"])
    with open(C.INPUT_MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["source_path", "package_path", "source_sha256", "package_sha256", "action"]); w.writerows(rows)

    raw = []
    for cid, (pid, lat, lon) in C.MEDOIDS.items():
        for y in C.YEARS:
            src = C.RAW_POWER_SRC / f"power_{pid}_{y}.json"
            h, act = safe_copy(src, C.RAW / src.name)
            raw.append([cid, pid, y, str(src), str((C.RAW / src.name).relative_to(C.ROOT)), h, act])
    with open(C.RAW_MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["cluster_id", "point_id", "year", "source_path", "package_path", "sha256", "action"]); w.writerows(raw)
    print(f"inputs: {len(rows)} entries -> {C.INPUT_MANIFEST.relative_to(C.ROOT)}")
    print(f"raw   : {len(raw)} files -> {C.RAW_MANIFEST.relative_to(C.ROOT)}")


if __name__ == "__main__":
    main()
