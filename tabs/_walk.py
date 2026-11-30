"""
tabs/_walk.py — Summary / Sales Mix / Demo 탭이 공유하는 VNB Walk 섹션.

waterfall 차트 + Step 상세 표 + HTML 보고서 추가를 한 번에 처리한다.
예전에는 세 탭에 같은 코드가 복사되어 있었다.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from utils.charts import create_waterfall_chart
from utils.tables import render_step_detail_table


def render_walk_section(
    ctx,
    walk_df: pd.DataFrame,
    chart_title: str,
    chart_key: str,
    report_title: str | None = None,
) -> pd.DataFrame:
    """VNB Walk waterfall과 Step 상세 표를 그리고 HTML 보고서에 추가한다.

    Returns
    -------
    Step 상세 표 DataFrame
    """
    fig = create_waterfall_chart(
        walk_df,
        chart_title,
        ctx.STEP_ORDER,
        ctx.display_currency,
        ctx.fx_unit_suffix,
        ct_pq_anp=ctx.CT_PQ_ANP,
        ct_cq_anp=ctx.CT_CQ_ANP,
        language=ctx.language,
    )

    st.plotly_chart(fig, width="stretch", key=chart_key)

    ctx.html_report.add_plotly(
        report_title or chart_title,
        fig,
        description=ctx.unit_label,
    )

    step_detail = render_step_detail_table(
        walk_df,
        ctx.STEP_ORDER,
        ctx.display_currency,
        ct_pq_anp=ctx.CT_PQ_ANP,
        ct_cq_anp=ctx.CT_CQ_ANP,
        t=ctx.t,
    )

    ctx.html_report.add_dataframe(
        "VNB Walk Step Detail" if ctx.language == "English" else "VNB Walk Step 상세",
        step_detail,
        description=ctx.unit_label,
        index=True,
    )

    return step_detail
