"""Charts for the M2 review page. They only draw: every number comes from a table.

Night is always blue and day is always orange. Bars start at zero. No chart has
two scales on one axis.
"""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from nightowl.unit_economics import IDLE

NIGHT = "#257de0"
DAY = "#f47230"
SECOND_METHOD = "#00b894"
COST = "#ec4647"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
# Light to dark blue, for the refund table.
BLUES = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced"]

FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
BAR = {"cornerradius": 4}
RUPEES = "₹%{y:,.2f}"


def _style(fig: go.Figure, height: int, x_title: str = "", y_title: str = "") -> go.Figure:
    """One look for every chart."""
    fig.update_layout(
        height=height,
        margin={"l": 60, "r": 30, "t": 40, "b": 50},
        font={"family": FONT, "size": 13, "color": TEXT},
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0, "xanchor": "left"},
        bargap=0.45,
        bargroupgap=0.08,
    )
    axis = {"gridcolor": GRID, "zeroline": False, "tickfont": {"color": MUTED}}
    fig.update_xaxes(**axis, automargin=True)
    fig.update_yaxes(**axis, automargin=True)
    if x_title:
        fig.update_xaxes(title_text=x_title)
    if y_title:
        fig.update_yaxes(title_text=y_title)
    return fig


def margin_steps(total: pd.DataFrame) -> go.Figure:
    """How one night order goes from goods margin to a loss."""
    row = total.iloc[0]
    steps = [
        ("Goods margin", row["goods_margin_per_order"], "relative"),
        ("Delivery fee", row["delivery_fee_per_order"], "relative"),
        ("Rider", -row["rider_cost_per_order"], "relative"),
        ("Packaging", -row["packaging_cost_per_order"], "relative"),
        ("Direct contribution", row["direct_contribution_per_order"], "total"),
        ("Store cost", -row["store_cost_per_order"], "relative"),
        ("Margin", row["margin_per_order"], "total"),
    ]
    names, values, kinds = zip(*steps, strict=True)
    fig = go.Figure(
        go.Waterfall(
            x=list(names),
            y=[float(value) for value in values],
            measure=list(kinds),
            text=[f"{value:,.2f}" for value in values],
            textposition="outside",
            cliponaxis=False,
            increasing={"marker": {"color": NIGHT}},
            decreasing={"marker": {"color": COST}},
            totals={"marker": {"color": MUTED}},
            connector={"line": {"color": MUTED, "width": 1}},
            hovertemplate="%{x}: ₹%{text}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line={"color": TEXT, "width": 1})
    _style(fig, 380, y_title="₹ per night order")
    fig.update_layout(waterfallgap=0.5)
    return fig.update_xaxes(showgrid=False)


def city_margins(ranges: pd.DataFrame) -> go.Figure:
    """Margin per order in each city, with the range from resampling nights."""
    rows = ranges[
        (ranges["resampled_by"] == "night") & ~ranges["measure"].str.contains(" minus ")
    ].sort_values("margin_per_order")
    value = rows["margin_per_order"]
    fig = go.Figure(
        go.Scatter(
            x=value.tolist(),
            y=rows["measure"].tolist(),
            mode="markers+text",
            text=[f"{v:,.2f}" for v in value],
            textposition="top center",
            marker={"size": 11, "color": NIGHT},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": (rows["high"] - value).tolist(),
                "arrayminus": (value - rows["low"]).tolist(),
                "color": NIGHT,
                "thickness": 2,
                "width": 5,
            },
            customdata=rows[["low", "high"]].to_numpy().tolist(),
            hovertemplate="%{y}: ₹%{x:.2f}<br>95% range %{customdata[0]:.2f} to "
            "%{customdata[1]:.2f}<extra></extra>",
        )
    )
    _zero_line(fig, "Break-even, 0")
    _style(fig, 320, x_title="Margin, ₹ per night order")
    # Room above the top city, so that its label is not cut off.
    return fig.update_yaxes(range=[-0.5, len(rows) - 0.4])


def _zero_line(fig: go.Figure, label: str) -> None:
    line = {"color": MUTED, "width": 1.5, "dash": "dash"}
    fig.add_vline(x=0, line=line, annotation_text=label, annotation_position="top")


def weekly_margins(weeks: pd.DataFrame) -> go.Figure:
    """One panel for each city, all on the same scale."""
    cities = weeks.groupby("city")["margin"].sum().sort_values(ascending=False).index
    fig = make_subplots(
        rows=1, cols=len(cities), shared_yaxes=True, subplot_titles=list(cities), column_titles=None
    )
    for column, city in enumerate(cities, start=1):
        rows = weeks[weeks["city"] == city]
        fig.add_trace(
            go.Scatter(
                x=rows["week"].tolist(),
                y=rows["margin_per_order"].tolist(),
                mode="lines+markers",
                line={"color": NIGHT, "width": 2},
                marker={"size": 8},
                name=city,
                showlegend=False,
                hovertemplate=f"{city}, week %{{x}}: {RUPEES}<extra></extra>",
            ),
            row=1,
            col=column,
        )
    fig.add_hline(y=0, line={"color": MUTED, "width": 1.5, "dash": "dash"})
    _style(fig, 340, x_title="Week")
    fig.update_xaxes(dtick=2, showgrid=False)
    fig.update_yaxes(title_text="Margin, ₹ per night order", row=1, col=1)
    return fig


def hour_margins(hours: pd.DataFrame) -> go.Figure:
    """The same loss, shared over the hours in two ways."""
    rows = hours[hours["hour_band"] != IDLE]
    fig = go.Figure()
    for column, name, colour in (
        ("official_margin_per_order", "Official: shared by order", NIGHT),
        ("equal_hours_margin_per_order", "Sensitivity: equal hours", SECOND_METHOD),
    ):
        fig.add_bar(
            x=[f"{band}:00" for band in rows["hour_band"]],
            y=rows[column].tolist(),
            name=name,
            marker={"color": colour, **BAR},
            text=[f"{value:,.2f}" for value in rows[column]],
            textposition="outside",
            cliponaxis=False,
            hovertemplate=f"%{{x}}, {name}: {RUPEES}<extra></extra>",
        )
    fig.add_hline(y=0, line={"color": TEXT, "width": 1})
    _style(fig, 380, x_title="Order hour", y_title="Margin, ₹ per night order")
    fig.update_layout(bargap=0.65)
    return fig.update_xaxes(type="category", showgrid=False)


def volume(break_even: pd.DataFrame) -> go.Figure:
    """Orders each store gets beside the orders it needs."""
    rows = break_even[break_even["city"] != "All"].sort_values("orders_per_store_night")
    cities = rows["city"].tolist()
    fig = go.Figure()
    fig.add_bar(
        x=rows["orders_per_store_night"].tolist(),
        y=cities,
        orientation="h",
        name="Orders per store per night",
        marker={"color": NIGHT, **BAR},
        text=[f"{value:.1f}" for value in rows["orders_per_store_night"]],
        textposition="inside",
        insidetextfont={"color": "#ffffff"},
        hovertemplate="%{y}: %{x:.1f} orders<extra></extra>",
    )
    fig.add_scatter(
        x=rows["break_even_orders"].tolist(),
        y=cities,
        mode="markers+text",
        name="Needed to break even",
        marker={"color": TEXT, "size": 11, "symbol": "diamond"},
        text=[f"{value:.1f}" for value in rows["break_even_orders"]],
        textposition="middle right",
        hovertemplate="%{y} needs %{x:.1f}<extra></extra>",
    )
    _style(fig, 320, x_title="Orders per store per night")
    fig.update_yaxes(showgrid=False)
    return fig.update_xaxes(rangemode="tozero")


def store_margins(stores: pd.DataFrame) -> go.Figure:
    rows = stores.sort_values("margin_per_order")
    fig = go.Figure(
        go.Bar(
            x=rows["margin_per_order"].tolist(),
            y=(rows["city"] + " " + rows["store_id"]).tolist(),
            orientation="h",
            marker={"color": NIGHT, **BAR},
            text=[f"{value:,.2f}" for value in rows["margin_per_order"]],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: ₹%{x:,.2f}<extra></extra>",
        )
    )
    _zero_line(fig, "Break-even, 0")
    _style(fig, 130 + 26 * len(rows), x_title="Margin, ₹ per night order")
    fig.update_yaxes(showgrid=False)
    return fig.update_layout(margin={"l": 150, "r": 60})


def orders_by_hour(hours: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for period, colour in (("night", NIGHT), ("day", DAY)):
        rows = hours[hours["period"] == period]
        fig.add_bar(
            x=rows["hour"].tolist(),
            y=rows["orders"].tolist(),
            name=period.capitalize(),
            marker={"color": colour, **BAR},
            hovertemplate="%{x}:00: %{y:,} orders<extra></extra>",
        )
    _style(fig, 320, x_title="Order hour", y_title="Orders since launch")
    fig.update_layout(barmode="overlay", bargap=0.25)
    return fig.update_xaxes(dtick=2, showgrid=False)


def weekly_orders(weeks: pd.DataFrame) -> go.Figure:
    """An index, because day has about five times as many orders as night."""
    fig = go.Figure()
    for period, colour in (("night", NIGHT), ("day", DAY)):
        rows = weeks[weeks["period"] == period]
        fig.add_scatter(
            x=rows["week"].tolist(),
            y=rows["index_first_week_100"].tolist(),
            mode="lines+markers",
            name=period.capitalize(),
            line={"color": colour, "width": 2},
            marker={"size": 8},
            customdata=rows["orders"].tolist(),
            hovertemplate="Week %{x}: %{y:.1f} (%{customdata:,} orders)<extra></extra>",
        )
    _style(fig, 320, x_title="Week", y_title="Orders, first week = 100")
    return fig.update_xaxes(dtick=1, showgrid=False)


def service_speed(service: pd.DataFrame) -> go.Figure:
    """On-time beside the same two time limits for night and day."""
    measures = {
        "on_time_pct": "Within its own promise",
        "within_10_pct": "Within 10 minutes",
        "within_15_pct": "Within 15 minutes",
    }
    rows = service[service["city"] == "All"].set_index("period")
    fig = go.Figure()
    for period, colour in (("night", NIGHT), ("day", DAY)):
        values = [float(rows.loc[period, name]) for name in measures]
        fig.add_bar(
            x=list(measures.values()),
            y=values,
            name=f"{period.capitalize()} (promise {rows.loc[period, 'promised_minutes']} min)",
            marker={"color": colour, **BAR},
            text=[f"{value:.1f}%" for value in values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{x}: %{y:.2f}%<extra></extra>",
        )
    _style(fig, 340, y_title="% of orders")
    fig.update_layout(bargap=0.65)
    fig.update_xaxes(showgrid=False)
    return fig.update_yaxes(range=[0, 108], tickvals=[0, 25, 50, 75, 100])


def refund_rates(bands: pd.DataFrame) -> go.Figure:
    """Refund rate by city and hour of the order. Each cell shows its own number."""
    rates = bands[bands["orders"] > 0].pivot(
        index="city", columns="hour_band", values="refund_rate_pct"
    )
    fig = go.Figure(
        go.Heatmap(
            x=list(rates.columns),
            y=list(rates.index),
            z=[[None if pd.isna(v) else float(v) for v in row] for row in rates.to_numpy()],
            colorscale=BLUES,
            xgap=2,
            ygap=2,
            texttemplate="%{z:.1f}",
            textfont={"color": TEXT},
            colorbar={"title": {"text": "% of value"}, "thickness": 12, "outlinewidth": 0},
            hovertemplate="%{y}, %{x}: %{z:.2f}%<extra></extra>",
        )
    )
    _style(fig, 300, x_title="Order hour")
    fig.update_xaxes(type="category", showgrid=False)
    return fig.update_yaxes(showgrid=False, autorange="reversed")
