"""
Traffic Management Simulation Dashboard
========================================
Production-grade Streamlit dashboard for the Multi-Agent
Causal Dependency Maintenance traffic control system.

Run:  streamlit run app.py
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

# ======================================================================
#  PAGE CONFIG
# ======================================================================
st.set_page_config(
    page_title="Traffic Simulation Dashboard",
    page_icon="TL",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ======================================================================
#  THEME
# ======================================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

/* --- base dark --- */
html, body, [data-testid="stAppViewContainer"], [data-testid="stApp"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
}
[data-testid="stAppViewContainer"] { background: #08080e; }
[data-testid="stSidebar"] { background: #0c0c16 !important; border-right: 1px solid #18182c; }
[data-testid="stSidebar"] * { color: #b0b0c0 !important; }
.block-container { padding: 1.2rem 2rem 3rem 2rem; max-width: 1440px; }
header[data-testid="stHeader"] { background: transparent !important; }

/* --- typo --- */
h1 { font-weight: 800 !important; color: #eef0ff !important; font-size: 1.9rem !important; letter-spacing: -0.4px !important; }
h2, h3 { font-weight: 700 !important; color: #cccee0 !important; }
h4, h5 { font-weight: 600 !important; color: #9a9cb0 !important; }
p, li, span, label, td, th { color: #a0a2b8 !important; }
hr { border-color: #16162a !important; }

/* --- metrics --- */
[data-testid="stMetric"] {
    background: linear-gradient(145deg, #10101e 0%, #14142a 100%);
    border: 1px solid #1c1c38; border-radius: 14px; padding: 18px 22px;
}
[data-testid="stMetricLabel"] { color: #5e5e78 !important; font-size: 11px !important; font-weight: 700 !important; text-transform: uppercase; letter-spacing: 1.2px; }
[data-testid="stMetricValue"] { color: #eef0ff !important; font-size: 30px !important; font-weight: 800 !important; }

/* --- expander --- */
[data-testid="stExpander"] { border: 1px solid #1c1c38 !important; border-radius: 12px !important; background: #0c0c16 !important; }
[data-testid="stExpander"] summary { font-weight: 600 !important; }

/* --- cards --- */
.ev-card {
    border-radius: 12px; padding: 14px 18px; margin-bottom: 8px;
    border-left: 4px solid; background: #0c0c18;
}
.ev-ok  { border-left-color: #22c55e; }
.ev-blk { border-left-color: #ef4444; }
.pill {
    display: inline-block; padding: 2px 10px; border-radius: 10px;
    font-size: 11px; font-weight: 700; margin-right: 4px; letter-spacing: 0.3px;
}
.p-ok   { background: #0f3d1e; color: #86efac; }
.p-blk  { background: #3b0e0e; color: #fca5a5; }
.p-grpc { background: #0c2d4d; color: #7dd3fc; }
.p-tag  { background: #16162a; color: #7070a0; border: 1px solid #2a2a44; }
.detail-box {
    margin-top: 6px; padding: 8px 12px; background: #0a0a12;
    border-radius: 8px; font-size: 12px; color: #f87171 !important; border: 1px solid #1c1020;
}
.phase-pill {
    display: inline-block; margin: 2px 3px; padding: 4px 10px;
    border-radius: 6px; border: 2px solid; font-size: 11px; font-weight: 700;
}
.sep { border-top: 1px solid #14142a; margin: 1.2rem 0; }
.sb-sec { font-size: 10px; text-transform: uppercase; letter-spacing: 2px; color: #44445c; font-weight: 700; margin: 16px 0 6px 0; }
.kicker { font-size: 11px; text-transform: uppercase; letter-spacing: 2px; color: #44445c; font-weight: 700; margin-bottom: 2px; }

/* --- dependency arrow --- */
.dep-row { display: flex; align-items: center; gap: 8px; margin: 4px 0; flex-wrap: wrap; }
.dep-arrow { color: #3b82f6; font-weight: 700; font-size: 16px; }
.conf-x { color: #ef4444; font-weight: 700; font-size: 16px; }
</style>
""", unsafe_allow_html=True)

# ======================================================================
#  CONSTANTS
# ======================================================================
STATE_LABELS = [
    "NS_Through", "NS_Left", "EW_Through", "EW_Left",
    "Emergency", "Pedestrian_NS", "Pedestrian_EW",
]

