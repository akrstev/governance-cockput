"""Governance Cockpit: a Databricks App giving the Data Governor a 360° view of the data mesh estate."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from governance_cockpit import report
from governance_cockpit.engine import ALL_CHECKS
from governance_cockpit.model import Finding
from governance_cockpit.runner import RunManager
from governance_cockpit.settings import Settings
from governance_cockpit.store import UnityCatalogStore

st.set_page_config(page_title="Governance Cockpit", page_icon="🛰️", layout="wide")
st.markdown(
    """
    <style>
      div[data-testid="stMetric"] {background: #f6f8fb; border: 1px solid #e3e8ef; border-radius: 12px;
                                   padding: 12px 16px;}
      div[data-testid="stMetricLabel"] p {font-weight: 600;}
      .cockpit-sub {color: #5b6575; margin-top: -12px;}
    </style>
    """,
    unsafe_allow_html=True,
)

CHECK_HELP = {
    "Contract Misalignment": "Data Contract manifest purpose/limitations differ from the contract or port descriptions.",
    "Unmonitored Port": "Product Ports in Test, Pre-Production or Production with no DQ Metric linked directly.",
    "Status Mismatch": "Production Product Ports with linked DQ Metrics that are not in Production.",
    "Description Audit": "Descriptions a Dummy Reader could not understand, graded by an AI judge.",
    "Distinctness Check": "Lookalike Pairs whose descriptions don't explain how they differ.",
}


# ------------------------------------------------------------------ services
@st.cache_resource
def services() -> tuple[Settings, UnityCatalogStore, RunManager]:
    settings = Settings()
    store = UnityCatalogStore(settings)
    return settings, store, RunManager(settings, store)


@st.cache_data(ttl=60, show_spinner=False)
def load_runs() -> list[dict]:
    _, store, _ = services()
    try:
        return store.runs()
    except Exception as e:  # noqa: BLE001 - schema not created yet before the first run
        if "TABLE_OR_VIEW_NOT_FOUND" in str(e) or "SCHEMA_NOT_FOUND" in str(e):
            return []
        raise


@st.cache_data(show_spinner="Loading Findings…")
def load_findings(run_id: str) -> list[Finding]:
    return services()[1].findings(run_id)


@st.cache_data(show_spinner=False)
def load_products(run_id: str) -> list[dict]:
    return services()[1].products(run_id)


def fmt_time(value) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value or "")[:16]


def totals(counts: dict, check: str) -> int:
    return sum((counts.get(check) or {}).values())


try:
    settings, store, manager = services()
except Exception as e:  # noqa: BLE001
    st.error(f"The cockpit is not configured: {e}")
    st.stop()

# ------------------------------------------------------------------ header & run control
st.title("🛰️ Governance Cockpit")
st.markdown('<p class="cockpit-sub">A 360° view of the health of the data mesh estate in Collibra</p>',
            unsafe_allow_html=True)

runs = load_runs()
succeeded = [r for r in runs if r["status"] == "succeeded"]

with st.sidebar:
    st.header("Runs")
    force = st.checkbox("Force re-audit", help="Ignore cached AI verdicts and re-evaluate every description.")
    if st.button("▶ Run checks", type="primary", width="stretch"):
        if manager.start(force_reaudit=force):
            st.toast("Run started")
        else:
            st.warning("A run is already in progress. Wait for it to finish.")

    @st.fragment(run_every=2)
    def run_progress() -> None:
        state = manager.state
        if state.running:
            st.progress(state.fraction, text=f"{state.phase} ({state.fraction:.0%})")
            st.caption("You can keep browsing the last completed run.")
        elif state.finished_at and st.session_state.get("seen_run") != state.run_id:
            st.session_state["seen_run"] = state.run_id
            load_runs.clear()
            st.rerun(scope="app")

    run_progress()

    if succeeded:
        labels = {r["run_id"]: f"{fmt_time(r['started_at'])} · {r['run_id'][:8]}" for r in succeeded}
        selected_id = st.selectbox("Show run", list(labels), format_func=labels.__getitem__,
                                   help="The Overview and Findings tabs show this run.")
    else:
        selected_id = None
    st.divider()
    st.caption(f"Collibra: {settings.collibra_url}")
    st.caption(f"Results: {settings.catalog}.{settings.schema}")

latest = runs[0] if runs else None
if latest and latest["status"] == "failed":
    st.error(f"The latest run ({fmt_time(latest['started_at'])}) failed and is not shown:\n\n"
             f"{latest.get('failure_reason') or 'unknown reason'}")
if latest and latest["status"] == "running" and not manager.state.running:
    st.info(f"A run started at {fmt_time(latest['started_at'])} is recorded as running "
            "(it may have been interrupted).")

if not selected_id:
    st.info("No completed run yet. Press **Run checks** in the sidebar to evaluate the estate.")
    st.stop()

run = next(r for r in succeeded if r["run_id"] == selected_id)
previous = next((r for r in succeeded if r["started_at"] < run["started_at"]), None)
findings = load_findings(selected_id)
products = report.grid_products(load_products(selected_id), findings)
known_ids = {p["product_id"] for p in products}
checks = [c for c in ALL_CHECKS if c in run["counts"]] or ALL_CHECKS

overview, findings_tab, history_tab = st.tabs(["📊 Overview", "🔎 Findings", "🕑 Run history"])


# ------------------------------------------------------------------ overview
def finding_card(f: Finding) -> None:
    icon = "🔴" if f.severity.value == "Fail" else "🟠"
    title = f"{icon} **{f.check}** · {f.asset_type} [{f.asset_name}]({f.asset_link})"
    if f.related_asset_id:
        title += f" ↔ {f.related_asset_type} **{f.related_asset_name}** ({f.related_data_product_name})"
    with st.container(border=True):
        st.markdown(title)
        st.write(f.message)
        d = f.details or {}
        if d.get("criteria"):
            st.dataframe(pd.DataFrame(d["criteria"])[["grade", "criterion", "explanation"]],
                         hide_index=True, width="stretch")
        if d.get("description") or d.get("related_description"):
            cols = st.columns(2 if d.get("related_description") else 1)
            cols[0].caption("Description")
            cols[0].write(d.get("description") or "_(empty)_")
            if d.get("related_description"):
                cols[1].caption(f"Description of {f.related_asset_name}")
                cols[1].write(d["related_description"])
        other = report.details_text(Finding(**{**f.__dict__, "details": {
            k: v for k, v in d.items() if k not in ("criteria", "description", "related_description")}}))
        if other:
            st.code(other, language=None, wrap_lines=True)


with overview:
    st.caption(f"Run of {fmt_time(run['started_at'])}"
               + (f" · compared with {fmt_time(previous['started_at'])}" if previous else " · first run"))
    tiles = st.columns(len(checks))
    for tile, check in zip(tiles, checks):
        counts = run["counts"].get(check, {})
        delta = totals(run["counts"], check) - totals(previous["counts"], check) if previous else None
        tile.metric(check, totals(run["counts"], check), delta=delta, delta_color="inverse",
                    help=f"{CHECK_HELP.get(check, '')}\n\nFail: {counts.get('Fail', 0)} · "
                         f"Warning: {counts.get('Warning', 0)}")

    st.subheader("Data Products × Governance Checks")
    grid = report.grid_frame(products, findings, checks)
    f1, f2, f3, f4 = st.columns([2, 2, 2, 1])
    domains = f1.multiselect("Domain", sorted(set(grid["Domain"]) - {""}))
    statuses = f2.multiselect("Product Status", sorted(set(grid["Status"]) - {""}))
    owners = f3.multiselect("Owner", sorted({o for p in products for o in p["owners"]} | {"Unassigned"}))
    only_findings = f4.toggle("Only with Findings", value=True)
    shown = grid
    if domains:
        shown = shown[shown["Domain"].isin(domains)]
    if statuses:
        shown = shown[shown["Status"].isin(statuses)]
    if owners:
        shown = shown[shown["Owners"].apply(lambda s: any(o in s.split(", ") for o in owners))]
    if only_findings:
        shown = shown[shown["_findings"] > 0]
    shown = shown.reset_index(drop=True)

    st.caption("✖ Fail · ⚠ Warning · ✓ no Findings — select a cell to see its Findings.")
    event = st.dataframe(
        shown.drop(columns=["_findings", "_id"]), hide_index=True, width="stretch",
        on_select="rerun", selection_mode="single-cell", key="grid",
        height=min(38 + 35 * max(len(shown), 1), 600),
    )
    cells = event.selection.get("cells", []) if event else []
    if cells:
        row_pos, column = cells[0]
        product_row = shown.iloc[row_pos]
        mine = report.product_findings(findings, product_row["_id"], known_ids)
        if column in checks:
            mine = [f for f in mine if f.check == column]
        st.subheader(f"{product_row['Data Product']} · {column if column in checks else 'all checks'}")
        if not mine:
            st.success("No Findings.")
        for f in sorted(mine, key=lambda f: (f.check, f.severity.value, f.asset_name)):
            finding_card(f)


# ------------------------------------------------------------------ findings
with findings_tab:
    frame = report.findings_frame(findings, run)
    c1, c2, c3, c4, c5 = st.columns(5)
    sel_checks = c1.multiselect("Check", checks)
    sel_sev = c2.multiselect("Severity", ["Fail", "Warning"])
    sel_dom = c3.multiselect("Domain", key="f_domain", options=sorted(set(frame["Domain"]) - {""}))
    sel_status = c4.multiselect("Status", sorted((set(frame["Product Status"]) | set(frame["Asset Status"])) - {""}), key="f_status")
    sel_owner = c5.multiselect("Owner", key="f_owner", options=sorted({o for f in findings for o in f.owners}))
    view = frame
    if sel_checks:
        view = view[view["Check"].isin(sel_checks)]
    if sel_sev:
        view = view[view["Severity"].isin(sel_sev)]
    if sel_dom:
        view = view[view["Domain"].isin(sel_dom)]
    if sel_status:
        view = view[view["Product Status"].isin(sel_status) | view["Asset Status"].isin(sel_status)]
    if sel_owner:
        view = view[view["Owners"].apply(lambda s: any(o in s.split(", ") for o in sel_owner))]
    st.caption(f"{len(view)} of {len(frame)} Findings")
    st.dataframe(view, hide_index=True, width="stretch", height=560,
                 column_config={"Collibra link": st.column_config.LinkColumn("Collibra link", display_text="Open"),
                                "Details": st.column_config.TextColumn("Details", width="large"),
                                "Message": st.column_config.TextColumn("Message", width="large")})
    stamp = fmt_time(run["started_at"]).replace(":", "").replace(" ", "_")
    d1, d2, _ = st.columns([1, 1, 4])
    d1.download_button("⬇ Excel (all Findings)", report.to_excel(frame), f"governance_findings_{stamp}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       width="stretch")
    d2.download_button("⬇ CSV (all Findings)", frame.to_csv(index=False).encode("utf-8-sig"),
                       f"governance_findings_{stamp}.csv", "text/csv", width="stretch")


# ------------------------------------------------------------------ history
with history_tab:
    history = pd.DataFrame([{
        "Started": fmt_time(r["started_at"]),
        "Finished": fmt_time(r.get("finished_at")),
        "Status": r["status"],
        **{c: totals(r["counts"], c) if r["status"] == "succeeded" else None for c in ALL_CHECKS},
        "Failure reason": r.get("failure_reason") or "",
        "Run id": r["run_id"],
    } for r in runs])
    ok = history[history["Status"] == "succeeded"].iloc[::-1]
    if len(ok) > 1:
        st.subheader("Findings over time")
        st.line_chart(ok.set_index("Started")[ALL_CHECKS])
    st.subheader("All runs")
    st.dataframe(history, hide_index=True, width="stretch",
                 column_config={"Failure reason": st.column_config.TextColumn(width="large")})
    st.caption("Pick a run to display with **Show run** in the sidebar. Failed runs have no Findings to show.")
