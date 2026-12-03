"""
utils/auto_analysis/commission.py
─────────────────────────────────
Commission 탭 자동 분석 초안 생성.

분석 범위
---------
1. 전체 요약 (평균 수수료율, Plan 초과 항목 수, 채널별 Plan 대비 편차)
2. 당분기 수수료율 상위 5개
3. Plan 대비 편차 상위 5개
4. 전분기 대비 변동 상위 5개
5. 시사점

Korean / English Markdown 분석 보고서를 생성한다.
"""

from __future__ import annotations

import pandas as pd

from ._common import _fmt_pct, _is_english

# 이 값(%p) 미만의 차이는 "Plan 수준"으로 본다.
_PLAN_TOLERANCE = 0.5


def _row_label(
    row: pd.Series,
    product_column: str,
    is_english: bool,
) -> str:
    """'**상품** | 채널 | GA 유형 | 납기' 형태의 행 이름 (같은 상품의 행을 구분)."""
    parts = [f"**{row.get(product_column, '?')}**"]

    channel_name = str(row.get("CHANNEL", "") or "").strip()
    if channel_name and channel_name.lower() != "nan":
        parts.append(channel_name)

    ga_type = str(row.get("GA_TYPE", "") or "").strip()
    if ga_type and ga_type.lower() not in {"all", "nan", ""}:
        parts.append(ga_type)

    premium_term = str(row.get("납기", "") or "").strip()
    if premium_term and premium_term.lower() != "nan":
        parts.append(
            f"{premium_term}-yr pay"
            if is_english
            else f"{premium_term}년납"
        )

    return " | ".join(parts)


def _rate(value) -> str:
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return "-"


def _diff(value) -> str:
    try:
        return _fmt_pct(float(value), with_sign=True, suffix="%p")
    except (TypeError, ValueError):
        return "-"


