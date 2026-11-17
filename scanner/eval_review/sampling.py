"""Shared by serve.py and agreement.py: read the city CSVs, draw the audit sample, read and write audit.csv.

Read-only on scanner/eval/. The sample is stable: a row is in it when hash(id) < p(row), so it does not
reshuffle as agents add rows or new cities appear, and an audited row stays in the sample.

p(row): 0.20 base (high confidence), 0.35 medium, 0.60 low, 1.0 when the model said `unsure`. Each
(city, kind, label) stratum also gets at least MIN_PER_STRATUM rows (lowest hashes first), so rare classes show up.
agreement.py weights by 1/p to undo the oversampling for the overall figure.
"""
import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent / "eval"
import os
AUDIT = Path(os.environ.get("AUDIT_CSV", HERE / "audit.csv"))  # override for tests
AUDIT_COLS = ["id", "kind", "city", "model_label", "model_confidence", "sample_p", "human_label", "timestamp"]

SEED = "radar-dengue-audit-v1"
P_CONF = {"high": 0.20, "medium": 0.35, "low": 0.60}
MIN_PER_STRATUM = 3

# Keyboard order: the classes that matter most for the product come first.
CLASSES = ["pool", "water_tank", "tarp", "other_water", "roof", "sports_court", "solar_panel", "vehicle",
           "shadow", "other", "unsure"]
KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "u"]
TILE_FIELDS = ["n_pools", "n_water_tanks", "n_open_tanks", "n_tarps", "other_water", "image_ok"]


def u(id_):
    return int(hashlib.sha256(f"{SEED}:{id_}".encode()).hexdigest()[:12], 16) / 16 ** 12


def tile_label(r):
    """Tile 'label' as one comparable string, e.g. 'pools=0 tanks=3 open=0 tarps=0 water=no img=yes'."""
    return (f"pools={r['n_pools']} tanks={r['n_water_tanks']} open={r['n_open_tanks']} tarps={r['n_tarps']} "
            f"water={r['other_water']} img={r['image_ok']}")


def parse_tile_label(s):
    out = {}
    for part in (s or "").split():
        k, _, v = part.partition("=")
        out[k] = v
    return out


# Folders with gold labels made by people (scanner/eval/bh_ufmg: UFMG's annotations, labeler = ufmg-human, no
# lat/lon). There is nothing to audit, and the page cannot cut crops for them.
GOLD = {"bh_ufmg"}


def cities():
    return sorted(p.name for p in EVAL.iterdir()
                  if p.is_dir() and not p.name.startswith(("_", ".", "__")) and p.name not in GOLD)


def read_rows():
    """All labelled rows from every city folder, as dicts with kind, city, model_label, confidence."""
    rows = []
    for c in cities():
        for kind, fname in (("candidate", "candidates.csv"), ("tile", "tiles.csv")):
            p = EVAL / c / fname
            if not p.exists():
                continue
            try:
                with open(p, newline="") as f:
                    data = list(csv.DictReader(f))
            except (OSError, csv.Error):
                continue  # an agent may be mid-write; next request will retry
            for r in data:
                if not r.get("id"):
                    continue
                if kind == "candidate":
                    if not r.get("label") or r["label"] == "label":
                        continue
                    ml = r["label"]
                else:
                    if r.get("n_pools", "") == "" or r.get("image_ok", "") == "":
                        continue
                    ml = tile_label(r)
                r = dict(r)
                r.update(kind=kind, city=r.get("city") or c, model_label=ml,
                         confidence=(r.get("confidence") or "").strip().lower())
                rows.append(r)
    return rows


def stratum(r):
    if r["kind"] == "candidate":
        return (r["city"], "candidate", r["model_label"])
    present = any(r.get(k) not in ("", "0", None) for k in ("n_pools", "n_water_tanks", "n_tarps"))
    return (r["city"], "tile", "something" if present else "nothing")


def p_row(r):
    if r["kind"] == "candidate" and r["model_label"] == "unsure":
        return 1.0
    if r["kind"] == "tile" and r.get("image_ok") == "no":
        return 1.0
    return P_CONF.get(r["confidence"], 0.35)


def sample(rows, audited_ids=()):
    """Stable stratified sample. Returns rows with 'p' and 'u' set, in a fixed shuffled order."""
    by = {}
    for r in rows:
        r["u"], r["p"] = u(r["id"]), p_row(r)
        by.setdefault(stratum(r), []).append(r)
    keep = []
    audited = set(audited_ids)
    for _, rs in by.items():
        rs.sort(key=lambda r: r["u"])
        floor = min(1.0, MIN_PER_STRATUM / len(rs))
        for i, r in enumerate(rs):
            r["p"] = max(r["p"], floor)
            if r["u"] < r["p"] or i < MIN_PER_STRATUM or r["id"] in audited:
                keep.append(r)
    keep.sort(key=lambda r: r["u"])
    return keep


def read_audit():
    """Latest audit per id (the file is append-only; going back and changing a label appends a new row)."""
    if not AUDIT.exists():
        return {}
    with open(AUDIT, newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def append_audit(row):
    new = not AUDIT.exists()
    row = dict(row, timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with open(AUDIT, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=AUDIT_COLS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)
    return row