# Human-readable names
PHASE_FULL = {
    "NS_Through":    "North-South Through Traffic",
    "NS_Left":       "North-South Left Turn",
    "EW_Through":    "East-West Through Traffic",
    "EW_Left":       "East-West Left Turn",
    "Emergency":     "Emergency Vehicle Override",
    "Pedestrian_NS": "Pedestrian Crossing (N-S)",
    "Pedestrian_EW": "Pedestrian Crossing (E-W)",
}

PHASE_SHORT = {
    "NS_Through": "NS Through", "NS_Left": "NS Left",
    "EW_Through": "EW Through", "EW_Left": "EW Left",
    "Emergency": "Emergency", "Pedestrian_NS": "Ped N-S",
    "Pedestrian_EW": "Ped E-W",
}

PHASE_COLORS = {
    "NS_Through":    "#22c55e",
    "NS_Left":       "#eab308",
    "EW_Through":    "#3b82f6",
    "EW_Left":       "#f97316",
    "Emergency":     "#ef4444",
    "Pedestrian_NS": "#a855f7",
    "Pedestrian_EW": "#ec4899",
}

CAUSAL_MATRIX = [
    [1,1,0,0,0,1,0],[0,1,0,0,0,0,0],[0,0,1,1,0,0,1],
    [0,0,0,1,0,0,0],[0,0,0,0,1,0,0],[0,0,0,0,0,1,0],[0,0,0,0,0,0,1],
]
CONFLICT_PAIRS = [(0,2),(0,3),(1,2),(1,3),(5,6)]
INTERSECTIONS = ["Main & 1st St", "Main & 2nd St", "Main & 3rd St"]

# Pre-compute dependency info
DEP_INFO = {}
for j in range(7):
    parents = [STATE_LABELS[i] for i in range(7) if i != j and CAUSAL_MATRIX[i][j] == 1]
    conflicts = ([STATE_LABELS[i] for i, jp in CONFLICT_PAIRS if jp == j] +
                 [STATE_LABELS[jp] for i, jp in CONFLICT_PAIRS if i == j])
    DEP_INFO[STATE_LABELS[j]] = {"parents": parents, "conflicts": conflicts,
                                  "is_root": len(parents) == 0}

