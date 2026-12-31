"""Styled KPI card rendering components for the healthcare dashboard."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st


def format_inr(value: float | int | None) -> str:
    if value is None:
        return "N/A"
    return f"₹{float(value):,.2f}"


def format_num(value: float | int | None, decimals: int = 0) -> str:
    if value is None:
        return "N/A"
    if decimals == 0:
        return f"{int(round(float(value))):,}"
    return f"{float(value):,.{decimals}f}"


def format_pct(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{float(value):.2f}%"


def render_kpi_card(
    label: str,
    value: str,
    subtitle: str = "",
    accent: str = "#0F766E",
    help_text: str = "",
) -> None:
    """Render a crisp single healthcare KPI card with subtle left accent bar."""
    safe_label = html.escape(label)
    safe_value = html.escape(value)
    safe_sub = html.escape(subtitle)
    title_attr = f' title="{html.escape(help_text)}"' if help_text else ""
    st.markdown(
        f"""
        <div class="hc-kpi-card" style="border-left: 4px solid {accent};"{title_attr}>
            <div class="hc-kpi-label">{safe_label}</div>
            <div class="hc-kpi-value">{safe_value}</div>
            <div class="hc-kpi-sub">{safe_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_grid(cards: list[dict[str, Any]], columns_per_row: int = 5) -> None:
    """Render a responsive grid of KPI cards."""
    if not cards:
        return
    for i in range(0, len(cards), columns_per_row):
        row = cards[i : i + columns_per_row]
        cols = st.columns(columns_per_row)
        for col, card in zip(cols, row):
            with col:
                render_kpi_card(
                    label=str(card.get("label", "")),
                    value=str(card.get("value", "N/A")),
                    subtitle=str(card.get("subtitle", "")),
                    accent=str(card.get("accent", "#0F766E")),
                    help_text=str(card.get("help", "")),
                )
