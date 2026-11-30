"""
styles/plotly_theme.py
──────────────────────
모든 Plotly 차트가 공유하는 "navi" 템플릿.

차트마다 font family / 배경 / 그리드 / 제목 위치를 따로 지정하지 않고
여기 한 곳에서 관리한다. styles.plotly_theme을 import하는 순간 기본
템플릿으로 등록된다 (dashboard.py에서 한 번 import).
"""
import plotly.graph_objects as go
import plotly.io as pio

from styles.theme import PRIMARY, SUPPORT, C_WHITE

FONT_FAMILY = (
    "Pretendard, 'Pretendard Variable', Inter, 'Segoe UI', "
    "'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', sans-serif"
)

TEXT_COLOR = "#1E3442"
MUTED_TEXT = SUPPORT[3]
GRID_COLOR = "#EEF1F4"

# 범주형 시리즈 기본 색 순서 (진한 남색 대신 중간 톤 블루부터)
COLORWAY = [
    PRIMARY[3],
    "#7FC8A9",
    PRIMARY[6],
    SUPPORT[5],
    "#F2B880",
    PRIMARY[1],
    "#B9A4D6",
    SUPPORT[3],
]

pio.templates["navi"] = go.layout.Template(
    layout=go.Layout(
        font=dict(family=FONT_FAMILY, color=TEXT_COLOR, size=12),
        title=dict(
            font=dict(family=FONT_FAMILY, size=15, color=TEXT_COLOR),
            x=0,
            xanchor="left",
            xref="paper",
            pad=dict(b=6),
        ),
        paper_bgcolor=C_WHITE,
        plot_bgcolor=C_WHITE,
        colorway=COLORWAY,
        hoverlabel=dict(
            bgcolor=C_WHITE,
            bordercolor="#D5DEE5",
            font=dict(family=FONT_FAMILY, color=TEXT_COLOR, size=12),
        ),
        legend=dict(
            font=dict(size=11, color=MUTED_TEXT),
            bgcolor="rgba(0,0,0,0)",
        ),
        xaxis=dict(
            showgrid=False,
            linecolor="#DDE3E8",
            ticks="",
            tickfont=dict(size=11, color=MUTED_TEXT),
            title=dict(font=dict(size=12, color=MUTED_TEXT)),
        ),
        yaxis=dict(
            gridcolor=GRID_COLOR,
            zerolinecolor="#D5DEE5",
            ticks="",
            tickfont=dict(size=11, color=MUTED_TEXT),
            title=dict(font=dict(size=12, color=MUTED_TEXT)),
        ),
        bargap=0.3,
    )
)
pio.templates.default = "plotly_white+navi"