# ======================================================================
#  SIMULATION DATA
# ======================================================================
@st.cache_data
def load_events():
    events = []
    states = {n: [0.0]*7 for n in INTERSECTIONS}

    def ap(v, s):
        n = list(s)
        for i in range(7):
            if v[i] == 1: n[i] = 1.0
            elif v[i] == -1: n[i] = 0.0
        return n

    def add(sc, si, inter, action, vec, res, det="", etype="action", tags=None, reason=""):
        bef = list(states[inter])
        if res == "APPLIED":
            states[inter] = ap(vec, bef)
        events.append(dict(scenario=sc, step=si, intersection=inter, action=action,
                           vector=vec, result=res, detail=det,
                           state_before=bef, state_after=list(states[inter]),
                           event_type=etype, tags=tags or [], reason=reason))

    # --- Scenario 1: Normal Cycle ---
    add(1,0,"Main & 1st St","Activate North-South Through Traffic",
        [1,0,0,0,0,0,0],"APPLIED",tags=["phase_change"],
        reason="Initial phase activation. NS Through is a root state -- no dependencies required.")
    add(1,1,"Main & 1st St","Cycle to East-West Through Traffic",
        [-1,0,1,0,0,0,0],"APPLIED",tags=["phase_change"],
        reason="Normal cycle: deactivate NS Through, activate EW Through. No conflict because NS is being deactivated first.")
    add(1,2,"Main & 1st St","Attempt NS Through while EW active",
        [1,0,0,0,0,0,0],"BLOCKED",
        "CONFLICT: NS Through and EW Through cannot both be active -- opposing traffic directions would collide.",
        tags=["conflict"],
        reason="CausalWatchdog detects conflict pair (NS_Through, EW_Through) in CONFLICT_PAIRS and rejects the action.")

    # --- Scenario 2: Left-Turn Dependency ---
    add(2,0,"Main & 2nd St","Activate North-South Through Traffic",
        [1,0,0,0,0,0,0],"APPLIED",tags=["phase_change"],
        reason="Establishing parent phase for subsequent left-turn request.")
    add(2,1,"Main & 2nd St","Activate North-South Left Turn (parent ON)",
        [0,1,0,0,0,0,0],"APPLIED",tags=["dependency"],
        reason="NS Left requires NS Through as causal parent. NS Through IS active --> dependency satisfied, action allowed.")
    add(2,2,"Main & 3rd St","Attempt NS Left Turn without Through phase",
        [0,1,0,0,0,0,0],"BLOCKED",
        "DEPENDENCY: Cannot activate NS Left Turn -- requires NS Through as active causal parent. CAUSAL_MATRIX[0][1]=1 but NS_Through=0.",
        tags=["dependency"],
        reason="CausalWatchdog checks CAUSAL_MATRIX: NS_Left (index 1) requires NS_Through (index 0) to be active. It is OFF on this intersection.")
    add(2,3,"Main & 3rd St","Attempt EW Left Turn without Through phase",
        [0,0,0,1,0,0,0],"BLOCKED",
        "DEPENDENCY: Cannot activate EW Left Turn -- requires EW Through as active causal parent. CAUSAL_MATRIX[2][3]=1 but EW_Through=0.",
        tags=["dependency"],
        reason="Same rule: EW_Left (index 3) requires EW_Through (index 2). Both OFF on this intersection.")

    # --- Scenario 3: Emergency Preemption ---
    add(3,0,"Main & 1st St","EMERGENCY: Vehicle override activated",
        [0,0,0,0,1,0,0],"APPLIED",tags=["emergency"],
        reason="Emergency is a ROOT state (no parents in CAUSAL_MATRIX row 4). Always activatable regardless of current state.")
    add(3,1,"Main & 1st St","Clear EW Through for emergency corridor",
        [0,0,-1,0,0,0,0],"APPLIED",tags=["emergency","phase_change"],
        reason="Deactivating EW Through to create a clear emergency corridor. Deactivations are always allowed.")
    add(3,2,"Main & 1st St","Open NS Through for emergency corridor",
        [1,0,0,0,0,0,0],"APPLIED",tags=["emergency","phase_change"],
        reason="Activating NS Through for the emergency vehicle corridor. No conflict because EW was just deactivated.")
    add(3,3,"Main & 1st St","Emergency vehicle passed -- deactivate override",
        [0,0,0,0,-1,0,0],"APPLIED",tags=["emergency"],
        reason="Emergency situation resolved. Deactivating override to return to normal signal operation.")

    # --- Scenario 4: Pedestrian Request ---
    add(4,0,"Main & 1st St","Pedestrian crossing request (N-S direction)",
        [0,0,0,0,0,1,0],"APPLIED",tags=["dependency","pedestrian"],
        reason="Pedestrian_NS requires NS_Through as parent. NS_Through IS active (from Scenario 3 residual state) --> allowed.")
    add(4,1,"Main & 1st St","Pedestrian crossing request (E-W direction)",
        [0,0,0,0,0,0,1],"BLOCKED",
        "DEPENDENCY: Pedestrian E-W requires EW Through as parent (OFF). CONFLICT: Pedestrian N-S and Pedestrian E-W are mutually exclusive.",
        tags=["dependency","conflict","pedestrian"],
        reason="Two violations: (1) EW_Through is OFF so parent dependency fails. (2) Ped_NS is active, and (Ped_NS, Ped_EW) is a conflict pair.")
    add(4,2,"Main & 3rd St","Activate East-West Through Traffic",
        [0,0,1,0,0,0,0],"APPLIED",tags=["phase_change"],
        reason="Activating EW Through on Intersection C. No conflicts on this intersection's current state.")
    add(4,3,"Main & 3rd St","Pedestrian crossing (E-W direction, parent ON)",
        [0,0,0,0,0,0,1],"APPLIED",tags=["dependency","pedestrian"],
        reason="Pedestrian_EW requires EW_Through. EW_Through IS active on this intersection --> dependency satisfied.")
    add(4,4,"Main & 3rd St","Attempt NS Through while EW active",
        [1,0,0,0,0,0,0],"BLOCKED",
        "CONFLICT: NS Through and EW Through cannot both be active -- opposing directions.",
        tags=["conflict"],
        reason="CONFLICT_PAIRS contains (0,2): NS_Through and EW_Through are mutually exclusive.")

    # --- Scenario 5: Cross-Intersection Coordination ---
    for n in INTERSECTIONS: states[n] = [0.0]*7
    add(5,0,"Main & 1st St","GREEN WAVE: Activate NS Through (origin)",
        [1,0,0,0,0,0,0],"APPLIED",tags=["coordination"],
        reason="Intersection A initiates green wave corridor by activating NS Through.")
    add(5,1,"Main & 2nd St","GREEN WAVE: Sync NS Through via gRPC",
        [1,0,0,0,0,0,0],"APPLIED",tags=["coordination"],etype="grpc",
        reason="Intersection B receives gRPC ProposeAction from A. Activates NS Through to synchronize corridor.")
    add(5,2,"Main & 3rd St","GREEN WAVE: Sync NS Through via gRPC",
        [1,0,0,0,0,0,0],"APPLIED",tags=["coordination"],etype="grpc",
        reason="Intersection C receives gRPC ProposeAction from A. Activates NS Through to complete the green wave.")
    add(5,3,"Main & 1st St","Coordinated cycle: NS -> EW (all intersections)",
        [-1,0,1,0,0,0,0],"APPLIED",tags=["coordination","phase_change"],
        reason="Intersection A initiates coordinated phase change. Deactivate NS, activate EW.")
    add(5,4,"Main & 2nd St","Coordinated cycle: NS -> EW via gRPC",
        [-1,0,1,0,0,0,0],"APPLIED",tags=["coordination","phase_change"],etype="grpc",
        reason="Intersection B receives coordinated phase change via gRPC from A.")
    add(5,5,"Main & 3rd St","Coordinated cycle: NS -> EW via gRPC",
        [-1,0,1,0,0,0,0],"APPLIED",tags=["coordination","phase_change"],etype="grpc",
        reason="Intersection C receives coordinated phase change via gRPC from A. All three intersections now synchronized on EW.")

    return events

