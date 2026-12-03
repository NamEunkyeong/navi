"""
utils/io/loader.py — 메인 데이터 로더.

VNB/MPF/Commission/Expense 원본 파일을 모두 읽어 dashboard.py가 바로 쓸 수
있는 형태로 조립한다(load_all_data). 캐시 무효화 키 계산은 _paths_mtime.
"""
from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from .commission import load_commission_data
from .config import prev_quarter, quarter_end_date
from .mpf import _MPF_FILES, _load_mpf_dir
from .filtered_walk import build_filtered_walk
from .vnb import BASE_SCENARIO, get_vnb_cq


def _paths_mtime(paths: dict) -> str:
    """입력 파일들의 수정 시간을 문자열로 반환 — 캐시 키용.

    파일을 덮어쓰면 키가 바뀌어 load_all_data 캐시가 자동으로 무효화된다.
    (MPF는 폴더가 아니라 폴더 안 파일 각각의 수정 시간을 본다.)
    """
    files = {k: v for k, v in paths.items() if isinstance(v, str)}
    for side in ("curr", "prev"):
        folder = paths.get(f"mpf_{side}_dir")
        for name in paths.get("mpf_files") or _MPF_FILES:
            if folder:
                files[f"mpf_{side}:{name}"] = os.path.join(folder, name)

    stamps = []
    for key, fpath in sorted(files.items()):
        try:
            stamps.append(f"{key}:{os.path.getmtime(fpath):.0f}")
        except OSError:
            stamps.append(f"{key}:0")
    return "|".join(stamps)


def _read_parquet_or_warn(path: str, label: str, columns: list[str] | None = None) -> pd.DataFrame:
    try:
        return pd.read_parquet(path)
    except FileNotFoundError:
        st.error(f"{label} 없음: {path}")
        return pd.DataFrame(columns=columns)


@st.cache_data(show_spinner=False)
def load_all_data(year: int, quarter: str, paths: dict, _mtime: str = "",
                  scenario: str = BASE_SCENARIO) -> tuple:
    """
    분기 데이터 전체 로드. _mtime은 캐시 무효화용(_paths_mtime 결과) — 파일이
    바뀌면 키가 달라져 자동으로 다시 읽는다.

    반환 순서:
    df_mpf_prev, df_mpf_curr,
    df_vnb_walk,            ← PQ prefix + walk file + CQ_TVOG + CQ (Company Total)
    df_vnb_curr,            ← CQ slice (EXPTU=1,TVOG=1,SCEN=scenario)
    df_vnb_prev,            ← PQ slice (EXPTU=1,TVOG=1,SCEN=scenario)
    df_vnb_curr_full, df_vnb_prev_full,   ← 원본 전체
    df_comm_curr, df_comm_prev,
    df_exp_curr
    """
    py, pq = prev_quarter(year, quarter)

    vnb_curr_full = _read_parquet_or_warn(paths["vnb_curr"], "당분기 VNB")
    vnb_prev_full = _read_parquet_or_warn(paths["vnb_prev"], "전분기 VNB")
    walk_file = _read_parquet_or_warn(paths["vnb_walk"], "Walk", columns=["STEP", "VNB", "ANP"])

    df_vnb_curr = get_vnb_cq(vnb_curr_full, quarter_end_date(year, quarter), scenario=scenario)
    df_vnb_prev = get_vnb_cq(vnb_prev_full, quarter_end_date(py, pq), scenario=scenario)

    # Company Total walk — 필터 탭과 같은 함수로 만들어 계산 로직을 한 곳에 둔다.
    df_vnb_walk = build_filtered_walk(vnb_prev_full, vnb_curr_full, walk_file, year, quarter,
                                      scenario=scenario)

    mpf_files = paths.get("mpf_files") or _MPF_FILES
    product_groups = _product_group_map(vnb_curr_full, vnb_prev_full)
    df_mpf_curr = _load_mpf_dir(paths["mpf_curr_dir"], mpf_files=mpf_files, product_groups=product_groups)
    df_mpf_prev = _load_mpf_dir(paths["mpf_prev_dir"], mpf_files=mpf_files, product_groups=product_groups)

    df_comm_curr, df_comm_prev = load_commission_data(paths)

    try:
        df_exp_curr = pd.read_csv(paths["expense_curr"])
    except FileNotFoundError:
        df_exp_curr = pd.DataFrame()

    return (df_mpf_prev, df_mpf_curr,
            df_vnb_walk, df_vnb_curr, df_vnb_prev, vnb_curr_full, vnb_prev_full,
            df_comm_curr, df_comm_prev, df_exp_curr)


def _product_group_map(*vnb_frames: pd.DataFrame) -> dict:
    """VNB에서 PRODUCT → PRODUCT_GROUP1 매핑 (MPF 보완용, 이미 읽은 데이터 재사용)."""
    frames = [
        df[["PRODUCT", "PRODUCT_GROUP1"]]
        for df in vnb_frames
        if {"PRODUCT", "PRODUCT_GROUP1"} <= set(df.columns)
    ]
    if not frames:
        return {}
    both = pd.concat(frames).drop_duplicates("PRODUCT")
    return both.set_index("PRODUCT")["PRODUCT_GROUP1"].to_dict()
