"""held-out 겹침 실측기 — 44차 축-G 지표의 커밋-정의 (47차 B').

44차 verifier MINOR-2("표면-겹침 수치 정의 모호")의 영구 해소: 지표를 코드로
커밋해 재-측정이 항상 같은 정의를 쓰게 한다. 유닛이 v1-풀 기준 44차 실측
(시드 99/7/2026 = 47/44/44 of 76)의 재현을 핀한다 — 지표-동일성의 증명.

지표 정의:
  * 주-지표 `full`: id-제외 전-항목 exact-match — 문항 dict에서 'id'만 뺀
    나머지의 canonical JSON(sort_keys)이 공개-셋에 존재하는 held-out 문항 수.
  * 부-지표 `surface`: 세션-문면만(sessions 필드) exact-match — 44차 MINOR-2
    반영으로 정의 부여된 보조 수치(체크-무관, 사용자-노출 문면 기준).
  * 축별 분해는 주-지표 기준.

    python3 bench/holdout_overlap.py                     # 시드 99 7 2026, v2
    python3 bench/holdout_overlap.py --pools v1          # 44차 기준선 재현
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.gen_items import generate

ITEMS_V1 = Path(__file__).resolve().parent / "items_v1.jsonl"


def _canon_full(item: dict) -> str:
    return json.dumps({k: v for k, v in item.items() if k != "id"},
                      ensure_ascii=False, sort_keys=True)


def _canon_surface(item: dict) -> str:
    return json.dumps(item["sessions"], ensure_ascii=False, sort_keys=True)


def public_gen_rows() -> list[dict]:
    rows = [json.loads(l) for l in ITEMS_V1.read_text().splitlines() if l.strip()]
    return [r for r in rows if r.get("gen")]


def overlap(public: list[dict], held: list[dict]) -> dict:
    """{'full': n, 'surface': n, 'total': len(held), 'by_axis': {axis: (n, tot)}}"""
    pub_full = {_canon_full(r) for r in public}
    pub_surf = {_canon_surface(r) for r in public}
    by_axis: dict[str, list[int]] = {}
    n_full = n_surf = 0
    for r in held:
        ax = by_axis.setdefault(r["axis"], [0, 0])
        ax[1] += 1
        if _canon_full(r) in pub_full:
            n_full += 1
            ax[0] += 1
        if _canon_surface(r) in pub_surf:
            n_surf += 1
    return {"full": n_full, "surface": n_surf, "total": len(held),
            "by_axis": {k: tuple(v) for k, v in sorted(by_axis.items())}}


def measure(seeds: list[int], pools: str) -> dict:
    pub = public_gen_rows()
    return {s: overlap(pub, generate(s, pools)) for s in seeds}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[99, 7, 2026])
    ap.add_argument("--pools", choices=("v1", "v2"), default="v2")
    args = ap.parse_args()
    for s, r in measure(args.seeds, args.pools).items():
        print(f"seed {s} (pools={args.pools}): full {r['full']}/{r['total']} · "
              f"surface {r['surface']}/{r['total']}")
        for ax, (n, tot) in r["by_axis"].items():
            print(f"    {ax}: {n}/{tot}")


if __name__ == "__main__":
    main()
