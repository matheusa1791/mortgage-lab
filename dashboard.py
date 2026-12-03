"""Presentation helpers shared by the dashboard views."""

import pandas as pd
import plotly.graph_objects as go

from mortgage import Projection

NAVY = "#132541"
BLUE = "#2357c6"
CYAN = "#17879e"
MUTED = "#536786"
GRID = "#e7edf7"


def euro(value: float, decimals: int = 2) -> str:
    return f"{'−' if value < 0 else ''}€{abs(value):,.{decimals}f}"


def duration(months: int) -> str:
    years, remainder = divmod(months, 12)
    return " ".join(
        [part for part in (f"{years}y" if years else "", f"{remainder}m" if remainder else "") if part]
    ) or "0m"


def balance_chart(series: dict[str, Projection]) -> go.Figure:
    figure = go.Figure()
    styles = [(BLUE, "solid"), (CYAN, "dash"), ("#7654a1", "dot")]
    for (name, projection), (colour, dash) in zip(series.items(), styles, strict=False):
        x = [0] + [row.month for row in projection.schedule]
        y = [projection.schedule[0].opening_balance] + [
            row.closing_balance for row in projection.schedule
        ]
        figure.add_scatter(
            name=name, x=x, y=y, mode="lines", line=dict(color=colour, dash=dash, width=3),
            fill="tozeroy" if len(series) == 1 else None, fillcolor="rgba(35,87,198,0.10)",
            hovertemplate="Month %{x} · €%{y:,.2f}<extra>%{fullData.name}</extra>",
        )
    max_months = max(projection.months for projection in series.values())
    step = next(step for step in (1, 3, 6, 12, 24, 60, 120) if max_months / step <= 7)
    ticks = list(range(0, max_months + 1, step))
    figure.update_layout(
        height=269, margin=dict(l=8, r=16, t=10, b=35), hovermode="x unified",
        paper_bgcolor="white", plot_bgcolor="white",
        font=dict(color=MUTED, size=12, family="DM Sans, sans-serif"),
        showlegend=len(series) > 1, legend=dict(orientation="h", y=-0.28),
        xaxis=dict(
            title=dict(text="Time from drawdown", font=dict(size=12)),
            tickvals=ticks, ticktext=[duration(tick) if tick else "Start" for tick in ticks],
            showgrid=False, fixedrange=True, automargin=True, ticklabelstandoff=6,
        ),
        yaxis=dict(tickprefix="€", tickformat="~s", gridcolor=GRID, rangemode="tozero",
                   zerolinecolor=GRID, fixedrange=True, automargin=True, ticklabelstandoff=7),
    )
    if len(series) > 1:
        figure.update_layout(height=335, margin=dict(l=8, r=16, t=10, b=65))
    return figure


def breakdown_chart(principal: float, interest: float) -> go.Figure:
    figure = go.Figure(go.Pie(
        labels=["Principal", "Interest"], values=[principal, interest], sort=False,
        hole=0.76, textinfo="none", marker=dict(colors=[NAVY, "#87afff"]),
        hovertemplate="%{label} · €%{value:,.2f} (%{percent})<extra></extra>",
    ))
    figure.update_layout(
        height=198, showlegend=False, margin=dict(l=4, r=4, t=4, b=4),
        paper_bgcolor="white", font=dict(family="DM Sans, sans-serif"),
        annotations=[dict(text=f"<b>{euro(principal + interest, 0)}</b><br>Total repaid",
                          showarrow=False, font=dict(size=15, color=NAVY))],
    )
    return figure


def schedule_frame(projection: Projection) -> pd.DataFrame:
    return pd.DataFrame([
        {
            "Month": row.month,
            "Rate (%)": row.annual_rate,
            "Opening balance (€)": row.opening_balance,
            "Scheduled (€)": row.scheduled_payment,
            "Overpayment (€)": row.overpayment,
            "Payment (€)": row.payment,
            "Principal (€)": row.principal,
            "Interest (€)": row.interest,
            "Closing balance (€)": row.closing_balance,
        }
        for row in projection.schedule
    ])
