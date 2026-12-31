"""Standardized data table & CSV download helpers."""

from __future__ import annotations

import pandas as pd
import streamlit as st


def render_table_with_download(
    df: pd.DataFrame,
    title: str,
    download_filename: str,
    key_prefix: str,
    height: int = 340,
    caption: str = "",
) -> None:
    """Display a responsive DataFrame alongside a one-click CSV export button."""
    head_col, btn_col = st.columns([4, 1])
    with head_col:
        st.markdown(f"**{title}** ({len(df):,} rows)")
        if caption:
            st.caption(caption)
    with btn_col:
        csv_bytes = df.to_csv(index=False).encode("utf-8") if df is not None and not df.empty else b""
        st.download_button(
            label="Download CSV",
            data=csv_bytes,
            file_name=download_filename,
            mime="text/csv",
            key=f"dl_{key_prefix}",
            disabled=(df is None or df.empty),
            width="stretch",
        )
    if df is None or df.empty:
        st.info("No records match the current filter selection.")
    else:
        st.dataframe(df, width="stretch", hide_index=True, height=height)
