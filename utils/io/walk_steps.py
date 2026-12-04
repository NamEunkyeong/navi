"""
utils/io/walk_steps.py — vnb-walk.parquet에서 이번 분기 Walk step 목록/순서 자동 추출.

예전에는 .env의 NAVI_STEP_ORDER에 분기마다 어떤 step이 있는지 직접 적어야 했다.
이제는 해당 분기 vnb-walk.parquet의 STEP 컬럼을 읽어서, 실제로 존재하는 step만
가져온다. 순서는 parquet 안의 행 순서(상품별로 step이 순서대로 쌓여 있음)를 따른다.

순서 결정 방식
──────────────
1) 그룹 순서는 고정 규칙을 따른다:
     PQ_* → MC → RP → SL_*(SL_NEW 제외) → AU_* → EC_* → SL_NEW → OTH_*
   규칙에 없는 새 step은 SL_NEW 뒤, OTH_* 앞에 둔다.
2) 같은 그룹 안의 순서(예: SL_VOL/SL_MIX/SL_DEMO)는 아래 방식으로 정한다.

상품(CHANNEL/PRODUCT_GROUP1/PRODUCT)마다 step이 나열된 순서를 "A 다음 B" 관계로
보고, 모든 상품의 관계를 합쳐 위상 정렬한다. 그래서 어떤 상품에 일부 step이 빠져
있어도 전체 순서가 꼬이지 않는다. 동률이면 파일에서 처음 등장한 순서를 따른다.

NAVI_STEP_ORDER는 이제 선택 사항이다. 값을 주면 같은 그룹 안의 "순서 힌트"로만 쓴다:
  - 힌트에 있고 parquet에도 있는 step → 힌트 순서대로
  - parquet에만 있는 step → 자동 추출 순서대로 뒤에 붙음
  - 힌트에만 있고 parquet에 없는 step → 무시 (이번 분기에 없는 walk)
"""
from __future__ import annotations

from collections import defaultdict

import pandas as pd

# Walk 앞/뒤에 고정으로 붙는 step — parquet에서 추출한 목록에서는 제외한다.
PQ_PREFIX = ["PQ", "PQ_TVOG", "PQ_ETU", "PQ_COMM"]
CQ_SUFFIX = ["CQ_TVOG", "CQ"]
FIXED_STEPS = set(PQ_PREFIX) | set(CQ_SUFFIX)

_GROUP_COLS = ["CHANNEL", "PRODUCT_GROUP1", "PRODUCT"]

# Walk step 그룹 순서 (고정 규칙):
#   PQ_* → MC → RP → SL_* → AU_* → EC_* → SL_NEW → OTH_*
# 같은 그룹 안에서는 NAVI_STEP_ORDER 힌트 → parquet 순서를 따른다.
# 규칙에 없는 새 step은 SL_NEW 뒤, OTH_* 앞에 둔다.
_UNKNOWN_RANK = 7


def _step_rank(step: str) -> int:
    """step 이름으로 그룹 순서를 정한다."""
    name = str(step).upper()
    if name == "SL_NEW":
        return 6
    for rank, prefix in (
        (0, "PQ"),
        (1, "MC"),
        (2, "RP"),
        (3, "SL_"),
        (4, "AU_"),
        (5, "EC_"),
        (8, "OTH_"),
    ):
        if name == prefix or name.startswith(prefix if prefix.endswith("_") else prefix + "_"):
            return rank
    return _UNKNOWN_RANK


def _ordered_steps(df: pd.DataFrame) -> list[str]:
    """parquet 행 순서 기준으로 step 순서를 위상 정렬해서 반환한다."""
    steps = df["STEP"].dropna().astype(str)
    first_seen = {s: i for i, s in enumerate(dict.fromkeys(steps))}

    group_cols = [c for c in _GROUP_COLS if c in df.columns]
    if group_cols:
        sequences = (
            df.assign(STEP=steps)
            .dropna(subset=["STEP"])
            .groupby(group_cols, sort=False, dropna=False)["STEP"]
            .apply(lambda s: list(dict.fromkeys(s)))
        )
    else:
        sequences = [list(first_seen)]

    edges: dict[str, set[str]] = defaultdict(set)
    indeg = {s: 0 for s in first_seen}
    for seq in sequences:
        for a, b in zip(seq, seq[1:]):
            if b not in edges[a]:
                edges[a].add(b)
                indeg[b] += 1

    result: list[str] = []
    ready = sorted((s for s, d in indeg.items() if d == 0), key=first_seen.get)
    while ready:
        node = ready.pop(0)
        result.append(node)
        for nxt in edges[node]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
        ready.sort(key=first_seen.get)

    if len(result) != len(first_seen):
        # 상품마다 순서가 서로 모순(사이클)되면 처음 등장 순서로 대체
        return list(first_seen)
    return result


def detect_walk_steps(
    df_walk: pd.DataFrame,
    preferred_order: list[str] | None = None,
) -> list[str]:
    """
    vnb-walk 데이터에서 이번 분기에 존재하는 walk step만 순서대로 반환한다.
    PQ/PQ_TVOG/PQ_ETU/PQ_COMM, CQ_TVOG/CQ 같은 고정 step은 제외한다.
    """
    if df_walk is None or df_walk.empty or "STEP" not in df_walk.columns:
        return []

    auto = [s for s in _ordered_steps(df_walk) if s not in FIXED_STEPS]
    if preferred_order:
        present = set(auto)
        hinted = [s for s in dict.fromkeys(preferred_order) if s in present]
        auto = hinted + [s for s in auto if s not in set(hinted)]

    # 그룹 순서(PQ→MC→RP→SL→AU→EC→SL_NEW→OTH)로 정렬. sorted는 안정 정렬이라
    # 같은 그룹 안의 순서(힌트/parquet 순서)는 그대로 유지된다.
    return sorted(auto, key=_step_rank)


def build_step_order(
    df_walk: pd.DataFrame,
    preferred_order: list[str] | None = None,
) -> list[str]:
    """고정 prefix + 자동 추출 walk step + 고정 suffix 로 전체 STEP_ORDER를 만든다."""
    return PQ_PREFIX + detect_walk_steps(df_walk, preferred_order) + CQ_SUFFIX
