"""Plotly figures shared by the two analytical views."""

from html import escape

import pandas as pd
import plotly.graph_objects as go

TEAL = "#2AC6AC"
RED = "#F27886"
PALETTE = [TEAL, "#648CF9", "#AD91F6", "#F4B767", "#4DBCE5", "#E985AC", "#8293AE"]


def layout(fig, height=320):
    fig.update_layout(
        height=height,
        margin={"l": 4, "r": 4, "t": 10, "b": 8},
        showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Arial, sans-serif", "size": 13},
        hoverlabel={"bgcolor": "#192A40", "font_color": "white", "bordercolor": "#43546A"},
        separators=".,",
    )
    return fig


def allocation(holdings, group):
    values = holdings.groupby(group).value.sum().sort_values(ascending=False)
    count = len(values)
    if count > 7:
        values = pd.concat([values.iloc[:6], pd.Series({"Remaining": values.iloc[6:].sum()})])
    labels = [escape(str(name)) for name in values.index]
    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values.values,
            hole=0.76,
            sort=False,
            direction="clockwise",
            domain={"x": [0, 0.49], "y": [0, 1]},
            textinfo="none",
            marker={"colors": PALETTE, "line": {"width": 2, "color": "rgba(0,0,0,.22)"}},
            hovertemplate="<b>%{label}</b><br>$%{value:,.2f} · %{percent:.1%}<extra></extra>",
        )
    )
    fig.add_annotation(
        x=0.245,
        y=0.5,
        text=f"<span style='font-size:26px'><b>{count}</b></span><br>{'Stocks' if group == 'symbol' else 'Sectors'}",
        showarrow=False,
        xanchor="center",
        yanchor="middle",
    )
    for i, (label, value) in enumerate(zip(labels, values)):
        y = 0.5 + ((len(labels) - 1) / 2 - i) * 0.13
        name = escape(str(values.index[i])[:15] + "…") if len(label) > 16 else label
        fig.add_annotation(
            x=0.52,
            y=y,
            text=f"<span style='color:{PALETTE[i]}'>●</span>  {name}",
            xanchor="left",
            yanchor="middle",
            showarrow=False,
        )
        fig.add_annotation(
            x=1,
            y=y,
            text=f"<b>{value / values.sum():.1%}</b>",
            xanchor="right",
            yanchor="middle",
            showarrow=False,
        )
    return layout(fig)


def performance_bars(holdings, mode):
    key = "return" if mode == "Return" else "gain"
    series = holdings[key].dropna().sort_values()
    if len(series) > 16:
        series = pd.concat([series.head(8), series.tail(8)])
    labels = [f"{v:+.1%}" if key == "return" else f"{v:+,.2f}" for v in series]
    fig = go.Figure(
        go.Bar(
            x=series,
            y=series.index,
            orientation="h",
            text=labels,
            textposition="outside",
            textfont={"size": 12},
            cliponaxis=False,
            marker={"color": [TEAL if v >= 0 else RED for v in series], "cornerradius": 3},
            hovertemplate="<b>%{y}</b>  %{text}<extra></extra>",
        )
    )
    fig = layout(fig)
    fig.update_layout(bargap=0.36, margin={"l": 0, "r": 65, "t": 4, "b": 4})
    fig.update_yaxes(type="category", automargin=True, showgrid=False, tickfont_size=11)
    low = min(0, series.min()) if not series.empty else 0
    high = max(0, series.max()) if not series.empty else 0
    fig.update_xaxes(
        visible=False, range=[low - (high - low) * 0.21 if low < 0 else 0, high or 0.001]
    )
    return fig


def trend(history, show_spy):
    fig = go.Figure()
    for col, color, dash in zip(history, [TEAL, "#8596B4", "#8F89FB"], ["solid", "dot", "solid"]):
        if not show_spy and col == "S&P 500 (SPY)":
            continue
        fig.add_trace(
            go.Scatter(
                x=history.index,
                y=history[col],
                name=col,
                mode="lines" if len(history) > 1 else "markers",
                line={
                    "color": color,
                    "width": 2.4 if col == "Portfolio value" else 1.8,
                    "dash": dash,
                },
                hovertemplate="%{y:$,.2f}<extra></extra>",
            )
        )
    layout(fig, 385)
    fig.update_layout(
        hovermode="x unified",
        showlegend=True,
        legend={"orientation": "h", "y": 1.14, "x": 0},
        margin={"l": 5, "r": 12, "b": 12, "t": 42},
    )
    fig.update_yaxes(
        tickprefix="$", gridcolor="rgba(135,155,185,.18)", automargin=True, zeroline=False
    )
    fig.update_xaxes(showgrid=False, automargin=True, hoverformat="%b %d, %Y")
    return fig
