"""
utils/io/periods.py — 데이터 폴더에서 분기 목록과 분기별 환율을 자동으로 찾는다.

예전에는 .env에 NAVI_CURRENT_Q / NAVI_PREVIOUS_Q / NAVI_YEAR_OPTIONS /
NAVI_CURR_FX / NAVI_PREV_FX를 분기마다 직접 고쳐야 했다. 이제는:

- 분기 목록: base_dir/YYYY/MM/outputs/<vnb-walk 파일>이 있는 분기를 자동으로 찾는다.
  새 분기 폴더를 넣기만 하면 선택지에 나타나고, 가장 최근 분기가 기본값이 된다.
  (.env의 NAVI_CURRENT_Q를 주면 그 분기를 기본값으로 쓴다.)
- 환율: base_dir/fx-rates.csv(QUARTER,FX 두 컬럼, 예: "2026 Q3,1488")에서
  선택한 분기와 전분기 환율을 찾는다. 파일이나 해당 분기 행이 없으면
  .env의 NAVI_CURR_FX / NAVI_PREV_FX 값을 쓴다.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import streamlit as st

from .config import _resolve_base, prev_quarter

logger = logging.getLogger(__name__)

_M2Q = {"03": "Q1", "06": "Q2", "09": "Q3", "12": "Q4"}


@st.cache_data(ttl=60, show_spinner=False)
def discover_quarters(base_dir: str, walk_file: str) -> list[tuple[int, str]]:
    """walk 파일이 있는 (연도, 분기) 목록을 오래된 순으로 반환한다."""
    base = Path(base_dir)
    found: list[tuple[int, str]] = []
    for walk in base.glob(f"[0-9][0-9][0-9][0-9]/[0-9][0-9]/outputs/{walk_file}"):
        month_dir = walk.parent.parent
        q = _M2Q.get(month_dir.name)
        if q:
            found.append((int(month_dir.parent.name), q))
    return sorted(found)


def available_quarters(cfg: dict) -> list[tuple[int, str]]:
    walk_file = cfg["paths"]["file_names"].get("vnb_walk", "vnb-walk.parquet")
    return discover_quarters(str(_resolve_base(cfg)), walk_file)


def default_quarter(cfg: dict, options: list[tuple[int, str]]) -> tuple[int, str] | None:
    """.env의 NAVI_CURRENT_Q가 목록에 있으면 그것, 없으면 가장 최근 분기."""
    raw = cfg.get("target_info", {}).get("current_q", "").strip()
    if raw:
        try:
            y, q = raw.split()
            pinned = (int(y), q.upper())
            if pinned in options:
                return pinned
            logger.warning("NAVI_CURRENT_Q=%r 분기 데이터가 없어 최신 분기를 사용합니다.", raw)
        except ValueError:
            logger.warning("NAVI_CURRENT_Q=%r 형식이 잘못되어 무시합니다 (예: '2026 Q3').", raw)
    return options[-1] if options else None


# ════════════════════════════════════════════════════════════════
# 환율
# ════════════════════════════════════════════════════════════════
@st.cache_data(show_spinner=False)
def _read_fx_table(path: str, _mtime: float) -> dict[str, float]:
    df = pd.read_csv(path, dtype=str)
    df.columns = [c.strip().upper() for c in df.columns]
    if not {"QUARTER", "FX"} <= set(df.columns):
        logger.warning("%s에 QUARTER, FX 컬럼이 없어 무시합니다.", path)
        return {}
    keys = df["QUARTER"].str.strip().str.upper().str.split().str.join(" ")
    values = pd.to_numeric(df["FX"], errors="coerce")
    return {k: float(v) for k, v in zip(keys, values) if pd.notna(v)}


def load_fx_rates(cfg: dict) -> dict[str, float]:
    """{"2026 Q3": 1488.0, ...} 형태로 반환. 파일이 없으면 빈 dict."""
    file_name = cfg["paths"]["file_names"].get("fx_rates", "fx-rates.csv")
    path = _resolve_base(cfg) / file_name
    if not path.exists():
        return {}
    try:
        return _read_fx_table(str(path), path.stat().st_mtime)
    except Exception as exc:  # 잘못된 파일이어도 대시보드는 계속 동작
        logger.warning("환율 파일 %s 읽기 실패: %s", path, exc)
        return {}


def quarter_fx(cfg: dict, year: int, quarter: str) -> tuple[float, float]:
    """선택 분기와 전분기의 기말 환율 (curr_fx, prev_fx)."""
    table = load_fx_rates(cfg)
    py, pq = prev_quarter(year, quarter)
    econ = cfg["economics"]
    curr = table.get(f"{year} {quarter}", econ["curr_fx"])
    prev = table.get(f"{py} {pq}", econ["prev_fx"])
    return curr, prev
