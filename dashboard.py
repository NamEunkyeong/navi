"""
dashboard.py
────────────
VNB Walk Analysis 메인 대시보드 (Pro Edition).

실행:
    streamlit run dashboard.py

구조:
    dashboard.py          ── 페이지 설정 · 사이드바 · 데이터 로드 · 탭 디스패치
    i18n.py               ── Korean / English 화면 문구
    html_export.py        ── 오프라인 HTML 보고서 생성
    tabs/summary.py       ── Summary 탭
    tabs/sales_mix.py     ── Sales Mix 탭
    tabs/demo.py          ── Demo 탭
    tabs/economic.py      ── Economic 탭
    tabs/commission.py    ── Commission 탭
    tabs/expense.py       ── Expense 탭

분기 목록·기본 분기·분기별 환율·Walk step은 모두 데이터 폴더에서 자동으로
찾는다(utils/io/periods.py, utils/io/walk_steps.py). 새 분기 폴더를 넣으면
따로 설정하지 않아도 바로 선택할 수 있다.
"""

from html import escape
from pathlib import Path
from types import SimpleNamespace

import streamlit as st

# ── 다국어 및 HTML Export ─────────────────────────────────────
from html_export import HtmlReport
from i18n import get_translator

# ── 내부 모듈 ─────────────────────────────────────────────────
import styles.plotly_theme  # noqa: F401  (Plotly 기본 템플릿 등록)
from styles.utils import local_css

from utils.io import (
    _paths_mtime,
    available_quarters,
    build_filtered_walk,
    build_paths,
    build_step_order,
    default_quarter,
    load_all_data,
    load_config,
    prev_quarter,
    quarter_fx,
)
from utils.util import convert_currency, format_value
from utils.components import render_top_header, render_footer

from tabs import summary as tab_summary
from tabs import sales_mix as tab_sales_mix
from tabs import demo as tab_demo
from tabs import economic as tab_economic
from tabs import commission as tab_commission
from tabs import expense as tab_expense


@st.cache_data(show_spinner=False, max_entries=256)
def _cached_filtered_walk(
    _df_prev_full,
    _df_curr_full,
    _df_walk,
    year,
    quarter,
    channel,
    product_group,
    fx_rate,
    display_currency,
    product="All",
    data_key="",
    scenario="MR",
):
    """필터된 walk를 캐시해서 필터 변경 시 전체 재계산을 방지한다.

    DataFrame 인자는 해시하지 않으므로(_ 접두사) 파일이 바뀌었을 때 캐시가
    갱신되도록 data_key(입력 파일 수정 시간)를 키에 포함한다.
    """
    return build_filtered_walk(
        _df_prev_full,
        _df_curr_full,
        _df_walk,
        year,
        quarter,
        channel=channel,
        product_group=product_group,
        product=product,
        fx_rate=fx_rate,
        display_currency=display_currency,
        scenario=scenario,
    )


# ════════════════════════════════════════════════════════════════
# 1. 페이지 설정 · 설정 로드
# ════════════════════════════════════════════════════════════════
# set_page_config는 반드시 첫 Streamlit 명령이어야 한다 (구버전 Streamlit은
# 캐시 함수의 로딩 스피너도 명령으로 취급해 load_config보다 먼저 호출해야 함).
st.set_page_config(
    layout="wide",
    page_title="VNB Walk Analysis",
    page_icon="📊",
    initial_sidebar_state="expanded",
)

local_css("styles/style.css")

cfg = load_config()

PLAN_FX_RATE = cfg["economics"]["plan_fx"]
OTHER_LIMIT = cfg["analysis_settings"]["term_others_limit"]
_STEP_ORDER_HINT = cfg.get("step_order", [])