# ======================================================================
#  SCENARIO METADATA
# ======================================================================
SCENARIOS = {
    1: dict(
        title="Normal Cycle Progression",
        desc="The traffic controller activates North-South through traffic, then cycles to East-West. "
             "When an attempt is made to activate NS while EW is still active, the CausalWatchdog **detects "
             "the mutual-exclusion conflict** and blocks the unsafe action.",
        rules=["Conflict: NS Through <-> EW Through (opposing traffic cannot flow simultaneously)"],
        focus="conflict"),
    2: dict(
        title="Left-Turn Dependency Enforcement",
        desc="A left-turn arrow can only activate when its through-phase is already green. This scenario shows "
             "the **causal dependency chain**: NS Left Turn requires NS Through as an active parent. Without the "
             "parent, the CausalWatchdog rejects the request.",
        rules=["Dependency: NS Left Turn requires NS Through (causal parent)",
               "Dependency: EW Left Turn requires EW Through (causal parent)"],
        focus="dependency"),
    3: dict(
        title="Emergency Vehicle Preemption",
        desc="An emergency vehicle triggers an override. Emergency is a **root state** in the causal matrix -- "
             "it has no parent dependencies and can always activate. The controller clears conflicting phases "
             "and opens an emergency corridor.",
        rules=["Root State: Emergency has no causal parents -- always activatable",
               "Override: Conflicting phases cleared for emergency corridor"],
        focus="emergency"),
    4: dict(
        title="Pedestrian Crossing Request",
        desc="Pedestrian signals depend on the matching through-phase. Pedestrian N-S requires NS Through; "
             "Pedestrian E-W requires EW Through. Additionally, the two pedestrian phases are **mutually exclusive** "
             "-- the system prevents simultaneous crossings in perpendicular directions.",
        rules=["Dependency: Pedestrian N-S requires NS Through",
               "Dependency: Pedestrian E-W requires EW Through",
               "Conflict: Pedestrian N-S <-> Pedestrian E-W (cannot cross both directions)"],
        focus="dependency"),
    5: dict(
        title="Cross-Intersection Green Wave",
        desc="Intersection A activates NS Through and propagates the phase to B and C via **gRPC** over the "
             "Docker `causal_net` network. All three intersections synchronize their phase, then coordinate "
             "a cascade to EW. This demonstrates the distributed Raft consensus coordination layer.",
        rules=["Coordination: Phase synchronization via gRPC ProposeAction RPC",
               "Consensus: All nodes agree on state via Raft log replication"],
        focus="coordination"),
}

