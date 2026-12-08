"""Chart helpers. One palette, fixed series order, one y-axis per chart."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
CRITICAL = "#dc3c3d"
SEQUENTIAL = [[0.0, "#cce3fd"], [0.5, "#519ced"], [1.0, "#0e3d7e"]]
DIVERGING = [[0.0, CRITICAL], [0.5, "#efefef"], [1.0, BLUE]]
SIZE_COLOURS = {"smb": BLUE, "mid_market": ORANGE, "enterprise": AQUA}
LABELS = {"smb": "SMB", "mid_market": "Mid-market", "enterprise": "Enterprise"}


def show(figure: go.Figure, height: int = 340, legend: bool = False, key: str | None = None) -> None:
    figure.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), plot_bgcolor="white", paper_bgcolor="white",
        font=dict(family="system-ui, Segoe UI, sans-serif", color=MUTED, size=12),
        showlegend=legend, legend=dict(orientation="h", y=1.12, x=0), hoverlabel=dict(bgcolor="white"),
    )
    figure.update_xaxes(gridcolor=GRID, zerolinecolor="#c2c2c2", automargin=True)
    figure.update_yaxes(gridcolor=GRID, zerolinecolor="#c2c2c2", automargin=True)
    st.plotly_chart(figure, width="stretch", theme=None, key=key, config={"displayModeBar": False})


def bars(labels, values, text=None, colour=BLUE) -> go.Figure:
    """Horizontal bars, first item on top."""
    figure = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker_color=colour, text=text,
                              textposition="auto", marker_cornerradius=4))
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_layout(bargap=0.35)
    return figure


def line(x, series: list[tuple[str, object, str]], dash: dict | None = None) -> go.Figure:
    figure = go.Figure()
    for name, y, colour in series:
        figure.add_scatter(x=x, y=y, name=name, mode="lines", line=dict(width=2, color=colour,
                                                                         dash=(dash or {}).get(name, "solid")))
    figure.update_layout(hovermode="x unified")
    return figure


def calibration(table, label: str = "Observed", money: bool = False) -> go.Figure:
    top = float(max(table.predicted.max(), table.observed.max())) * 1.05
    figure = go.Figure()
    figure.add_scatter(x=[0, top], y=[0, top], mode="lines", name="Perfect calibration",
                       line=dict(color="#c2c2c2", dash="dash", width=1))
    figure.add_scatter(x=table.predicted, y=table.observed, mode="lines+markers", name=label,
                       line=dict(color=BLUE, width=2), marker=dict(size=8))
    fmt = "$,.0f" if money else ".0%"
    figure.update_xaxes(title="Predicted", tickformat=fmt)
    figure.update_yaxes(title="Observed", tickformat=fmt)
    return figure