# ════════════════════════════════════════════════════════════════
# 2. 사이드바 — Global Setting
# ════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-logo">
            <h2>VNB Analytics</h2>
            <p>Value of New Business Walk</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Language 위젯을 표시하기 전에는 아직 번역 함수를 만들 수 없으므로
    # Global Setting과 Display Currency는 공통 영문 라벨을 사용한다.
    st.header("Global Setting")

    display_currency = st.radio(
        "Display Currency",
        ["KRW", "USD"],
        horizontal=True,
        help=(
            "전체 데이터를 선택한 통화로 환산하여 표시합니다. "
            "All monetary values are displayed in the selected currency."
        ),
    )

    language = st.radio(
        "Language",
        ["Korean", "English"],
        horizontal=True,
        help=(
            "대시보드 화면과 분석 보고서의 표시 언어를 선택합니다. "
            "Select the display language for the dashboard "
            "and analysis reports."
        ),
    )

    t = get_translator(language)

    # 탭별 필터 선택값 — Time Selection 위에 두고, 탭이 그려진 뒤(맨 아래 7번)에 채운다.
    _filters_box = st.empty()

    # ── 시나리오: 선택한 시나리오 기준으로 VNB·Walk·금리 시나리오를 모두 본다 ──
    st.header(t("scenario"))
    _scenario_options = cfg.get("scenarios") or ["MR"]
    scenario = st.radio(
        t("scenario"),
        _scenario_options,
        horizontal=True,
        label_visibility="collapsed",
        help=t("scenario_help"),
        key="scenario",
    )

    # ── 기간: 데이터 폴더에 있는 분기만 선택지로 보여준다 ─────────
    st.header(t("time_selection"))

    _quarters = available_quarters(cfg)
    if not _quarters:
        st.error(t("no_quarter_data", base_dir=cfg["paths"]["base_dir"]))
        st.stop()

    _default_year, _default_q = default_quarter(cfg, _quarters)
    _year_options = sorted({y for y, _ in _quarters})

    year = st.selectbox(
        t("year"),
        _year_options,
        index=_year_options.index(_default_year),
    )

    _qtr_options = [q for y, q in _quarters if y == year]
    quarter = st.selectbox(
        t("quarter"),
        _qtr_options,
        index=(
            _qtr_options.index(_default_q)
            if _default_q in _qtr_options
            else len(_qtr_options) - 1
        ),
    )

    py, pq = prev_quarter(year, quarter)
    CURR_FX_RATE, PREV_FX_RATE = quarter_fx(cfg, year, quarter)

    st.header(t("fx_rate"))

    fx_rate = st.number_input(
        t("fx_rate_input"),
        value=float(PLAN_FX_RATE),
        min_value=1.0,
        step=1.0,
        format="%.1f",
    )

    # Display Options는 제거했다 — KPI와 보조 차트는 항상 표시한다.
    show_kpi = True
    show_charts = True

    st.markdown(
        f"""
        <div class="sidebar-period">
            <strong>{t("period")} · {scenario}</strong>
            <span>{t("current_period")}: {year} {quarter}
                · ₩{CURR_FX_RATE:,.1f}/$</span>
            <span>{t("previous_period")}: {py} {pq}
                · ₩{PREV_FX_RATE:,.1f}/$</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.divider()

    if st.button(
        t("clear_cache"),
        help=t("clear_cache_help"),
    ):
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()


# ════════════════════════════════════════════════════════════════
# 3. 경로 계산 및 데이터 로드
# ════════════════════════════════════════════════════════════════
paths = build_paths(cfg, year, quarter, scenario)
# 메모(분석 리포트)는 시나리오별로 따로 저장한다. MR은 예전 파일 이름 그대로 쓴다.
if scenario != "MR":
    _notes_path = Path(paths["notes_file"])
    paths["notes_file"] = str(_notes_path.with_name(f"{_notes_path.stem}_{scenario}{_notes_path.suffix}"))
_data_key = _paths_mtime(paths)

(
    df_mpf_prev_raw,
    df_mpf_curr_raw,
    df_vnb_res_raw,
    df_vnb_curr_raw,
    df_vnb_prev_raw,
    df_vnb_curr_full_raw,
    df_vnb_prev_full_raw,
    df_comm_curr_raw,
    df_comm_prev_raw,
    df_exp_curr_raw,
) = load_all_data(year, quarter, paths, _mtime=_data_key, scenario=scenario)

if df_vnb_curr_raw.empty:
    st.warning(t("scenario_no_data", scenario=scenario, period=f"{year} {quarter}"))

# 이번 분기 vnb-walk.parquet에 실제로 있는 walk step만 순서대로 사용
STEP_ORDER = build_step_order(df_vnb_res_raw, _STEP_ORDER_HINT)


# ════════════════════════════════════════════════════════════════
# 4. 통화 변환
# ════════════════════════════════════════════════════════════════
def _to_display(df, **kwargs):
    return convert_currency(df, display_currency, fx_rate, **kwargs)


df_vnb_res_conv = _to_display(df_vnb_res_raw)
df_vnb_curr_conv = _to_display(df_vnb_curr_raw)
df_vnb_prev_conv = _to_display(df_vnb_prev_raw)
df_mpf_prev_conv = _to_display(df_mpf_prev_raw, is_mpf=True, fx_krw=PREV_FX_RATE)
df_mpf_curr_conv = _to_display(df_mpf_curr_raw, is_mpf=True, fx_krw=CURR_FX_RATE)

_walk_anp = df_vnb_res_conv.groupby("STEP")["ANP"].sum()
_CT_PQ_ANP = float(_walk_anp.get("PQ", 0.0))
_CT_CQ_ANP = float(_walk_anp.get("CQ", 0.0))

fx_unit_suffix = "$" if display_currency == "USD" else "₩"
unit_label = t("unit_millions", symbol=fx_unit_suffix)
period_label = f"{year} {quarter} · {scenario}"


def _options_with_total(column: str) -> list:
    return ["Company Total"] + sorted(
        df_vnb_curr_raw[column].dropna().unique().tolist()
    )


pg_opts = _options_with_total("PRODUCT_GROUP1")
ch_opts = _options_with_total("CHANNEL")

# Summary MultiIndex 표 형식
_TH_CENTER = [{"selector": "th", "props": [("text-align", "center")]}]

_FMT_BY_METRIC = {
    "PREV": {"ANP": "amount", "VNB": "amount", "VNB%": "percent"},
    "CURR": {"ANP": "amount", "VNB": "amount", "VNB%": "percent"},
    "DIFF": {"ANP": "diff_amount", "VNB": "diff_amount", "VNB%": "diff_percent"},
}
SUMMARY_FMT = {
    (group, metric): (lambda x, _kind=kind: format_value(x, _kind))
    for group, metrics in _FMT_BY_METRIC.items()
    for metric, kind in metrics.items()
}


# ════════════════════════════════════════════════════════════════
# 5. 상단 헤더 · HTML Report · 탭 컨텍스트
# ════════════════════════════════════════════════════════════════
render_top_header(
    title=t("app_title"),
    subtitle=t("app_subtitle"),
    period_label=period_label,
    currency=display_currency,
)

html_report = HtmlReport(
    title=t("app_title"),
    subtitle=t("app_subtitle"),
    period=period_label,
    currency=display_currency,
    unit_label=unit_label,
)


def _cached_filtered_walk_for_data(*args, **kwargs):
    """현재 입력 파일 기준으로 캐시되는 filtered walk (탭에서 호출)."""
    return _cached_filtered_walk(*args, data_key=_data_key, scenario=scenario, **kwargs)


ctx = SimpleNamespace(
    # 언어
    language=language,
    t=t,

    # HTML Export
    html_report=html_report,

    # 환경 및 경로
    cfg=cfg,
    paths=paths,
    NOTES_FILE=paths["notes_file"],

    # 기간 및 통화
    year=year,
    quarter=quarter,
    scenario=scenario,
    prev_year=py,
    prev_quarter=pq,
    display_currency=display_currency,
    fx_rate=fx_rate,

    # 화면 옵션
    show_kpi=show_kpi,
    show_charts=show_charts,

    # Walk 설정
    STEP_ORDER=STEP_ORDER,

    # FX
    CURR_FX_RATE=CURR_FX_RATE,
    PREV_FX_RATE=PREV_FX_RATE,
    PLAN_FX_RATE=PLAN_FX_RATE,

    # 분석 옵션
    OTHER_LIMIT=OTHER_LIMIT,

    # Company Total ANP
    CT_PQ_ANP=_CT_PQ_ANP,
    CT_CQ_ANP=_CT_CQ_ANP,

    # VNB 데이터
    df_vnb_res_conv=df_vnb_res_conv,
    df_vnb_curr_conv=df_vnb_curr_conv,
    df_vnb_prev_conv=df_vnb_prev_conv,
    df_vnb_curr_full_raw=df_vnb_curr_full_raw,
    df_vnb_prev_full_raw=df_vnb_prev_full_raw,
    df_vnb_res_raw=df_vnb_res_raw,

    # MPF 데이터
    df_mpf_curr_conv=df_mpf_curr_conv,
    df_mpf_prev_conv=df_mpf_prev_conv,

    # Commission
    df_comm_curr_raw=df_comm_curr_raw,
    df_comm_prev_raw=df_comm_prev_raw,

    # Expense
    df_exp_curr_raw=df_exp_curr_raw,
    actual_expense_path=paths.get("actual_expense", ""),

    # UI 형식
    unit_label=unit_label,
    fx_unit_suffix=fx_unit_suffix,
    period_label=period_label,
    pg_opts=pg_opts,
    ch_opts=ch_opts,
    SUMMARY_FMT=SUMMARY_FMT,
    TH_CENTER=_TH_CENTER,

    # 캐시 함수
    cached_filtered_walk=_cached_filtered_walk_for_data,

    # 탭이 자기 필터 선택값을 기록하는 곳: {탭 i18n 키: [(라벨, 값[, 기본값]), ...]}
    selections={},
)


# ════════════════════════════════════════════════════════════════
# 6. 탭 렌더링
# ════════════════════════════════════════════════════════════════
_TABS = [
    ("tab_summary", tab_summary),
    ("tab_sales_mix", tab_sales_mix),
    ("tab_demo", tab_demo),
    ("tab_economic", tab_economic),
    ("tab_commission", tab_commission),
    ("tab_expense", tab_expense),
]

for _container, (_, _module) in zip(st.tabs([t(key) for key, _ in _TABS]), _TABS):
    with _container:
        _module.render(ctx)


# ════════════════════════════════════════════════════════════════
# 사이드바 — 탭별 필터 선택값 요약
# ════════════════════════════════════════════════════════════════
_DEFAULT_CHOICES = {"Company Total", "All"}


def _is_default(item: tuple) -> bool:
    """(라벨, 값[, 기본값]) — 기본값을 주지 않으면 Company Total / All을 기본으로 본다."""
    value = str(item[1])
    return value == str(item[2]) if len(item) > 2 else value in _DEFAULT_CHOICES


def _filters_html(selections: dict) -> str:
    rows = []
    for tab_key, _ in _TABS:
        items = selections.get(tab_key)
        if not items:
            continue
        values = " · ".join(
            f'<b class="{"is-default" if _is_default(item) else "is-set"}"'
            f' title="{escape(str(item[0]))}">{escape(str(item[1]))}</b>'
            for item in items
        )
        rows.append(
            f'<div class="sidebar-filter-row">'
            f'<em>{escape(t(tab_key))}</em><span>{values}</span></div>'
        )
    if not rows:
        return ""
    return (
        f'<div class="sidebar-period sidebar-filters">'
        f'<strong>{t("selected_filters")}</strong>{"".join(rows)}</div>'
    )


_filters_box.markdown(_filters_html(ctx.selections), unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════
# 7. HTML Export · Footer
# ════════════════════════════════════════════════════════════════
st.divider()

_col_export, _ = st.columns([1, 3])

with _col_export:
    st.download_button(
        label=t("download_html_report"),
        data=html_report.build().encode("utf-8"),
        file_name=(
            f"VNB_Walk_Analysis_{year}_{quarter}_"
            f"{display_currency}_{language}.html"
        ),
        mime="text/html",
        help=t("html_export_help"),
        type="primary",
        use_container_width=True,
    )

render_footer(t)