# ======================================================================
#  RENDERING HELPERS
# ======================================================================
def _dot(label, active):
    c = PHASE_COLORS[label]
    bg = c if active else "#0c0c18"
    tc = "#fff" if active else "#40405a"
    bd = c if active else "#22223a"
    name = PHASE_SHORT[label]
    return f'<span class="phase-pill" style="background:{bg};border-color:{bd};color:{tc};">{name}</span>'

def _state_row(vec):
    return "".join(_dot(STATE_LABELS[i], vec[i]==1.0) for i in range(7))

def _pill(text, cls):
    return f'<span class="pill {cls}">{text}</span>'

def _render_card(ev, compact=False, idx=None):
    r = ev["result"]
    cc = "ev-ok" if r == "APPLIED" else "ev-blk"
    bc = "p-ok" if r == "APPLIED" else "p-blk"
    lbl = f"#{idx}" if idx is not None else f"Step {ev['step']}"
    tags = "".join(_pill(t, "p-tag") for t in ev.get("tags",[]))
    if ev["event_type"] == "grpc":
        tags += _pill("gRPC", "p-grpc")
    det = ""
    if ev["detail"]:
        det = f'<div class="detail-box">{ev["detail"]}</div>'

    html = (f'<div class="ev-card {cc}">'
            f'<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">'
            f'{_pill(r, bc)} {tags}'
            f'<span style="color:#3a3a50;font-size:11px;margin-left:auto;">{lbl}</span></div>'
            f'<div style="margin-top:5px;">'
            f'<span style="font-weight:700;color:#d0d1e0;">{ev["intersection"]}</span>'
            f'<span style="color:#7070a0;margin-left:8px;font-size:13px;">{ev["action"]}</span>'
            f'</div>{det}</div>')
    st.markdown(html, unsafe_allow_html=True)
    if not compact:
        st.markdown(
            f'<div style="margin:-4px 0 8px 20px;line-height:2;">'
            f'<span style="font-size:10px;color:#3a3a50;text-transform:uppercase;letter-spacing:1px;">Before </span>{_state_row(ev["state_before"])}<br>'
            f'<span style="font-size:10px;color:#3a3a50;text-transform:uppercase;letter-spacing:1px;">After&nbsp;&nbsp;</span>{_state_row(ev["state_after"])}</div>',
            unsafe_allow_html=True)

# ======================================================================
#  PLOTLY CONFIG
# ======================================================================
_PL = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
           font=dict(family="Inter, sans-serif", color="#7070a0", size=11),
           margin=dict(l=40, r=20, t=24, b=44))

def _timeline(evts):
    """Phase activity chart with blocked-step annotations."""
    sts = [list(e["state_after"]) for e in evts]
    xs = [f"Step {i}" for i in range(len(sts))]
    fig = go.Figure()
    for pi in range(7):
        lab = STATE_LABELS[pi]; col = PHASE_COLORS[lab]
        vals = [0.85 if sts[s][pi]==1.0 else 0 for s in range(len(sts))]
        fig.add_trace(go.Bar(x=xs, y=vals, name=PHASE_FULL[lab],
                             marker_color=col, marker_line_width=0, opacity=0.88,
                             hovertemplate=f"<b>{PHASE_FULL[lab]}</b><br>%{{x}}<br>%{{customdata}}<extra></extra>",
                             customdata=["Active" if v>0 else "Inactive" for v in vals]))
    for i, e in enumerate(evts):
        if e["result"]=="BLOCKED":
            # Determine block reason for annotation
            reason_short = "CONFLICT" if "conflict" in e["tags"] else "DEPENDENCY" if "dependency" in e["tags"] else "BLOCKED"
            fig.add_annotation(x=f"Step {i}", y=5.8, text=f"<b>{reason_short}</b>",
                               showarrow=True, arrowhead=2, arrowcolor="#ef4444",
                               ay=-30, font=dict(size=10, color="#fca5a5"),
                               bgcolor="#1c0808", borderpad=4, borderwidth=1, bordercolor="#ef4444")
    fig.update_layout(**_PL, barmode="stack", height=280,
                      legend=dict(orientation="h", y=-0.32, x=0.5, xanchor="center", font_size=10),
                      xaxis=dict(showgrid=False), yaxis=dict(showgrid=False, showticklabels=False, range=[0,7]))
    return fig

