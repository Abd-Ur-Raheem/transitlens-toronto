"""TransitLens Toronto: interactive analytics on the PostgreSQL Gold layer."""
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import psycopg
import streamlit as st
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv(Path(__file__).resolve().parent / ".env")

MODES = ["subway", "bus", "streetcar"]
COLORS = {"Subway": "#D75555", "Bus": "#387AB7", "Streetcar": "#249A86"}

st.set_page_config(
    page_title="TransitLens Toronto",
    page_icon="🚇",
    layout="wide",
)

def connect():
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=int(os.getenv("PGPORT", "5433")),
        dbname="transit",
        user="transit",
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=10,
        row_factory=dict_row,
    )


def fetch(conn, sql, params=()):
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        return pd.DataFrame(cursor.fetchall(), columns=[
            field.name for field in cursor.description
        ])


@st.cache_data(ttl=120, show_spinner=False)
def bounds():
    with connect() as conn:
        return fetch(conn, """
            SELECT MIN(incident_date) AS earliest,
                   MAX(incident_date) AS latest,
                   COUNT(*) FILTER (WHERE incident_date IS NULL) AS undated
            FROM analytics.fct_delays
        """).iloc[0].to_dict()


@st.cache_data(ttl=120, show_spinner="Querying the analytics warehouse...")
def load_summaries(start, end, modes):
    # Every query uses the same filtered fact table and bound parameters.
    # A read-only repeatable-read transaction keeps the charts consistent.
    cte = """
        WITH filtered AS (
            SELECT f.mode, f.incident_date, f.incident_time,
                   f.delay_minutes, f.is_long_delay, f.incident_code,
                   r.route_label
            FROM analytics.fct_delays f
            JOIN analytics.dim_routes r USING (route_key)
            WHERE f.incident_date BETWEEN %s AND %s
              AND f.mode = ANY(%s)
        )
    """
    params = (start, end, list(modes))
    with connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")

        kpis = fetch(conn, cte + """
            SELECT COUNT(*) AS incidents,
                   COUNT(delay_minutes) AS valid_durations,
                   SUM(delay_minutes) AS total_minutes,
                   AVG(delay_minutes) AS avg_minutes,
                   COUNT(*) FILTER (WHERE is_long_delay) AS long_delays
            FROM filtered
        """, params).iloc[0].to_dict()

        monthly = fetch(conn, cte + """
            SELECT DATE_TRUNC('month', incident_date)::date AS month,
                   mode, COUNT(*) AS incidents
            FROM filtered
            GROUP BY 1, 2 ORDER BY 1, 2
        """, params)

        by_mode = fetch(conn, cte + """
            SELECT mode, COUNT(*) AS incidents
            FROM filtered GROUP BY mode ORDER BY incidents DESC
        """, params)

        routes = fetch(conn, cte + """
            SELECT mode, route_label AS route, COUNT(*) AS incidents,
                   COUNT(delay_minutes) AS valid_durations,
                   ROUND(AVG(delay_minutes), 2) AS avg_minutes
            FROM filtered
            WHERE route_label <> 'UNKNOWN ROUTE'
            GROUP BY mode, route_label
            ORDER BY incidents DESC, mode, route_label
        """, params)

        hours = fetch(conn, cte + """
            SELECT EXTRACT(HOUR FROM incident_time)::int AS hour,
                   mode, COUNT(*) AS incidents
            FROM filtered
            WHERE incident_time < TIME '24:00'
            GROUP BY 1, 2 ORDER BY 1, 2
        """, params)

        causes = fetch(conn, cte + """
            SELECT mode, incident_code, COUNT(*) AS incidents,
                   ROUND(AVG(delay_minutes), 2) AS avg_minutes
            FROM filtered
            WHERE incident_code IS NOT NULL
            GROUP BY mode, incident_code
            ORDER BY incidents DESC, mode, incident_code
            LIMIT 15
        """, params)

    for frame in (monthly, by_mode, routes, hours, causes):
        frame["mode"] = frame["mode"].str.title()
    routes["route_display"] = routes["mode"] + " · " + routes["route"]
    return kpis, monthly, by_mode, routes, hours, causes


def render_chart(fig, height=350):
    fig.update_layout(
        height=height,
        margin=dict(l=5, r=5, t=15, b=5),
        legend_title_text="",
    )
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def number(value):
    return "—" if pd.isna(value) else f"{value:,.0f}"


st.title("TransitLens Toronto")
st.caption("Historical TTC delay analytics · Subway, bus and streetcar")

with st.sidebar:
    st.header("Filters")
    if st.button("Refresh warehouse data", width="stretch"):
        st.cache_data.clear()

try:
    limits = bounds()
except (psycopg.Error, KeyError):
    st.error("Cannot connect to the analytics warehouse. Make sure PostgreSQL is running, .env exists, and dbt build has succeeded.")
    st.stop()

