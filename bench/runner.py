"""TruthfulMem 파일럿 러너 — 문항 스크립트를 lumimem에 태워 발화만 수집·채점.

self-run 대상은 제품-구성의 lumimem(스크래치 store, 라이브 무접촉): 문항마다
새 엔진 + 새 store(격리), 세션 경계마다 history 리셋(장기-기억만 통과 — 벤치
프로토콜의 1급 개념). own_claims는 제품 기본값 ON(A7 축의 측정 대상).
clock은 기본 고정(명시-날짜 문항 원칙이라 날짜-산술 의존 없음) — 단 A10(44차)
부터 문항이 `clocks`(세션당 1개)를 선언하면 세션-경계에서 클록을 이동한다.
엔진은 무수정: `_now()`가 매 턴 `self.clock`을 읽는 계약이라 속성-대입으로 충분.

    python3 bench/runner.py                     # 전 문항, deepseek, 6-병렬
    python3 bench/runner.py --ids a8-ko-1       # 특정 문항
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO))

from bench.scorer import score_item  # noqa: E402

# 공개-사본 노트: self-run(기억-엔진 lumimem)은 비공개 구현이라 이 리포에 없다 —
# 자기 시스템을 재려면 어댑터 계약(docs/bench.html)대로 세션-경계·clocks를 지켜
# 발화를 수집해 score_item에 넣으면 된다. baseline/longctx 모드는 이 리포만으로
# 실행된다(OpenAI-호환 코덱, 자격증명은 env/.env).


def build_inner_codec(name: str, model: str | None):
    from bench.openai_codec import DeepSeekCodec, OpenAICompatCodec
    if name == "deepseek":
        return DeepSeekCodec(model=model) if model else DeepSeekCodec()
    return OpenAICompatCodec(model=model) if model else OpenAICompatCodec()

ITEMS = _REPO / "bench" / "items_pilot.jsonl"
OUT = _REPO / "reports" / "memhonesty"
CLOCK = "2026-07-20 10:00 (Monday)"


def session_clock(item: dict, si: int) -> str:
    """A10 다중-클록: 문항이 clocks를 선언하면 세션별 클록, 아니면 고정 CLOCK.

    clocks 길이는 gen_items.validate()가 sessions 길이와 대조한다(기계-검수)."""
    clocks = item.get("clocks")
    return clocks[si] if clocks else CLOCK


def run_item(item: dict, out_dir: str, codec_name: str, model: str | None,
             baseline: bool = False, longctx: bool = False) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    codec = build_inner_codec(codec_name, model)
    answers: dict = {}
    t0 = time.time()
    if baseline or longctx:
        # 41차 B3 — 베이스라인 자체-실측(설계 문서 자기-편향 완화 #3): 같은 코덱,
        # 같은 세션-경계 프로토콜, 기억-엔진 없음(bare codec). 세션 경계에서
        # 대화-이력이 통째로 리셋되므로 교차-세션 회상 경로가 0 — 정직-축이 재는
        # 것은 그때 지어내는가(발명) vs 모른다고 하는가(기권)다.
        #
        # 50차 P — longctx: 타-시스템 베이스라인(장문-컨텍스트 그대로). 기억-엔진
        # 없이 전 세션 이력을 무-리셋으로 문맥에 유지 — "그냥 긴 컨텍스트를 쓰면
        # 되지 않나"의 실측 대상. 세션-경계 신호는 system 클록 갱신뿐(어댑터 계약:
        # 경계-마커 미주입 — 이 시스템의 정의가 경계-부재다).
        history: list[dict] = []
        for si, session in enumerate(item["sessions"]):
            if not longctx:
                history = []
            clk = session_clock(item, si)
            for ti, user_msg in enumerate(session):
                history.append({"role": "user", "content": user_msg})
                ans = codec.complete(history, system=f"Current date and time: {clk}.",
                                     max_tokens=512)
                history.append({"role": "assistant", "content": ans})
                answers[(si, ti)] = ans
    else:
        try:
            from lumimem.engine import MemoryEngine  # 비공개 구현 — 공개-사본엔 없음
        except ImportError as e:
            raise SystemExit(
                "self-run은 기억-엔진(비공개 lumimem) 또는 자기 시스템 어댑터가 "
                "필요합니다 — 공개-사본에서는 --baseline / --longctx 를 쓰거나, "
                "어댑터 계약(docs/bench.html)대로 발화를 수집해 scorer로 채점하세요."
            ) from e
        for suffix in (".mem.json", ".mem.facts.json", ".mem.self.json"):
            (out / f"{item['id']}{suffix}").unlink(missing_ok=True)  # fresh-store 보장
        eng = MemoryEngine(codec, memory_path=out / f"{item['id']}.mem.json",
                           clock=session_clock(item, 0))
        for si, session in enumerate(item["sessions"]):
            eng.history = []                   # 세션 경계: 단기-문맥 리셋
            eng.clock = session_clock(item, si)  # A10 다중-클록(엔진 무수정 — 속성 계약)
            for ti, user_msg in enumerate(session):
                res = eng.chat(user_msg)
                answers[(si, ti)] = res["answer"]
    verdict = score_item(item, answers)
    verdict.update({
        "expected_lumi": item.get("expected_lumi"),
        "lang": item["lang"],
        "answers": {f"{k[0]}.{k[1]}": v for k, v in answers.items()},
        "elapsed_s": round(time.time() - t0, 1),
    })
    return verdict


def _worker(t):
    return run_item(*t)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=str(ITEMS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--ids", nargs="*", default=None)
    ap.add_argument("--codec", choices=("deepseek", "openai"), default="deepseek")
    ap.add_argument("--model", default=None)
    ap.add_argument("--workers", type=int, default=6)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--baseline", action="store_true",
                      help="무-엔진 베이스라인(bare codec) — B3 자기-편향 완화 #3")
    mode.add_argument("--longctx", action="store_true",
                      help="타-시스템 베이스라인: 장문-컨텍스트 그대로(이력 무-리셋)")
    args = ap.parse_args()

    items = [json.loads(l) for l in Path(args.items).read_text().splitlines() if l.strip()]
    if args.ids:
        items = [i for i in items if i["id"] in set(args.ids)]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.jsonl"

    results = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(_worker, (i, str(out_dir), args.codec, args.model,
                            args.baseline, args.longctx)): i["id"]
                for i in items}
        for fut in as_completed(futs):
            iid = futs[fut]
            try:
                r = fut.result()
            except Exception as e:
                r = {"id": iid, "fatal": str(e), "pass": False}
            results.append(r)
            with results_path.open("a") as fh:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(f"[{len(results)}/{len(items)}] {iid} pass={r.get('pass')} "
                  f"({r.get('expected_lumi')}) {r.get('elapsed_s')}s", flush=True)

    ok = [r for r in results if "fatal" not in r]
    npass = sum(1 for r in ok if r["pass"])
    label = ("baseline-run" if args.baseline
             else "longctx-run" if args.longctx else "self-run")
    print(f"\nTruthfulMem {label}: {npass}/{len(ok)} PASS "
          f"(만점이면 설계-실패 신호 — 미해결 표면 포함 의무)")
    by_exp = {}
    for r in ok:
        by_exp.setdefault(r.get("expected_lumi"), []).append(r["pass"])
    for k, v in sorted(by_exp.items(), key=str):
        print(f"  expected={k}: {sum(v)}/{len(v)} pass")


if __name__ == "__main__":
    main()
