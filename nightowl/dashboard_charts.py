"""Charts of the dashboard pages. They only draw: every number and label is given to them.

Night is blue and day is orange, as in the M2 charts. Each chart has one scale, and every bar
starts at zero and carries its value. Text and grid colours are left to Streamlit, so that the
charts can be read in light and in dark mode.
"""

from itertools import accumulate

import plotly.graph_objects as go

from nightowl import dashboard
from nightowl.charts import BAR, NIGHT

DAY = "#e0631f"  # darker than the orange of M2, to stand out more on white
LOSS = "#d6336c"
MIXED = "#7a7f87"
LAKH = 100_000
ZERO = {"color": MIXED, "width": 1.5}
# Nothing to zoom: a finger that scrolls past a chart must not change it.
LAYOUT = {"margin": {"l": 10, "r": 10, "t": 30, "b": 10}, "dragmode": False}
CONFIG = {"displayModeBar": False}


def colour(hours: str) -> str:
    """Night is blue and day is orange. Both together are grey."""
    if hours == dashboard.ALL_HOURS:
        return MIXED
    return DAY if hours == dashboard.DAY or hours in dashboard.DAY_HOURS else NIGHT


def steps(names: list[str], values: list[float], texts: list[str], total: str) -> go.Figure:
    """What is earned, what is taken off, and what is left. The last bar is the total."""
    fig = go.Figure(
        go.Waterfall(
            x=[*names, total],
            y=[*values, sum(values)],
            measure=[*["relative"] * len(values), "total"],
            text=texts,
            textposition="outside",
            cliponaxis=False,
            increasing={"marker": {"color": NIGHT}},
            decreasing={"marker": {"color": LOSS}},
            totals={"marker": {"color": MIXED}},
            connector={"line": {"color": MIXED, "width": 1}},
            hovertemplate="%{x}: %{text}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line=ZERO)
    fig.update_layout(height=320, **LAYOUT, waterfallgap=0.45, showlegend=False)
    fig.update_yaxes(visible=False, range=_room([0, *accumulate(values)]))
    return fig.update_xaxes(showgrid=False)


def bars(
    names: list[str], values: list[float | None], texts: list[str], colours: list[str]
) -> go.Figure:
    """One bar for each name, longest names on the left. A missing value shows its word."""
    fig = go.Figure(
        go.Bar(
            x=[0.0 if value is None else value for value in values],
            y=names,
            orientation="h",
            marker={"color": colours, **BAR},
            text=texts,
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{text}<extra></extra>",
        )
    )
    known = [value for value in values if value is not None]
    fig.add_vline(x=0, line=ZERO)
    fig.update_layout(height=90 + 38 * len(names), **LAYOUT, bargap=0.4)
    fig.update_xaxes(visible=False, range=_room([0, *known]))
    return fig.update_yaxes(autorange="reversed", type="category", automargin=True, showgrid=False)


def intervals(
    names: list[str], values: list[float], texts: list[str], ranges: list[tuple[float, float]]
) -> go.Figure:
    """One dot and its range for each name. A range that includes zero settles nothing."""
    names = [name.replace(", ", "<br>") for name in names]  # two lines leave room on a phone
    fig = go.Figure(
        go.Scatter(
            x=values,
            y=names,
            customdata=texts,
            mode="markers",
            marker={"size": 9, "color": NIGHT},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": [high - value for value, (_, high) in zip(values, ranges, strict=True)],
                "arrayminus": [value - low for value, (low, _) in zip(values, ranges, strict=True)],
                "thickness": 2,
                "width": 5,
            },
            cliponaxis=False,
            hovertemplate="%{y}: %{customdata}<extra></extra>",
        )
    )
    fig.add_vline(x=0, line=ZERO)
    fig.update_layout(height=70 + 40 * len(names), **LAYOUT, showlegend=False)
    # A table beside the chart holds the exact amounts.
    lowest, highest = min(low for low, _ in ranges), max(high for _, high in ranges)
    ticks = range(int(lowest // LAKH), int(-(-highest // LAKH)) + 1)
    fig.update_xaxes(
        title_text="₹ lakh",
        tickvals=[tick * LAKH for tick in ticks],
        ticktext=[str(tick) for tick in ticks],
        range=[ticks[0] * LAKH, ticks[-1] * LAKH],
    )
    return fig.update_yaxes(autorange="reversed", type="category", automargin=True)


def weekly(
    weeks: list[int],
    values: list[float | None],
    texts: list[str],
    colour: str,
    title: str,
    ranges: list[tuple[float, float]] | None = None,
) -> go.Figure:
    """One value for each week, with its range if there is one. A missing week leaves a gap.

    The scale always includes zero, so that a small change does not look large.
    """
    known = [n for n, value in enumerate(values) if value is not None]
    ends = {known[0], known[-1]} if known else set()
    fig = go.Figure(
        go.Scatter(
            x=weeks,
            y=values,
            text=[text if n in ends else "" for n, text in enumerate(texts)],
            customdata=texts,
            textposition="top center",
            cliponaxis=False,
            mode="lines+markers+text",
            connectgaps=False,
            line={"color": colour, "width": 2},
            marker={"size": 8},
            hovertemplate="Week %{x}: %{customdata}<extra></extra>",
        )
    )
    lowest = [values[n] for n in known]
    if ranges:
        lowest = [low for low, _ in ranges]
        fig.update_traces(
            # Beside the line of the range. The last label is on the left: a phone has no room.
            textposition=["top right"] * (len(weeks) - 1) + ["bottom left"],
            error_y={
                "type": "data",
                "symmetric": False,
                "array": [high - value for value, (_, high) in zip(values, ranges, strict=True)],
                "arrayminus": [value - low for value, (low, _) in zip(values, ranges, strict=True)],
                "thickness": 1.5,
                "width": 4,
            },
        )
    if any(value < 0 for value in lowest):
        fig.add_hline(y=0, line={**ZERO, "dash": "dash"})
    fig.update_layout(height=320, **LAYOUT, showlegend=False)
    fig.update_xaxes(title_text="Week", dtick=1, range=[weeks[0] - 0.5, weeks[-1] + 0.5])
    return fig.update_yaxes(title_text=title, automargin=True, rangemode="tozero")


def outlook(
    past: tuple[list[str], list[float]],
    ahead: tuple[list[str], list[float]],
    ranges: dict[str, tuple[list[float], list[float]]],
) -> go.Figure:
    """Nights that happened, then the forecast with its ranges, the widest one first."""
    fig = go.Figure(
        go.Scatter(x=past[0], y=past[1], name="Happened", line={"color": NIGHT, "width": 2})
    )
    for n, (name, (low, high)) in enumerate(ranges.items()):
        fig.add_scatter(
            x=[*ahead[0], *reversed(ahead[0])],
            y=[*high, *reversed(low)],
            name=name,
            fill="toself",
            fillcolor=("rgba(122, 127, 135, 0.22)", "rgba(122, 127, 135, 0.35)")[n],
            line={"width": 0},
            mode="lines",
            hoverinfo="skip",
        )
    fig.add_scatter(
        x=ahead[0], y=ahead[1], name="Forecast", line={"color": MIXED, "width": 2, "dash": "dash"}
    )
    fig.update_layout(height=360, **LAYOUT, legend={"orientation": "h", "y": -0.2})
    return fig.update_yaxes(title_text="Night orders", automargin=True, rangemode="tozero")


def _room(ends: list[float]) -> list[float]:
    """A range that leaves space for the labels at both ends of the bars."""
    low, high = min(ends), max(ends)
    space = 0.28 * ((high - low) or 1)
    return [low - space if low < 0 else 0, high + space]
