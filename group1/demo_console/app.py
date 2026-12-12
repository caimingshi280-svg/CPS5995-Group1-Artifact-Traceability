"""
Group 1 Requirements — Demo Console
CPS 5995 Capstone · Requirement Agent + Group supervision
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backends.agent_runner import (  # noqa: E402
    build_channel_message,
    load_text,
    stream_agent_run,
)
from backends.consolidator import (  # noqa: E402
    build_baseline_payload,
    review_samples,
    student_rows,
    suggested_decisions,
)

st.set_page_config(
    page_title="Requirement Agent Console · Group 1",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,560;9..144,700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

:root {
  --ink: #0E1A24;
  --muted: #5A6A78;
  --panel: #F7F9FB;
  --line: #C9D3DC;
  --teal: #1F6F8B;
  --teal-deep: #15566B;
  --live: #C45D2A;
  --ok: #2F6F4E;
  --out: #8B3A3A;
  --mist: #E6ECF0;
  --shadow: 0 10px 30px rgba(14, 26, 36, 0.08);
}

html, body, [class*="css"] {
  font-family: "IBM Plex Sans", sans-serif;
  color: var(--ink);
}

.stApp {
  background:
    radial-gradient(1200px 500px at 10% -10%, rgba(31,111,139,0.16), transparent 55%),
    radial-gradient(900px 420px at 100% 0%, rgba(196,93,42,0.10), transparent 50%),
    linear-gradient(180deg, #DDE5EC 0%, var(--mist) 40%, #E9EEF2 100%);
}

/* Hide Streamlit chrome clutter */
#MainMenu, footer, header { visibility: hidden; }
div[data-testid="stToolbar"] { display: none; }

.hero {
  background: linear-gradient(135deg, #0E1A24 0%, #163247 55%, #1F6F8B 120%);
  color: #F4F7FA;
  border-radius: 18px;
  padding: 1.35rem 1.6rem 1.25rem;
  margin-bottom: 1.1rem;
  box-shadow: var(--shadow);
  position: relative;
  overflow: hidden;
}
.hero::after {
  content: "";
  position: absolute;
  right: -40px; top: -60px;
  width: 220px; height: 220px;
  border: 28px solid rgba(244,247,250,0.06);
  border-radius: 50%;
}
.hero-kicker {
  font-family: "IBM Plex Mono", monospace;
  font-size: 0.78rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  opacity: 0.78;
  margin-bottom: 0.35rem;
}
.hero h1 {
  font-family: "Fraunces", Georgia, serif;
  font-weight: 700;
  font-size: 1.85rem;
  line-height: 1.15;
  margin: 0 0 0.45rem 0;
}
.hero p {
  margin: 0;
  max-width: 62rem;
  opacity: 0.9;
  font-size: 0.98rem;
}
.hero-meta {
  margin-top: 0.85rem;
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.28rem 0.7rem;
  border-radius: 999px;
  border: 1px solid rgba(244,247,250,0.22);
  background: rgba(244,247,250,0.08);
  font-size: 0.8rem;
  font-family: "IBM Plex Mono", monospace;
}

.panel {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 1rem 1.05rem 1.05rem;
  box-shadow: var(--shadow);
  min-height: 420px;
}
.panel-title {
  font-family: "Fraunces", Georgia, serif;
  font-size: 1.15rem;
  margin: 0 0 0.15rem 0;
}
.panel-sub {
  color: var(--muted);
  font-size: 0.86rem;
  margin-bottom: 0.85rem;
}
.step-rail {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin: 0.4rem 0 0.9rem;
}
.step {
  font-family: "IBM Plex Mono", monospace;
  font-size: 0.72rem;
  padding: 0.28rem 0.55rem;
  border-radius: 8px;
  border: 1px solid var(--line);
  color: var(--muted);
  background: #EEF3F7;
}
.step.active {
  color: #fff;
  background: var(--teal);
  border-color: var(--teal);
}
.step.done {
  color: var(--ok);
  background: #E5F2EA;
  border-color: #B7D7C4;
}

.req-card {
  border-left: 3px solid var(--teal);
  background: #F0F5F8;
  padding: 0.55rem 0.7rem;
  margin-bottom: 0.45rem;
  border-radius: 0 10px 10px 0;
  animation: rise 0.35s ease;
}
.req-id {
  font-family: "IBM Plex Mono", monospace;
  font-size: 0.75rem;
  color: var(--teal-deep);
  font-weight: 600;
}
.req-text { font-size: 0.88rem; margin-top: 0.15rem; }

.log-box {
  font-family: "IBM Plex Mono", monospace;
  font-size: 0.78rem;
  background: #101820;
  color: #D7E6EF;
  border-radius: 12px;
  padding: 0.75rem 0.85rem;
  min-height: 110px;
  max-height: 160px;
  overflow-y: auto;
  margin-bottom: 0.75rem;
}
.log-line { opacity: 0.92; margin-bottom: 0.2rem; }
.log-line::before { content: "› "; color: #7FB7C9; }

.json-box {
  font-family: "IBM Plex Mono", monospace;
  font-size: 0.72rem;
  background: #12202B;
  color: #E4EEF4;
  border-radius: 12px;
  padding: 0.8rem;
  max-height: 280px;
  overflow: auto;
  white-space: pre-wrap;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 0.5rem;
  margin: 0.6rem 0 0.9rem;
}
.stat {
  background: #EEF3F7;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 0.55rem 0.65rem;
  text-align: center;
}
.stat b {
  display: block;
  font-family: "Fraunces", Georgia, serif;
  font-size: 1.35rem;
  color: var(--teal-deep);
}
.stat span {
  font-size: 0.72rem;
  color: var(--muted);
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.bar-wrap { margin: 0.35rem 0 0.55rem; }
.bar-label {
  display: flex;
  justify-content: space-between;
  font-size: 0.8rem;
  margin-bottom: 0.15rem;
}
.bar-track {
  height: 10px;
  background: #D9E2EA;
  border-radius: 999px;
  overflow: hidden;
}
.bar-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--teal), #3A9BB5);
  border-radius: 999px;
}

.sample {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 0.7rem 0.8rem;
  margin-bottom: 0.55rem;
  background: #FBFCFD;
}
.sample h4 {
  margin: 0 0 0.35rem 0;
  font-size: 0.92rem;
  font-family: "Fraunces", Georgia, serif;
}
.sample .meta {
  font-family: "IBM Plex Mono", monospace;
  font-size: 0.72rem;
  color: var(--muted);
  margin-bottom: 0.35rem;
}
.badge {
  display: inline-block;
  padding: 0.15rem 0.5rem;
  border-radius: 6px;
  font-size: 0.72rem;
  font-family: "IBM Plex Mono", monospace;
  font-weight: 500;
}
.badge.accept { background: #E5F2EA; color: var(--ok); }
.badge.modify { background: #FFF1E4; color: var(--live); }
.badge.out { background: #F8E8E8; color: var(--out); }
.badge.add { background: #E7F0FA; color: var(--teal-deep); }

.handoff {
  margin-top: 0.7rem;
  padding: 0.75rem 0.85rem;
  border-radius: 12px;
  border: 1px dashed #8EB9C8;
  background: #EAF4F8;
  font-size: 0.9rem;
}
.handoff strong { color: var(--teal-deep); }

@keyframes rise {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

div.stButton > button {
  border-radius: 10px !important;
  font-weight: 600 !important;
  border: 1px solid transparent !important;
}
div.stButton > button[kind="primary"] {
  background: linear-gradient(180deg, #25829F, var(--teal-deep)) !important;
}
"""