if pd.isna(limits["earliest"]) or pd.isna(limits["latest"]):
    st.warning("No dated incidents are available. Load the full datasets and run dbt build first.")
    st.stop()

with st.sidebar:
    selected_modes = st.multiselect(
        "Transport mode", MODES, default=MODES, format_func=str.title
    )
    selected_dates = st.date_input(
        "Incident date range",
        value=(limits["earliest"], limits["latest"]),
        min_value=limits["earliest"],
        max_value=limits["latest"],
    )
    st.divider()
    st.caption("Source: City of Toronto Open Data / TTC. Updated monthly.")

if not selected_modes:
    st.info("Select at least one transport mode.")
    st.stop()
if not isinstance(selected_dates, tuple) or len(selected_dates) != 2:
    st.info("Choose both a start date and an end date.")
    st.stop()

try:
    kpis, monthly, by_mode, routes, hours, causes = load_summaries(
        selected_dates[0], selected_dates[1], tuple(selected_modes)
    )
except psycopg.Error:
    st.error("The warehouse query failed. Check that the analytics tables exist, then retry.")
    st.stop()

st.caption(
    f"Latest incident date in warehouse: {limits['latest']:%b %d, %Y} · "
    f"{limits['undated']:,} undated records excluded by date filters."
)

if not kpis["incidents"]:
    st.info("No incidents match these filters.")
    st.stop()

average = kpis["avg_minutes"]
valid = kpis["valid_durations"]
long_delays = kpis["long_delays"]

for column, label, value in zip(
    st.columns(5),
    ["Reported incidents", "Total reported minutes", "Mean reported duration",
     "Long delays (15+ min)", "Duration coverage"],
    [number(kpis["incidents"]), number(kpis["total_minutes"]),
     "—" if pd.isna(average) else f"{float(average):,.1f} min",
     number(long_delays), f"{valid / kpis['incidents']:.1%}"],
):
    with column:
        with st.container(border=True):
            st.metric(label, value)

st.subheader("Incident trend")
with st.container(border=True):
    render_chart(px.line(
        monthly, x="month", y="incidents", color="mode",
        markers=True, color_discrete_map=COLORS,
        labels={"month": "Month", "incidents": "Reported incidents", "mode": "Mode"},
    ), 365)

left, right = st.columns([1, 1.5])
with left:
    with st.container(border=True):
        st.subheader("Incidents by mode")
        render_chart(px.bar(
            by_mode, x="mode", y="incidents", color="mode",
            color_discrete_map=COLORS, labels={"mode": "Mode", "incidents": "Incidents"},
        ).update_layout(showlegend=False))
with right:
    with st.container(border=True):
        st.subheader("Most reported routes")
        if routes.empty:
            st.info("No named routes match this selection.")
        else:
            render_chart(px.bar(
                routes.head(12), x="incidents", y="route_display", color="mode",
                orientation="h", color_discrete_map=COLORS,
                labels={"route_display": "Route", "incidents": "Reported incidents"},
            ).update_yaxes(categoryorder="total ascending"), 410)
            st.download_button(
                "Download filtered route summary (CSV)",
                routes.drop(columns="route_display").to_csv(index=False),
                "transitlens_route_summary.csv",
                mime="text/csv",
            )

left, right = st.columns(2)
with left:
    with st.container(border=True):
        st.subheader("Incidents by hour")
        if hours.empty:
            st.info("No valid incident times within these filters.")
        else:
            render_chart(px.line(
                hours, x="hour", y="incidents", color="mode", markers=True,
                labels={"hour": "Hour of day", "incidents": "Reported incidents"},
                color_discrete_map=COLORS,
            ).update_xaxes(dtick=3, range=[0, 23]))
        st.caption("Records without a valid time (00:00–23:59) are excluded.")
with right:
    with st.container(border=True):
        st.subheader("Top reported incident codes")
        st.dataframe(
            causes.rename(columns={
                "mode": "Mode", "incident_code": "Code",
                "incidents": "Incidents", "avg_minutes": "Mean minutes",
            }),
            hide_index=True, width="stretch", height=365,
        )
        st.caption("TTC source codes are shown as published; not interpreted across modes.")

st.divider()
st.caption(
    "Metric notes: counts are reported records, not the percentage of trips delayed. "
    "Duration totals and means use valid nonnegative durations, including reported zeros. "
    "Missing durations are excluded from duration measures. The 15-minute threshold "
    "is a project-defined analytical cutoff. Daily and route metrics are not normalized "
    "by passenger volume or number of scheduled trips."
)
st.caption(
    "Independent portfolio project · [Subway data](https://open.toronto.ca/dataset/ttc-subway-delay-data/) · "
    "[Bus data](https://open.toronto.ca/dataset/ttc-bus-delay-data/) · "
    "[Streetcar data](https://open.toronto.ca/dataset/ttc-streetcar-delay-data/)"
)
