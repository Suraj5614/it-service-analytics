"""
IT Service Analytics Dashboard
================================
A Streamlit dashboard showing key incident metrics.

Data source: data/processed/incidents_transformed.json
(In production, this would query Snowflake directly)

Run: streamlit run dashboard/app.py
"""

import json
import os
from pathlib import Path
from datetime import datetime

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ─────────────────────────────────────────────
# PAGE CONFIG
# ─────────────────────────────────────────────
st.set_page_config(
    page_title="IT Service Analytics",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ─────────────────────────────────────────────
# CUSTOM CSS
# ─────────────────────────────────────────────
st.markdown("""
<style>
    /* Main background */
    .main { background-color: #0f1117; }
    
    /* Metric cards */
    [data-testid="metric-container"] {
        background-color: #1e2130;
        border: 1px solid #2d3147;
        border-radius: 12px;
        padding: 16px;
        margin: 4px;
    }
    
    /* Title styling */
    h1 { 
        color: #e8eaf6 !important; 
        font-size: 2rem !important;
    }
    h2, h3 { color: #c5cae9 !important; }
    
    /* Sidebar */
    [data-testid="stSidebar"] {
        background-color: #1a1d2e;
        border-right: 1px solid #2d3147;
    }
    
    /* Status badges */
    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .badge-critical { background: #ff174422; color: #ff6b6b; border: 1px solid #ff174466; }
    .badge-high     { background: #ff6b1722; color: #ffa07a; border: 1px solid #ff6b1766; }
    .badge-moderate { background: #ffd70022; color: #ffd700; border: 1px solid #ffd70066; }
    .badge-low      { background: #00ff7722; color: #00ff7f; border: 1px solid #00ff7766; }
    
    .info-box {
        background: #1e2130;
        border-left: 4px solid #5c6bc0;
        border-radius: 8px;
        padding: 16px;
        margin: 8px 0;
        color: #c5cae9;
        font-size: 0.9rem;
    }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
# DATA LOADING
# ─────────────────────────────────────────────

@st.cache_data(ttl=300)  # Cache for 5 minutes
def load_data(use_snowflake: bool = False) -> pd.DataFrame:
    """
    Load incident data.
    
    In production: connects to Snowflake.
    In demo mode: reads from processed JSON file.
    """
    
    if use_snowflake:
        # ── Real Snowflake connection ──────────────────────────
        import snowflake.connector
        from dotenv import load_dotenv
        load_dotenv()
        
        conn = snowflake.connector.connect(
            account=os.getenv("SNOWFLAKE_ACCOUNT"),
            user=os.getenv("SNOWFLAKE_USER"),
            password=os.getenv("SNOWFLAKE_PASSWORD"),
            database=os.getenv("SNOWFLAKE_DATABASE", "ITANALYTICS_DB"),
            schema=os.getenv("SNOWFLAKE_SCHEMA", "INCIDENTS"),
            warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        )
        
        query = """
            SELECT * FROM ITANALYTICS_DB.INCIDENTS.FACT_INCIDENTS
            ORDER BY OPENED_AT DESC
        """
        df = pd.read_sql(query, conn)
        conn.close()
        return df
    
    else:
        # ── Load from local processed file ─────────────────────
        data_path = Path(__file__).parent.parent / "data" / "processed" / "incidents_transformed.json"
        
        if not data_path.exists():
            st.error(
                "❌ No data found! Please run the ETL pipeline first:\n"
                "```\npython etl/run_pipeline.py\n```"
            )
            st.stop()
        
        with open(data_path) as f:
            raw = json.load(f)
        
        df = pd.DataFrame(raw["incidents"])
        
        # Type conversions
        for col in ["opened_at", "resolved_at", "closed_at"]:
            df[col] = pd.to_datetime(df[col], errors="coerce", utc=True)
        
        for col in ["priority_num", "opened_year", "opened_month", "opened_day", "opened_hour"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        
        df["resolution_hours"] = pd.to_numeric(df["resolution_hours"], errors="coerce")
        df["is_resolved"] = df["is_resolved"].map({"True": True, "False": False, True: True, False: False})
        df["is_critical"] = df["is_critical"].map({"True": True, "False": False, True: True, False: False})
        df["sla_breached"] = df["sla_breached"].map({"True": True, "False": False, True: True, False: False, "None": None})
        
        return df


# ─────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────

with st.sidebar:
    st.image("https://img.icons8.com/color/96/000000/server--v1.png", width=60)
    st.title("IT Service Analytics")
    st.caption("Incident Intelligence Platform")
    
    st.divider()
    
    # Data source toggle
    use_snowflake = st.toggle(
        "🔗 Connect to Snowflake",
        value=False,
        help="Toggle ON to query real Snowflake. Toggle OFF to use local mock data."
    )
    
    if use_snowflake:
        st.info("🔗 Using Snowflake (requires .env credentials)")
    else:
        st.success("💻 Using local mock data (no account needed)")
    
    st.divider()
    
    # Load data
    df = load_data(use_snowflake)
    
    # Filters
    st.subheader("🔍 Filters")
    
    selected_priorities = st.multiselect(
        "Priority",
        options=sorted(df["priority_label"].dropna().unique()),
        default=sorted(df["priority_label"].dropna().unique())
    )
    
    selected_categories = st.multiselect(
        "Category",
        options=sorted(df["category"].dropna().unique()),
        default=sorted(df["category"].dropna().unique())
    )
    
    selected_states = st.multiselect(
        "State",
        options=sorted(df["state"].dropna().unique()),
        default=sorted(df["state"].dropna().unique())
    )
    
    st.divider()
    st.caption(f"Last refreshed: {datetime.utcnow().strftime('%H:%M:%S')} UTC")
    
    if st.button("🔄 Refresh Data"):
        st.cache_data.clear()
        st.rerun()


# ─────────────────────────────────────────────
# APPLY FILTERS
# ─────────────────────────────────────────────

filtered_df = df.copy()
if selected_priorities:
    filtered_df = filtered_df[filtered_df["priority_label"].isin(selected_priorities)]
if selected_categories:
    filtered_df = filtered_df[filtered_df["category"].isin(selected_categories)]
if selected_states:
    filtered_df = filtered_df[filtered_df["state"].isin(selected_states)]


# ─────────────────────────────────────────────
# MAIN DASHBOARD
# ─────────────────────────────────────────────

# Header
st.markdown("# 🖥️ IT Service Analytics Dashboard")
st.caption("Real-time incident intelligence powered by ServiceNow → AWS → Snowflake")

# Pipeline info banner
st.markdown("""
<div class="info-box">
    <strong>📊 Data Pipeline:</strong> 
    ServiceNow REST API → AWS S3 (raw storage) → Python ETL (transform) → Snowflake (warehouse) → This Dashboard
    &nbsp;&nbsp;|&nbsp;&nbsp;
    <strong>🔁 Refresh:</strong> Daily batch (AWS Lambda trigger)
</div>
""", unsafe_allow_html=True)

st.divider()

# ── KPI METRICS ───────────────────────────────────────────────────
st.subheader("📈 Key Performance Indicators")

total = len(filtered_df)
resolved = filtered_df["is_resolved"].sum()
critical = filtered_df["is_critical"].sum()
open_count = (filtered_df["state"].isin(["Open", "In Progress"])).sum()
sla_breached = (filtered_df["sla_breached"] == True).sum()
avg_resolution = filtered_df["resolution_hours"].mean()
resolution_pct = (resolved / total * 100) if total > 0 else 0

col1, col2, col3, col4, col5, col6 = st.columns(6)

col1.metric(
    label="📋 Total Incidents",
    value=total,
    delta=f"{total} in dataset"
)
col2.metric(
    label="✅ Resolved",
    value=int(resolved),
    delta=f"{resolution_pct:.0f}% resolution rate"
)
col3.metric(
    label="🔴 Critical",
    value=int(critical),
    delta=f"{critical/total*100:.0f}% of total" if total else "0%",
    delta_color="inverse"
)
col4.metric(
    label="🟡 Open/In Progress",
    value=int(open_count),
    delta="Needs attention" if open_count > 0 else "All resolved",
    delta_color="inverse" if open_count > 0 else "normal"
)
col5.metric(
    label="⏱️ Avg Resolution (hrs)",
    value=f"{avg_resolution:.1f}h" if pd.notna(avg_resolution) else "N/A",
    delta="Based on resolved incidents"
)
col6.metric(
    label="🚨 SLA Breaches",
    value=int(sla_breached),
    delta=f"{sla_breached/resolved*100:.0f}% breach rate" if resolved else "0%",
    delta_color="inverse" if sla_breached > 0 else "normal"
)

st.divider()

# ── CHARTS ROW 1 ─────────────────────────────────────────────────
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Priority Distribution")
    priority_counts = (
        filtered_df.groupby(["priority_label", "priority_num"])
        .size()
        .reset_index(name="count")
        .sort_values("priority_num")
    )
    
    color_map = {
        "Critical": "#ff4444",
        "High": "#ff8844",
        "Moderate": "#ffcc44",
        "Low": "#44cc88",
        "Planning": "#4488ff"
    }
    
    fig_priority = px.bar(
        priority_counts,
        x="priority_label",
        y="count",
        color="priority_label",
        color_discrete_map=color_map,
        template="plotly_dark",
        labels={"priority_label": "Priority", "count": "Incident Count"},
    )
    fig_priority.update_layout(
        plot_bgcolor="#1e2130",
        paper_bgcolor="#1e2130",
        showlegend=False,
        margin=dict(t=20, b=20, l=20, r=20)
    )
    st.plotly_chart(fig_priority, use_container_width=True)

with col_right:
    st.subheader("Incidents by Category")
    category_counts = filtered_df["category"].value_counts().reset_index()
    category_counts.columns = ["category", "count"]
    
    fig_cat = px.pie(
        category_counts,
        names="category",
        values="count",
        hole=0.45,
        template="plotly_dark",
        color_discrete_sequence=px.colors.sequential.Viridis
    )
    fig_cat.update_layout(
        plot_bgcolor="#1e2130",
        paper_bgcolor="#1e2130",
        margin=dict(t=20, b=20, l=20, r=20),
        legend=dict(font=dict(color="#c5cae9"))
    )
    st.plotly_chart(fig_cat, use_container_width=True)

# ── CHARTS ROW 2 ─────────────────────────────────────────────────
col_left2, col_right2 = st.columns(2)

with col_left2:
    st.subheader("Incident Status Breakdown")
    state_counts = filtered_df["state"].value_counts().reset_index()
    state_counts.columns = ["state", "count"]
    
    state_colors = {
        "Resolved": "#44cc88", "Closed": "#22aa66",
        "Open": "#ff4444", "In Progress": "#ff8844",
        "On Hold": "#aaaaaa", "Cancelled": "#555555"
    }
    
    fig_state = px.bar(
        state_counts,
        x="count",
        y="state",
        orientation="h",
        color="state",
        color_discrete_map=state_colors,
        template="plotly_dark",
    )
    fig_state.update_layout(
        plot_bgcolor="#1e2130",
        paper_bgcolor="#1e2130",
        showlegend=False,
        margin=dict(t=20, b=20, l=20, r=20)
    )
    st.plotly_chart(fig_state, use_container_width=True)

with col_right2:
    st.subheader("Avg Resolution Time by Priority")
    res_df = (
        filtered_df[filtered_df["resolution_hours"].notna()]
        .groupby(["priority_label", "priority_num"])["resolution_hours"]
        .mean()
        .reset_index()
        .sort_values("priority_num")
    )
    
    fig_res = px.bar(
        res_df,
        x="priority_label",
        y="resolution_hours",
        color="priority_label",
        color_discrete_map=color_map,
        template="plotly_dark",
        labels={"priority_label": "Priority", "resolution_hours": "Avg Hours"}
    )
    # Add SLA threshold lines
    for _, row in res_df.iterrows():
        sla_map = {"Critical": 4, "High": 8, "Moderate": 24, "Low": 72}
        threshold = sla_map.get(row["priority_label"])
        if threshold:
            fig_res.add_hline(
                y=threshold,
                line_dash="dot",
                line_color="#ff6b6b",
                annotation_text=f"SLA {threshold}h",
                annotation_font_size=10
            )
    
    fig_res.update_layout(
        plot_bgcolor="#1e2130",
        paper_bgcolor="#1e2130",
        showlegend=False,
        margin=dict(t=20, b=20, l=20, r=20)
    )
    st.plotly_chart(fig_res, use_container_width=True)


# ── CHARTS ROW 3 ─────────────────────────────────────────────────
st.subheader("Incidents by Assignment Group")
team_df = (
    filtered_df.groupby("assignment_group")
    .agg(
        total=("incident_id", "count"),
        resolved=("is_resolved", "sum"),
        avg_hours=("resolution_hours", "mean"),
        critical=("is_critical", "sum")
    )
    .reset_index()
    .sort_values("total", ascending=False)
)

fig_team = px.bar(
    team_df,
    x="assignment_group",
    y=["resolved", "total"],
    barmode="overlay",
    template="plotly_dark",
    labels={"value": "Incidents", "assignment_group": "Team", "variable": "Type"},
    color_discrete_map={"resolved": "#44cc88", "total": "#5c6bc0"}
)
fig_team.update_layout(
    plot_bgcolor="#1e2130",
    paper_bgcolor="#1e2130",
    margin=dict(t=20, b=20, l=20, r=20),
    legend=dict(font=dict(color="#c5cae9"))
)
st.plotly_chart(fig_team, use_container_width=True)


# ── SLA BREACH TABLE ─────────────────────────────────────────────
st.divider()
st.subheader("🚨 SLA Breach Analysis")

sla_df = (
    filtered_df[filtered_df["is_resolved"] == True]
    .groupby("priority_label")
    .agg(
        total_resolved=("incident_id", "count"),
        sla_breached=("sla_breached", lambda x: (x == True).sum()),
        avg_hours=("resolution_hours", "mean"),
        sla_threshold=("sla_threshold_hours", "first")
    )
    .reset_index()
)
sla_df["breach_rate"] = (sla_df["sla_breached"] / sla_df["total_resolved"] * 100).round(1)
sla_df["avg_hours"] = sla_df["avg_hours"].round(2)

st.dataframe(
    sla_df.rename(columns={
        "priority_label": "Priority",
        "total_resolved": "Resolved",
        "sla_breached": "Breached",
        "avg_hours": "Avg Hrs",
        "sla_threshold": "SLA Threshold (hrs)",
        "breach_rate": "Breach Rate (%)"
    }),
    use_container_width=True,
    hide_index=True
)


# ── INCIDENT TABLE ───────────────────────────────────────────────
st.divider()
st.subheader("📋 Incident Details")

display_cols = [
    "incident_number", "short_description", "category",
    "priority_label", "state", "assigned_to", "assignment_group",
    "location", "resolution_hours", "sla_breached", "opened_at"
]

display_df = filtered_df[display_cols].copy()
display_df["opened_at"] = display_df["opened_at"].dt.strftime("%Y-%m-%d %H:%M")
display_df["resolution_hours"] = display_df["resolution_hours"].round(1)

st.dataframe(
    display_df.rename(columns={
        "incident_number": "Ticket",
        "short_description": "Description",
        "category": "Category",
        "priority_label": "Priority",
        "state": "State",
        "assigned_to": "Assigned To",
        "assignment_group": "Team",
        "location": "Location",
        "resolution_hours": "Resolution (hrs)",
        "sla_breached": "SLA Breach",
        "opened_at": "Opened At"
    }),
    use_container_width=True,
    hide_index=True,
    height=400
)

# ── FOOTER ───────────────────────────────────────────────────────
st.divider()
st.markdown("""
<div style="text-align: center; color: #555; font-size: 0.8rem; padding: 16px;">
    IT Service Analytics Platform &nbsp;|&nbsp; 
    Built with ServiceNow + AWS + Snowflake + Python &nbsp;|&nbsp;
    Data pipeline runs daily via AWS Lambda
</div>
""", unsafe_allow_html=True)