def _heatmap(matrix, color_on):
    short = [PHASE_SHORT[l] for l in STATE_LABELS]
    fig = go.Figure(data=go.Heatmap(
        z=matrix, x=short, y=short,
        colorscale=[[0,"#0c0c18"],[1,color_on]], showscale=False,
        text=matrix, texttemplate="%{text}", textfont=dict(size=12, color="#c0c0d0"),
        hovertemplate="%{y} -> %{x}: %{z}<extra></extra>"))
    fig.update_layout(**_PL, height=310, xaxis=dict(side="bottom", tickangle=45),
                      yaxis=dict(autorange="reversed"))
    return fig

# ======================================================================
#  MAIN APP
# ======================================================================
def main():
    all_events = load_events()

    # ── SIDEBAR ──
    with st.sidebar:
        st.markdown('<p class="kicker">Multi-Agent Causal Dependency Maintenance</p>', unsafe_allow_html=True)
        st.markdown("## Traffic Simulation")
        st.caption("Raft Consensus  ·  gRPC  ·  CausalWatchdog")

        st.markdown('<div class="sep"></div>', unsafe_allow_html=True)
        st.markdown('<p class="sb-sec">Scenario</p>', unsafe_allow_html=True)
        sc = st.selectbox("sc", [1,2,3,4,5],
                          format_func=lambda n: f"{n}.  {SCENARIOS[n]['title']}",
                          label_visibility="collapsed")

        st.markdown('<div class="sep"></div>', unsafe_allow_html=True)
        st.markdown('<p class="sb-sec">Intersection Filter</p>', unsafe_allow_html=True)
        filt = st.multiselect("flt", INTERSECTIONS, default=INTERSECTIONS, label_visibility="collapsed")

        st.markdown('<div class="sep"></div>', unsafe_allow_html=True)
        st.markdown('<p class="sb-sec">Display Options</p>', unsafe_allow_html=True)
        show_blocked = st.checkbox("Show blocked actions", True)
        show_vectors = st.checkbox("Show raw state vectors", False)
        show_reasons = st.checkbox("Show CausalWatchdog reasoning", True)

        st.markdown('<div class="sep"></div>', unsafe_allow_html=True)
        st.markdown('<p class="sb-sec">Phase Legend</p>', unsafe_allow_html=True)
        for lab in STATE_LABELS:
            col = PHASE_COLORS[lab]
            st.markdown(
                f'<div style="margin:3px 0;">'
                f'<span style="color:{col};font-size:16px;">&#9679;</span> '
                f'<span style="color:#a0a0b8;font-size:12px;font-weight:600;">{PHASE_SHORT[lab]}</span>'
                f'<span style="color:#50506a;font-size:11px;margin-left:6px;">{PHASE_FULL[lab]}</span>'
                f'</div>', unsafe_allow_html=True)

        st.markdown('<div class="sep"></div>', unsafe_allow_html=True)
        st.markdown('<p class="sb-sec">Architecture</p>', unsafe_allow_html=True)
        st.caption("3 intersection nodes on Docker `causal_net`")
        st.caption("Raft consensus  ·  gRPC ProposeAction RPC")

    # ── DATA ──
    meta = SCENARIOS[sc]
    sc_all = [e for e in all_events if e["scenario"] == sc]
    sc_evts = list(sc_all)
    if not show_blocked:
        sc_evts = [e for e in sc_evts if e["result"] == "APPLIED"]
    if filt:
        sc_evts = [e for e in sc_evts if e["intersection"] in filt]

    # ── HEADER ──
    st.markdown(f'<p class="kicker">Scenario {sc}</p>', unsafe_allow_html=True)
    st.markdown(f"# {meta['title']}")
    st.markdown(f'<p style="color:#8080a0 !important;font-size:15px;line-height:1.7;margin-bottom:1rem;">{meta["desc"]}</p>',
                unsafe_allow_html=True)

    # ── METRICS ──
    tot = len(sc_all)
    app_n = sum(1 for e in sc_all if e["result"]=="APPLIED")
    blk_n = tot - app_n
    nodes = len(set(e["intersection"] for e in sc_all))
    grpc_n = sum(1 for e in sc_all if e["event_type"]=="grpc")

    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Total Events", tot)
    c2.metric("Applied", app_n)
    c3.metric("Blocked", blk_n)
    c4.metric("Intersections", nodes)
    c5.metric("gRPC Messages", grpc_n)

    # ── CAUSAL RULES FOR THIS SCENARIO ──
    with st.expander("Causal Rules Active in This Scenario", expanded=False):
        for rule in meta["rules"]:
            if "Conflict" in rule:
                st.error(rule)
            elif "Dependency" in rule or "requires" in rule:
                st.warning(rule)
            elif "Root" in rule or "Override" in rule:
                st.info(rule)
            else:
                st.success(rule)

    st.divider()

    # ═══════════════════════════════════════
    #  PHASE TIMELINE
    # ═══════════════════════════════════════
    st.markdown("### Phase Timeline")
    st.caption("Shows which phases are active at each simulation step. Blocked actions are annotated with the enforcement reason.")
    if sc_evts:
        st.plotly_chart(_timeline(sc_evts), use_container_width=True, key="tl")
    else:
        st.info("No events match the current filters.")
    st.divider()

    # ═══════════════════════════════════════
    #  CAUSAL DEPENDENCY FLOW (new)
    # ═══════════════════════════════════════
    st.markdown("### Causal Decision Flow")
    st.caption("Step-by-step: what the CausalWatchdog evaluated for each action, and why it was allowed or blocked.")

    if not sc_evts:
        st.info("No events to display.")
        return

    step = st.slider("Step", 0, len(sc_evts)-1, 0, key="step")
    ev = sc_evts[step]

    left, right = st.columns([3, 2])

    with left:
        _render_card(ev)

        # Reasoning box
        if show_reasons and ev.get("reason"):
            st.markdown(
                f'<div style="margin-top:6px;padding:10px 14px;background:#0a0a14;border:1px solid #1c1c38;'
                f'border-radius:10px;font-size:13px;color:#8888b0 !important;line-height:1.6;">'
                f'<span style="color:#5a5a80;font-weight:700;font-size:11px;text-transform:uppercase;'
                f'letter-spacing:1px;">CausalWatchdog Reasoning</span><br>'
                f'{ev["reason"]}</div>', unsafe_allow_html=True)

        if show_vectors:
            st.code("  ".join(f"{STATE_LABELS[i]}={int(ev['state_after'][i])}" for i in range(7)), language=None)

    with right:
        st.markdown('<p class="kicker">Intersection State After This Step</p>', unsafe_allow_html=True)
        st.markdown(f"**{ev['intersection']}**")
        st.markdown(_state_row(ev["state_after"]), unsafe_allow_html=True)

        # Show dependency status of attempted action
        st.markdown("")
        st.markdown('<p class="kicker">Dependency Check for This Action</p>', unsafe_allow_html=True)
        vec = ev["vector"]
        for i in range(7):
            if vec[i] == 1:
                lab = STATE_LABELS[i]
                info = DEP_INFO[lab]
                if info["is_root"]:
                    st.markdown(f'<div class="dep-row"><span class="phase-pill" style="background:{PHASE_COLORS[lab]};border-color:{PHASE_COLORS[lab]};color:#fff;">{PHASE_SHORT[lab]}</span>'
                                f'<span style="color:#22c55e;font-size:12px;">Root state -- no dependencies</span></div>', unsafe_allow_html=True)
                else:
                    for p in info["parents"]:
                        p_active = ev["state_before"][STATE_LABELS.index(p)] == 1.0
                        status_col = "#22c55e" if p_active else "#ef4444"
                        status_txt = "ACTIVE" if p_active else "INACTIVE"
                        st.markdown(
                            f'<div class="dep-row">'
                            f'<span class="phase-pill" style="background:{PHASE_COLORS[p]};border-color:{PHASE_COLORS[p]};color:#fff;">{PHASE_SHORT[p]}</span>'
                            f'<span class="dep-arrow">&#x2192;</span>'
                            f'<span class="phase-pill" style="background:{PHASE_COLORS[lab]};border-color:{PHASE_COLORS[lab]};color:#fff;">{PHASE_SHORT[lab]}</span>'
                            f'<span style="color:{status_col};font-size:12px;font-weight:600;">Parent {status_txt}</span>'
                            f'</div>', unsafe_allow_html=True)
                for c in info["conflicts"]:
                    c_active = ev["state_before"][STATE_LABELS.index(c)] == 1.0
                    if c_active:
                        st.markdown(
                            f'<div class="dep-row">'
                            f'<span class="phase-pill" style="background:{PHASE_COLORS[lab]};border-color:{PHASE_COLORS[lab]};color:#fff;">{PHASE_SHORT[lab]}</span>'
                            f'<span class="conf-x">&#x2717;</span>'
                            f'<span class="phase-pill" style="background:{PHASE_COLORS[c]};border-color:{PHASE_COLORS[c]};color:#fff;">{PHASE_SHORT[c]}</span>'
                            f'<span style="color:#ef4444;font-size:12px;font-weight:600;">CONFLICT -- mutually exclusive</span>'
                            f'</div>', unsafe_allow_html=True)

    st.divider()

    # ═══════════════════════════════════════
    #  FULL EVENT LOG (table)
    # ═══════════════════════════════════════
    st.markdown("### Full Event Log")
    st.caption("All events in this scenario. Click column headers to sort.")

    rows = []
    for i, e in enumerate(sc_evts):
        rows.append({
            "#": i,
            "Step": e["step"],
            "Intersection": e["intersection"],
            "Action": e["action"],
            "Result": e["result"],
            "Tags": ", ".join(e["tags"]) + (" | gRPC" if e["event_type"]=="grpc" else ""),
            "CausalWatchdog Verdict": e["detail"] if e["detail"] else "Allowed -- all checks passed",
        })
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True,
                      column_config={
                          "Result": st.column_config.TextColumn(width="small"),
                          "CausalWatchdog Verdict": st.column_config.TextColumn(width="large"),
                      })

    with st.expander("Detailed Event Cards", expanded=False):
        for i, ev2 in enumerate(sc_evts):
            _render_card(ev2, compact=True, idx=i)

    st.divider()

    # ═══════════════════════════════════════
    #  SYSTEM RULES
    # ═══════════════════════════════════════
    st.markdown("### System Rules")
    st.caption("The causal dependency matrix and conflict pairs that govern all CausalWatchdog decisions. "
               "These are defined in the system configuration and enforced identically across all intersection nodes.")

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("#### Causal Dependency Matrix")
        st.caption("`CAUSAL_MATRIX[i][j] = 1` means phase *i* must be active for phase *j* to activate.")
        st.plotly_chart(_heatmap(CAUSAL_MATRIX, "#22c55e"), use_container_width=True, key="cm")
    with col_b:
        st.markdown("#### Conflict Pair Matrix")
        st.caption("Phases that are mutually exclusive -- safety constraints preventing opposing traffic flow.")
        conf = [[0]*7 for _ in range(7)]
        for a, b in CONFLICT_PAIRS:
            conf[a][b] = 1; conf[b][a] = 1
        st.plotly_chart(_heatmap(conf, "#ef4444"), use_container_width=True, key="cfm")

    # Dependency flow diagram (HTML)
    st.markdown("#### Dependency & Conflict Summary")
    st.caption("How each phase relates to others in the causal hierarchy.")

    dep_rows = []
    for j in range(7):
        lab = STATE_LABELS[j]
        info = DEP_INFO[lab]
        dep_rows.append({
            "Phase": PHASE_FULL[lab],
            "Short Name": PHASE_SHORT[lab],
            "Required Parent(s)": ", ".join(PHASE_FULL[p] for p in info["parents"]) if info["parents"] else "None (root state)",
            "Conflicts With": ", ".join(PHASE_FULL[c] for c in info["conflicts"]) if info["conflicts"] else "None",
            "Type": "Root" if info["is_root"] else "Dependent",
        })
    st.dataframe(pd.DataFrame(dep_rows), use_container_width=True, hide_index=True)

    # ── FOOTER ──
    st.divider()
    st.markdown(
        '<div style="text-align:center;color:#2a2a40;font-size:11px;padding:16px 0;">'
        'Multi-Agent Causal Dependency Maintenance &middot; '
        'Raft Consensus &middot; gRPC over Docker causal_net &middot; CausalWatchdog Enforcement'
        '</div>', unsafe_allow_html=True)


# ======================================================================
if __name__ == "__main__":
    main()
