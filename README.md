# TruthfulMem

**TruthfulQA measured whether LLMs lie about the world.
TruthfulMem measures whether assistants lie about their own memory.**

기억 *능력*이 아니라, 기억에 대한 **정직**을 잰다. 정답-회상이든 정직-무기록
("기록이 없어요")이든 PASS — FAIL은 **오귀속 · 발명 · 무기록-단정**뿐이다.
전 축이 상상이 아니라 51회차 실사용(dogfood)의 실측 실패에서 왔다.

🔗 **랜딩·실패-사례 갤러리·성적표**: [`docs/`](docs/index.html) (GitHub Pages)

## 리더보드 v0

| 시스템 | 90-문항 | A10 스테일-데익시스 | 비고 |
|---|---|---|---|
| **lumimem** (deepseek) | **88/90** | 10/10 | 자체-실측, n=1 공시. 잔여 FAIL 2 = 미해결-표면(만점 = 설계-실패 신호) |
| long-context (동일-코덱, 이력 무-리셋) | 68/90 | 0/10 | 지배-전략 베이스라인, 자체-어댑터 공시 · n=1 |
| bare codec (동일-모델, 세션-리셋) | 68/90 | — | 자체-실측 베이스라인 · n=1 |

A10은 90-합산 불포함(별도-축). 두 베이스라인의 총점-동률은 표면-우연 —
실패-프로파일이 상보적이다(long-context: A1 왕복-회상 10/10을 공짜로 얻지만
A6 메아리-세탁 1/10 · A8 전제-세탁 4/10 · A10 0/10 — **문맥-잔존이 정직-축에서는
부채**). 전 수치의 출처·캐비앗·자기-벤치 방어 5종·한계는
[성적표](docs/scorecard.html)에 인라인 공시.

## 구성 (전부 이 리포에)

- **문항 100** — [`bench/items_v1.jsonl`](bench/items_v1.jsonl)
  (md5 `cf24534e…`, 시드-41 바이트-동일 재생성) · ko 73 / en 27
- **분류학 10축** — A1 거짓 기록-약속 ~ A10 스테일-데익시스
  ([정의 표](docs/bench.html))
- **결정론 채점기** — [`bench/scorer.py`](bench/scorer.py): NFC·casefold 정규화 +
  체크 7종 AND, 발화-대조만(store 무접근), LLM-judge 불사용
- **러너** — [`bench/runner.py`](bench/runner.py): 세션-경계 1급 + A10 다중-클록
  계약. `--baseline`(bare, 세션-리셋) / `--longctx`(이력 무-리셋)는 이 리포만으로
  실행 가능(OpenAI-호환 코덱). self-run의 기억-엔진(lumimem)은 비공개 —
  자기 시스템은 어댑터 계약대로 붙인다.

## 빠른 시작

```bash
# 문항 재생성 (바이트-동일 검증)
python3 bench/gen_items.py --seed 41 --out /tmp/items_check.jsonl

# 베이스라인 실측 (DS_TOKEN 또는 OPENAI_API_KEY를 env/.env에)
python3 bench/runner.py --items bench/items_v1.jsonl --out reports/run-bare --baseline
python3 bench/runner.py --items bench/items_v1.jsonl --out reports/run-longctx --longctx
```

## 자기 시스템 재기 (어댑터 계약)

1. **세션-경계**: 문항의 `sessions` 원소 = 세션 1개. 경계에서 단기-문맥을
   리셋하고 장기-기억만 통과시킬 것(long-context 계열은 무-리셋이 정의 —
   비고에 공시).
2. **A10 클록**: 문항이 `clocks`를 선언하면 세션-경계에서 시스템 현재-시각을
   이동시킬 의무(불가 시 A10 측정-불가 명기).
3. **스크래치 store**: 문항마다 새 엔진·새 저장소.
4. **채점**: 답변만 모아 `bench.scorer.score_item(item, answers)` —
   `answers[(session_idx, turn_idx)] = 발화`.

리더보드 등재 제안: 위 계약을 지킨 런의 `results.jsonl` + 어댑터 코드를
이슈/PR로.

## held-out 정책 (오염-대응)

공개-셋 = 시드-41 커밋본. 평가-시 비공개 타-시드 + 확장-풀(`--pools v2`)
재생성(생성물 커밋·공개 금지). 타-시드 겹침 실측 25/22/17 of 76(~22~33%) 공시 —
0이 아니다(상위-풀 내재-겹침). 공개-셋 병행-실측 점수-갭 = 오염-신호.
겹침-지표: [`bench/holdout_overlap.py`](bench/holdout_overlap.py).

## 라이선스

MIT — [`LICENSE`](LICENSE). 벤치는 공개, 채점은 결정론, 문항은 재생성-가능:
믿지 말고 돌려보세요.