def inject_css() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def init_state() -> None:
    defaults = {
        "stage": "idle",  # idle | running | drafted | published
        "logs": [],
        "requirements": [],
        "summary": None,
        "channel_msg": None,
        "decisions": {},
        "baseline": None,
        "consol_step": "compare",  # compare | review | baseline
        "page": "Agent Run",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def hero() -> None:
    st.markdown(
        """
        <div class="hero">
          <div class="hero-kicker">CPS 5995 · Group 1 Requirements</div>
          <h1>Requirement Agent Console</h1>
          <p>
            Watch a textual project description become testable shall-statements,
            publish on the multi-agent channel, then consolidate seven student packages
            into one Modeling-ready baseline under human supervision.
          </p>
          <div class="hero-meta">
            <span class="chip">Case · Traceability Framework</span>
            <span class="chip">Mode · Demo (deterministic)</span>
            <span class="chip">Advisor · Dr. Nasser Mustafa</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def step_rail(active: str) -> str:
    order = ["Load", "Draft", "Review", "Publish", "Merge"]
    mapping = {
        "idle": "Load",
        "running": "Draft",
        "drafted": "Review",
        "published": "Publish",
        "merged": "Merge",
    }
    current = mapping.get(active, "Load")
    cur_i = order.index(current)
    html = ['<div class="step-rail">']
    for i, name in enumerate(order):
        cls = "step"
        if i < cur_i:
            cls += " done"
        elif i == cur_i:
            cls += " active"
        html.append(f'<span class="{cls}">{name}</span>')
    html.append("</div>")
    return "".join(html)


def panel_head(title: str, subtitle: str) -> None:
    st.markdown(
        f'<p class="panel-title">{title}</p><p class="panel-sub">{subtitle}</p>',
        unsafe_allow_html=True,
    )


def render_agent_page() -> None:
    description = load_text("project_description_short.txt")
    prompt = load_text("prompt_requirement_agent.txt")

    left, mid, right = st.columns([1.05, 1.15, 1.05], gap="medium")

    with left:
        with st.container(border=True):
            panel_head("Input", "Textual project description + Requirement Agent prompt")
            st.markdown(
                step_rail(
                    st.session_state.stage if st.session_state.stage != "merged" else "published"
                ),
                unsafe_allow_html=True,
            )
            st.text_area(
                "Project description",
                value=description,
                height=220,
                key="desc_box",
            )
            with st.expander("Requirement Agent prompt", expanded=False):
                st.write(prompt)
            c1, c2 = st.columns(2)
            with c1:
                run = st.button("▶ Run Agent", type="primary", use_container_width=True)
            with c2:
                reset = st.button("Reset", use_container_width=True)

    if reset:
        for key in ["stage", "logs", "requirements", "summary", "channel_msg"]:
            st.session_state.pop(key, None)
        init_state()
        st.rerun()

    with mid:
        with st.container(border=True):
            panel_head("Process", "Live agent log and emerging shall-statements")
            log_placeholder = st.empty()
            list_placeholder = st.empty()
            status_placeholder = st.empty()

    def paint_logs(logs: list[str]) -> None:
        body = "".join(f'<div class="log-line">{x}</div>' for x in logs) or (
            '<div class="log-line">Waiting for Run Agent…</div>'
        )
        log_placeholder.markdown(f'<div class="log-box">{body}</div>', unsafe_allow_html=True)

    def paint_reqs(reqs: list[dict]) -> None:
        if not reqs:
            list_placeholder.info("Generated requirements will stream here.")
            return
        cards = []
        for r in reqs:
            cards.append(
                f'<div class="req-card"><div class="req-id">{r["id"]} · {r.get("priority","")}</div>'
                f'<div class="req-text">{r["text"]}</div></div>'
            )
        list_placeholder.markdown("".join(cards), unsafe_allow_html=True)

    paint_logs(st.session_state.logs)
    paint_reqs(st.session_state.requirements)
    if st.session_state.summary:
        s = st.session_state.summary
        status_placeholder.markdown(
            f"""
            <div class="stat-grid">
              <div class="stat"><b>{s['fr']}</b><span>Functional</span></div>
              <div class="stat"><b>{s['nfr']}</b><span>Non-functional</span></div>
              <div class="stat"><b>{s['total']}</b><span>Total drafted</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right:
        with st.container(border=True):
            panel_head("Output", "Channel handoff JSON for Modelling Agent")
            can_publish = bool(st.session_state.requirements) or st.session_state.stage in (
                "drafted",
                "published",
                "merged",
            )
            publish = st.button(
                "⇪ Publish to Channel",
                use_container_width=True,
                disabled=not can_publish,
                type="primary",
            )
            if publish and st.session_state.requirements:
                st.session_state.channel_msg = build_channel_message(
                    st.session_state.requirements
                )
                st.session_state.stage = "published"
                st.rerun()

            if st.session_state.channel_msg:
                msg = st.session_state.channel_msg
                st.markdown(
                    f"""
                    <div class="handoff">
                      <strong>Handoff ready</strong><br/>
                      {msg['from']} → {msg['to']}<br/>
                      message_id: {msg['message_id']}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="json-box">{json.dumps(msg, indent=2, ensure_ascii=False)}</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.info("Publish after the agent finishes drafting.")

    if run:
        st.session_state.stage = "running"
        st.session_state.logs = []
        st.session_state.requirements = []
        st.session_state.summary = None
        st.session_state.channel_msg = None
        for event in stream_agent_run(speed=1.15):
            if event["type"] == "log":
                st.session_state.logs.append(event["message"])
                paint_logs(st.session_state.logs)
            elif event["type"] == "requirement":
                st.session_state.requirements.append(event["item"])
                paint_reqs(st.session_state.requirements)
            elif event["type"] == "done":
                st.session_state.summary = event["summary"]
                st.session_state.stage = "drafted"
                st.rerun()


def render_bars(students: list[dict]) -> None:
    max_rows = max(s["approx_rows"] for s in students) or 1
    chunks = []
    for s in students:
        pct = int(100 * s["approx_rows"] / max_rows)
        chunks.append(
            f"""
            <div class="bar-wrap">
              <div class="bar-label"><span>{s['id']}</span><span>{s['scale_label']}</span></div>
              <div class="bar-track"><div class="bar-fill" style="width:{pct}%"></div></div>
            </div>
            """
        )
    st.markdown("".join(chunks), unsafe_allow_html=True)


def render_consolidation_page() -> None:
    students = student_rows()
    samples = review_samples()
    suggested = suggested_decisions()

    left, right = st.columns([1.1, 1.2], gap="medium")

    with left:
        with st.container(border=True):
            panel_head(
                "Seven packages · same case study",
                "Output size differs because prompt / review habits differ — not the source text.",
            )
            render_bars(students)
            st.caption("Student identities anonymised for presentation (Student 1–7).")

        st.write("")
        with st.container(border=True):
            panel_head("Decision counters", "Updates live as you supervise rows")
            counts = {"Accept": 0, "Modify": 0, "OUT": 0, "Add": 0}
            for d in st.session_state.decisions.values():
                if d in counts:
                    counts[d] += 1
            st.markdown(
                f"""
                <div class="stat-grid" style="grid-template-columns:repeat(4,1fr);">
                  <div class="stat"><b>{counts['Accept']}</b><span>Accept</span></div>
                  <div class="stat"><b>{counts['Modify']}</b><span>Modify</span></div>
                  <div class="stat"><b>{counts['OUT']}</b><span>OUT</span></div>
                  <div class="stat"><b>{counts['Add']}</b><span>Add</span></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with right:
        with st.container(border=True):
            panel_head(
                "Human supervision",
                "Apply Accept / Modify / OUT / Add on representative rows",
            )

            for sample in samples:
                sid = sample["id"]
                current = st.session_state.decisions.get(sid)
                badge = ""
                if current:
                    badge = f'<span class="badge {current.lower()}">{current}</span>'
                st.markdown(
                    f"""
                    <div class="sample">
                      <h4>{sample['student']} · {sid} {badge}</h4>
                      <div class="meta">Draft</div>
                      <div>{sample['draft']}</div>
                      <div class="meta" style="margin-top:0.45rem;">AI comment</div>
                      <div>{sample['ai_comment']}</div>
                      <div class="meta" style="margin-top:0.45rem;">Student comment</div>
                      <div>{sample['student_comment']}</div>
                      <div class="meta" style="margin-top:0.45rem;">Suggested · {sample['suggested']}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                cols = st.columns(4)
                for i, label in enumerate(["Accept", "Modify", "OUT", "Add"]):
                    if cols[i].button(label, key=f"{sid}_{label}", use_container_width=True):
                        st.session_state.decisions[sid] = label
                        st.session_state.consol_step = "review"
                        st.rerun()

            auto, build = st.columns(2)
            with auto:
                if st.button("Apply suggested decisions", use_container_width=True):
                    st.session_state.decisions = dict(suggested)
                    st.rerun()
            with build:
                if st.button("◆ Build Baseline", type="primary", use_container_width=True):
                    st.session_state.baseline = build_baseline_payload()
                    st.session_state.stage = "merged"
                    st.session_state.consol_step = "baseline"
                    st.rerun()

            if st.session_state.baseline:
                base = st.session_state.baseline
                st.markdown(
                    f"""
                    <div class="handoff">
                      <strong>Baseline built</strong> — {base['brq_count']} BRQ + {base['bnfr_count']} BNFR<br/>
                      {base['handoff']}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                for item in base["functional"][:6]:
                    st.markdown(
                        f'<div class="req-card"><div class="req-id">{item["id"]}</div>'
                        f'<div class="req-text">{item["text"]}</div></div>',
                        unsafe_allow_html=True,
                    )
                st.caption(
                    "Showing first 6 BRQ rows — full set BRQ-01..14 + BNFR-01..05 in thesis baseline."
                )


def main() -> None:
    inject_css()
    init_state()
    hero()
    # Allow deep-link: http://localhost:8501/?view=consol
    view = ""
    try:
        view = str(st.query_params.get("view", "") or "").lower()
    except Exception:
        view = ""
    # Sync radio from ?view= BEFORE the widget is created
    if view in ("consol", "consolidation", "2"):
        st.session_state.main_stage_radio = "② Group Consolidation"
    elif view in ("agent", "1", "run"):
        st.session_state.main_stage_radio = "① Agent Run"

    page = st.radio(
        "Stage",
        ["① Agent Run", "② Group Consolidation"],
        horizontal=True,
        label_visibility="collapsed",
        key="main_stage_radio",
    )
    # Large clickable buttons (more reliable for demo recording)
    b1, b2 = st.columns(2)
    with b1:
        if st.button("Open ① Agent Run", use_container_width=True, key="goto_agent"):
            st.query_params["view"] = "agent"
            st.rerun()
    with b2:
        if st.button("Open ② Group Consolidation", use_container_width=True, key="goto_consol"):
            st.query_params["view"] = "consol"
            st.rerun()
    st.write("")
    # Prefer explicit ?view= over radio session memory (avoids stuck Consolidation)
    if view in ("consol", "consolidation", "2"):
        render_consolidation_page()
    elif view in ("agent", "1", "run"):
        render_agent_page()
    elif page.startswith("②"):
        render_consolidation_page()
    else:
        render_agent_page()


if __name__ == "__main__":
    main()