def generate_commission_draft(
    target_ch: str,
    df_comm: pd.DataFrame,
    display_currency: str,
    language: str = "Korean",
) -> str:
    """
    Commission 탭 분석 초안을 생성한다.

    Parameters
    ----------
    target_ch:
        선택 채널 또는 선택 범위.

    df_comm:
        Commission 비교 DataFrame. PLAN(%), PQ(%), CQ(%)는 퍼센트 단위,
        CQ-PQ와 CQ-PLAN은 Percentage Point 단위이다.

    display_currency:
        기존 호출부와의 호환성을 위해 유지한다 (수수료율은 통화 환산 없음).

    language:
        Korean 또는 English.
    """
    del display_currency

    is_english = _is_english(language)
    lines: list[str] = [
        f"## 💰 Commission Rate Analysis – {target_ch}\n"
        if is_english
        else f"## 💰 Commission Rate 분석 – {target_ch}\n"
    ]

    if df_comm.empty:
        lines.append(
            "⚠️ No commission data is available."
            if is_english
            else "⚠️ Commission 데이터가 없습니다."
        )
        return "\n".join(lines)

    product_column = next(
        (
            column
            for column in ["PRODUCT", "PLICD", "PROD_NAME_BASE"]
            if column in df_comm.columns
        ),
        None,
    )

    required = {"PLAN(%)", "PQ(%)", "CQ(%)", "CQ-PQ", "CQ-PLAN"}
    if product_column is None or not required <= set(df_comm.columns):
        lines.append(
            "- The required commission-rate columns are not available."
            if is_english
            else "- 수수료율 분석에 필요한 컬럼이 없습니다."
        )
        return "\n".join(lines)

    df = df_comm.copy()
    for column in required:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df = df.dropna(subset=["CQ(%)"])

    def label(row: pd.Series) -> str:
        return _row_label(row, product_column, is_english)

    item_count = len(df)
    above_plan = int((df["CQ-PLAN"] >= _PLAN_TOLERANCE).sum())
    below_plan = int((df["CQ-PLAN"] <= -_PLAN_TOLERANCE).sum())
    up_vs_pq = int((df["CQ-PQ"] >= _PLAN_TOLERANCE).sum())
    down_vs_pq = int((df["CQ-PQ"] <= -_PLAN_TOLERANCE).sum())

    average_cq = df["CQ(%)"].mean()
    average_pq = df["PQ(%)"].mean()
    average_plan = df["PLAN(%)"].mean()

    # ════════════════════════════════════════════════════════════
    # 1. 전체 요약
    # ════════════════════════════════════════════════════════════
    lines.append("### 1) Overview" if is_english else "### 1) 전체 요약")

    if is_english:
        lines.append(
            f"- {item_count} product × channel × term items. "
            f"Simple average rate: Current **{_rate(average_cq)}** "
            f"(vs Previous {_rate(average_pq)}, {_diff(average_cq - average_pq)}; "
            f"vs Plan {_rate(average_plan)}, {_diff(average_cq - average_plan)})."
        )
        lines.append(
            f"- vs Plan: **{above_plan}** above / {below_plan} below / "
            f"{item_count - above_plan - below_plan} in line (±{_PLAN_TOLERANCE}%p)."
        )
        lines.append(
            f"- vs Previous Quarter: **{up_vs_pq}** up / {down_vs_pq} down / "
            f"{item_count - up_vs_pq - down_vs_pq} flat."
        )
    else:
        lines.append(
            f"- 분석 항목 {item_count}개 (상품 × 채널 × 납기). "
            f"단순평균 수수료율: 당분기 **{_rate(average_cq)}** "
            f"(전분기 {_rate(average_pq)} 대비 {_diff(average_cq - average_pq)}, "
            f"Plan {_rate(average_plan)} 대비 {_diff(average_cq - average_plan)})."
        )
        lines.append(
            f"- Plan 대비: 초과 **{above_plan}개** / 미달 {below_plan}개 / "
            f"Plan 수준 {item_count - above_plan - below_plan}개 (±{_PLAN_TOLERANCE}%p 기준)."
        )
        lines.append(
            f"- 전분기 대비: 상승 **{up_vs_pq}개** / 하락 {down_vs_pq}개 / "
            f"보합 {item_count - up_vs_pq - down_vs_pq}개."
        )

    if "CHANNEL" in df.columns and df["CHANNEL"].nunique() > 1:
        by_channel = (
            df.groupby("CHANNEL")
            .agg(
                gap=("CQ-PLAN", "mean"),
                change=("CQ-PQ", "mean"),
                count=("CQ(%)", "size"),
            )
            .sort_values("gap", ascending=False)
        )
        lines.append(
            "\n**Average by Channel (vs Plan / vs Previous):**"
            if is_english
            else "\n**채널별 평균 (Plan 대비 / 전분기 대비):**"
        )
        for channel_name, row in by_channel.iterrows():
            lines.append(
                f"- **{channel_name}** ({int(row['count'])}"
                f"{' items' if is_english else '개'}): "
                f"{_diff(row['gap'])} / {_diff(row['change'])}"
            )

    lines.append("")

    # ════════════════════════════════════════════════════════════
    # 2. 당분기 수수료율 상위 5개
    # ════════════════════════════════════════════════════════════
    lines.append(
        "### 2) Top 5 Current-Quarter Commission Rates"
        if is_english
        else "### 2) 당분기 수수료율 상위 5개"
    )
    for rank, (_, row) in enumerate(df.nlargest(5, "CQ(%)").iterrows(), 1):
        if is_english:
            lines.append(
                f"{rank}. {label(row)}: Current {_rate(row['CQ(%)'])} / "
                f"Previous {_rate(row['PQ(%)'])} / Plan {_rate(row['PLAN(%)'])}"
            )
        else:
            lines.append(
                f"{rank}. {label(row)}: 당분기 {_rate(row['CQ(%)'])} / "
                f"전분기 {_rate(row['PQ(%)'])} / Plan {_rate(row['PLAN(%)'])}"
            )
    lines.append("")

    # ════════════════════════════════════════════════════════════
    # 3. Plan 대비 편차 상위 5개
    # ════════════════════════════════════════════════════════════
    lines.append(
        "### 3) Top 5 Variances to Plan (Absolute)"
        if is_english
        else "### 3) Plan 대비 편차 상위 5개 (절대값 기준)"
    )
    largest_gaps = df.loc[df["CQ-PLAN"].abs().sort_values(ascending=False).index].head(5)
    for rank, (_, row) in enumerate(largest_gaps.iterrows(), 1):
        gap = row["CQ-PLAN"]
        if is_english:
            direction = "above Plan" if gap > 0 else ("below Plan" if gap < 0 else "at Plan")
            lines.append(
                f"{rank}. {label(row)}: Plan {_rate(row['PLAN(%)'])} → "
                f"Current {_rate(row['CQ(%)'])} ({_diff(gap)}, {direction})"
            )
        else:
            direction = "Plan 초과" if gap > 0 else ("Plan 미달" if gap < 0 else "Plan 동일")
            lines.append(
                f"{rank}. {label(row)}: Plan {_rate(row['PLAN(%)'])} → "
                f"당분기 {_rate(row['CQ(%)'])} ({_diff(gap)}, {direction})"
            )
    lines.append("")

    # ════════════════════════════════════════════════════════════
    # 4. 전분기 대비 변동 상위 5개
    # ════════════════════════════════════════════════════════════
    lines.append(
        "### 4) Top 5 Changes vs Previous Quarter (Absolute)"
        if is_english
        else "### 4) 전분기 대비 변동 상위 5개 (절대값 기준)"
    )
    largest_moves = df.loc[df["CQ-PQ"].abs().sort_values(ascending=False).index].head(5)
    for rank, (_, row) in enumerate(largest_moves.iterrows(), 1):
        if is_english:
            lines.append(
                f"{rank}. {label(row)}: {_rate(row['PQ(%)'])} → "
                f"{_rate(row['CQ(%)'])} ({_diff(row['CQ-PQ'])})"
            )
        else:
            lines.append(
                f"{rank}. {label(row)}: {_rate(row['PQ(%)'])} → "
                f"{_rate(row['CQ(%)'])} ({_diff(row['CQ-PQ'])})"
            )
    lines.append("")

    # ════════════════════════════════════════════════════════════
    # 5. 시사점
    # ════════════════════════════════════════════════════════════
    lines.append("### 5) Implications" if is_english else "### 5) 시사점")

    share_above = above_plan / item_count if item_count else 0.0
    if share_above >= 0.5:
        lines.append(
            f"- {share_above:.0%} of items are above Plan. Higher actual commission than "
            f"Plan typically shows up as a negative Commission True-up (NET_COMM) in the "
            f"VNB Walk; review whether the Plan assumptions need updating."
            if is_english
            else f"- 전체 항목의 {share_above:.0%}가 Plan을 초과했습니다. Actual 수수료가 Plan보다 "
            f"높으면 VNB Walk의 Commission True-up(NET_COMM)에 하락 요인으로 반영되므로, "
            f"Plan 가정 업데이트 필요 여부를 점검할 필요가 있습니다."
        )
    elif below_plan > above_plan:
        lines.append(
            "- More items are below Plan than above, which is favourable for the "
            "Commission True-up (NET_COMM)."
            if is_english
            else "- Plan 미달 항목이 초과 항목보다 많아 Commission True-up(NET_COMM)에는 "
            "우호적인 방향입니다."
        )
    else:
        lines.append(
            "- Commission rates are broadly in line with Plan; focus on the outliers above."
            if is_english
            else "- 수수료율은 전반적으로 Plan 수준이며, 위의 편차 상위 항목 위주로 점검하면 됩니다."
        )

    if not largest_gaps.empty:
        top_row = largest_gaps.iloc[0]
        lines.append(
            f"- Largest Plan gap: {label(top_row)} ({_diff(top_row['CQ-PLAN'])})."
            if is_english
            else f"- Plan 대비 편차가 가장 큰 항목: {label(top_row)} ({_diff(top_row['CQ-PLAN'])})."
        )

    lines.append("")
    return "\n".join(lines)
