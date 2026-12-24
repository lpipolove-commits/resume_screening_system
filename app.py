from io import BytesIO
import os
import pandas as pd
import streamlit as st
from fpdf import FPDF

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

from agent import (
    ask_career_agent,
    ask_hr_agent,
    check_resume_authenticity,
    evaluate_candidate_against_jd,
)
import storage as storage_mod
from storage import (
    clear_all_candidates,
    delete_candidate,
    load_candidates,
    save_candidate,
)

st.set_page_config(
    page_title="AI Resume Screening & Career Coaching",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Thai:wght@300;400;500;600;700&display=swap');

    html, body, .stApp, [class*="css"], [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {
        font-family: 'IBM Plex Sans Thai', sans-serif !important;
        font-size: 15.5px !important;
        color: #1e293b;
        background-color: #f8fafc;
    }

    [data-testid="stChatMessage"], [data-testid="stChatMessage"] p, [data-testid="stMarkdownContainer"] p {
        font-family: 'IBM Plex Sans Thai', sans-serif !important;
        font-size: 1rem !important;
        line-height: 1.75 !important;
    }

    h1, h2, h3, h4 {
        font-family: 'IBM Plex Sans Thai', sans-serif !important;
        font-weight: 700 !important;
        color: #0f172a !important;
        letter-spacing: -0.01em;
    }

    .hero-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e40af 100%);
        color: #ffffff;
        padding: 1.8rem 2rem;
        border-radius: 18px;
        margin-bottom: 1.4rem;
        box-shadow: 0 10px 25px rgba(15, 23, 42, 0.08);
    }
    .hero-title { font-size: 1.85rem; font-weight: 700; margin: 0 0 0.4rem 0; }
    .hero-subtitle { font-size: 1rem; color: #e2e8f0; margin: 0; line-height: 1.65; }

    .hr-banner {
        background: linear-gradient(120deg, #1e293b 0%, #1d4ed8 100%);
        color: #ffffff;
        padding: 1.3rem 1.6rem;
        border-radius: 16px;
        margin-bottom: 1.2rem;
    }
    .hr-banner-title { font-size: 1.45rem; font-weight: 700; margin: 0 0 0.25rem 0; }
    .hr-banner-sub { font-size: 0.95rem; color: #dbeafe; margin: 0; }

    .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 4px solid #2563eb;
        border-radius: 14px;
        padding: 1rem 1.15rem;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.03);
    }
    .kpi-card.indigo { border-top-color: #4f46e5; }
    .kpi-card.teal { border-top-color: #0d9488; }
    .kpi-card.amber { border-top-color: #d97706; }
    .kpi-label { font-size: 0.85rem; color: #64748b; font-weight: 600; margin-bottom: 0.2rem; }
    .kpi-value { font-size: 1.75rem; font-weight: 700; color: #0f172a; line-height: 1.2; }
    .kpi-hint { font-size: 0.8rem; color: #475569; margin-top: 0.2rem; }

    .donut-panel, .compare-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 16px;
        padding: 1.2rem 1.35rem;
        margin-bottom: 1rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
    }
    .legend-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0.4rem 0;
        border-bottom: 1px dashed #e2e8f0;
        font-size: 0.92rem;
    }
    .legend-left { display: flex; align-items: center; gap: 0.55rem; color: #334155; }
    .legend-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
    .legend-pct { font-weight: 700; color: #0f172a; }

    div[data-testid="stExpander"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        margin-bottom: 0.6rem;
    }

    .stButton > button, .stDownloadButton > button {
        border-radius: 10px;
        font-weight: 600;
        padding: 0.45rem 1rem;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def _get_config(key: str, default: str = "") -> str:
    val = os.environ.get(key)
    if not val:
        try:
            val = st.secrets.get(key)
        except Exception:
            val = None
    return str(val if val is not None else default).strip()


APP_MODE = _get_config("APP_MODE", "demo").lower()
IS_DEMO_MODE = APP_MODE != "production"

USERS = {
    _get_config("CANDIDATE_EMAIL", "candidate@demo.com").lower(): {
        "password": _get_config("CANDIDATE_PASSWORD", "1234" if IS_DEMO_MODE else ""),
        "role": "candidate",
        "display_name": "บัญชีผู้หางาน (Candidate)",
    },
    _get_config("HR_EMAIL", "hr@demo.com").lower(): {
        "password": _get_config("HR_PASSWORD", "admin123" if IS_DEMO_MODE else ""),
        "role": "hr",
        "display_name": "บัญชีฝ่ายบุคคล (HR)",
    },
}


def _get_chat(scope: str, candidate_id: str = "global") -> list[dict]:
    loader = getattr(storage_mod, "load_chat_history", None)
    if callable(loader):
        try:
            return loader(scope, candidate_id)
        except Exception:
            pass
    store = st.session_state.setdefault("_chat_store", {})
    return list(store.get(f"{scope}:{candidate_id}", []))


def _append_chat(scope: str, role: str, content: str, candidate_id: str = "global") -> None:
    appender = getattr(storage_mod, "append_chat_message", None)
    if callable(appender):
        try:
            appender(scope, role, content, candidate_id)
            return
        except Exception:
            pass
    store = st.session_state.setdefault("_chat_store", {})
    key = f"{scope}:{candidate_id}"
    hist = list(store.get(key, []))
    hist.append({"role": role, "content": content})
    store[key] = hist


def _clear_chat(scope: str, candidate_id: str = "global") -> None:
    clearer = getattr(storage_mod, "clear_chat_history", None)
    if callable(clearer):
        try:
            clearer(scope, candidate_id)
            return
        except Exception:
            pass
    store = st.session_state.setdefault("_chat_store", {})
    store.pop(f"{scope}:{candidate_id}", None)


def _extract_pdf_text(uploaded_file) -> str:
    if PdfReader is None:
        raise RuntimeError("ยังไม่ได้ติดตั้ง pypdf")
    reader = PdfReader(BytesIO(uploaded_file.getvalue()))
    return "\n\n".join(p.extract_text().strip() for p in reader.pages if p.extract_text())


def _find_thai_font() -> str | None:
    paths = [
        r"C:\Windows\Fonts\Tahoma.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    return next((p for p in paths if os.path.exists(p)), None)


def _build_candidate_pdf(cand: dict, eval_info: dict | None = None) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    font_path = _find_thai_font()
    if font_path:
        try:
            pdf.add_font("CustomFont", "", font_path, uni=True)
            font_name = "CustomFont"
        except Exception:
            font_name = "Helvetica"
    else:
        font_name = "Helvetica"

    def _safe_text(t: str) -> str:
        s = str(t or "-")
        return s.encode("latin-1", "replace").decode("latin-1") if font_name == "Helvetica" else s

    pdf.set_font(font_name, size=15)
    pdf.cell(0, 9, _safe_text("Candidate Resume & Profile Report"), ln=True)
    pdf.ln(2)

    pdf.set_font(font_name, size=10)
    pdf.cell(0, 7, _safe_text(f"Name: {cand.get('name', '-')}"), ln=True)
    pdf.cell(0, 7, _safe_text(f"Target Role: {cand.get('target_role', '-')}"), ln=True)
    if eval_info:
        pdf.cell(
            0,
            7,
            _safe_text(
                f"Fit Score: {eval_info['score']}/100 ({eval_info['level']}) | "
                f"Skills {eval_info['skills_score']} / Exp {eval_info['exp_score']} / Complete {eval_info['completeness_score']}"
            ),
            ln=True,
        )
    pdf.cell(0, 7, _safe_text(f"Contact: {cand.get('contact', '-')}"), ln=True)
    pdf.ln(3)

    pdf.set_font(font_name, size=11)
    pdf.cell(0, 7, _safe_text("Responsibilities & Experience:"), ln=True)
    pdf.set_font(font_name, size=9)
    pdf.multi_cell(0, 5, _safe_text(cand.get("responsibilities", "-")))
    pdf.ln(3)

    pdf.set_font(font_name, size=11)
    pdf.cell(0, 7, _safe_text("Resume Content:"), ln=True)
    pdf.set_font(font_name, size=9)
    pdf.multi_cell(0, 5, _safe_text(cand.get("resume_text", "-")))

    out = pdf.output(dest="S")
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def _build_donut_html(title: str, center_value: str, center_label: str, items: list[tuple[str, str, int, str]]):
    total_pct = sum(max(0, it[2]) for it in items) or 100
    gradient_parts = []
    current_deg = 0.0
    for _, _, pct, color in items:
        val = max(0, pct)
        sweep_deg = (val / total_pct) * 360.0
        next_deg = current_deg + sweep_deg
        gap = min(1.5, sweep_deg * 0.04)
        s_start = current_deg + (gap / 2 if sweep_deg > 3 else 0)
        s_end = max(s_start, next_deg - (gap / 2 if sweep_deg > 3 else 0))
        gradient_parts.append(f"{color} {s_start:.2f}deg {s_end:.2f}deg")
        if gap > 0 and sweep_deg > 3:
            gradient_parts.append(f"#ffffff {s_end:.2f}deg {next_deg:.2f}deg")
        current_deg = next_deg

    conic_css = ", ".join(gradient_parts) if gradient_parts else "#e2e8f0 0deg 360deg"

    st.markdown('<div class="donut-panel">', unsafe_allow_html=True)
    c_left, c_right = st.columns([1.25, 1], vertical_alignment="center")
    with c_left:
        st.markdown(f"<div style='font-weight:700; font-size:1.05rem; margin-bottom:0.5rem;'>{title}</div>", unsafe_allow_html=True)
        for label, sub_text, pct, color in items:
            st.markdown(
                f"""
                <div class="legend-row">
                    <div class="legend-left">
                        <span class="legend-dot" style="background:{color};"></span>
                        <span style="font-weight:600;">{label}</span>
                        <span style="color:#64748b; font-size:0.84rem;">{sub_text}</span>
                    </div>
                    <span class="legend-pct">{pct}%</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
    with c_right:
        st.markdown(
            f"""
            <div style="display:flex; justify-content:center; align-items:center;">
                <div style="width:170px; height:170px; border-radius:50%; background:conic-gradient({conic_css}); display:flex; align-items:center; justify-content:center; box-shadow:0 4px 14px rgba(15, 23, 42, 0.08);">
                    <div style="width:110px; height:110px; border-radius:50%; background:#ffffff; display:flex; flex-direction:column; align-items:center; justify-content:center;">
                        <div style="font-size:1.6rem; font-weight:700; color:#0f172a; line-height:1;">{center_value}</div>
                        <div style="font-size:0.8rem; font-weight:600; color:#64748b; margin-top:0.2rem;">{center_label}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)


def _render_donut_overview(candidates: list[dict]):
    roles = [(c.get("target_role") or "ไม่ระบุตำแหน่ง").strip() for c in candidates]
    counts = pd.Series(roles).value_counts()
    total_count = int(counts.sum())
    if total_count <= 0:
        return
    palette = ["#4f46e5", "#0284c7", "#0d9488", "#d97706", "#7c3aed", "#db2777"]
    items = [
        (role_name, f"({int(cnt)} คน)", round((int(cnt) / total_count) * 100), palette[i % len(palette)])
        for i, (role_name, cnt) in enumerate(counts.items())
    ]
    _build_donut_html("📌 สัดส่วนผู้สมัครตามตำแหน่ง", f"{total_count:,}", "ผู้สมัครรวม", items)


def _render_score_donut(eval_records: list[tuple[dict, dict, int]]):
    if not eval_records:
        return
    total_count = len(eval_records)
    avg_score = round(sum(ev["score"] for _, ev, _ in eval_records) / total_count)
    tiers = [
        ("Strong Fit (80–100)", "#0d9488", sum(1 for _, ev, _ in eval_records if ev["score"] >= 80)),
        ("Good Fit (60–79)", "#2563eb", sum(1 for _, ev, _ in eval_records if 60 <= ev["score"] < 80)),
        ("Moderate (40–59)", "#d97706", sum(1 for _, ev, _ in eval_records if 40 <= ev["score"] < 60)),
        ("Needs Info (<40)", "#94a3b8", sum(1 for _, ev, _ in eval_records if ev["score"] < 40)),
    ]
    items = [(label, f"({cnt} คน)", round((cnt / total_count) * 100), color) for label, color, cnt in tiers if cnt > 0]
    _build_donut_html("⭐ สัดส่วนระดับคะแนนผู้สมัคร", f"{avg_score}", "คะแนนเฉลี่ย", items)


def _init_session_state():
    all_candidates = load_candidates()
    if "auth_user" not in st.session_state:
        st.session_state["auth_user"] = None
    if "current_candidate" not in st.session_state and all_candidates:
        st.session_state["current_candidate"] = all_candidates[0]
    if "last_uploaded_pdf_name" not in st.session_state:
        st.session_state["last_uploaded_pdf_name"] = ""
    if "form_nonce" not in st.session_state:
        st.session_state["form_nonce"] = 0
    if "form_initialized_nonce" not in st.session_state:
        st.session_state["form_initialized_nonce"] = -1
    if "hr_search_query" not in st.session_state:
        st.session_state["hr_search_query"] = ""
    if "hr_jd_text" not in st.session_state:
        st.session_state["hr_jd_text"] = ""
    if "pending_hr_prompt" not in st.session_state:
        st.session_state["pending_hr_prompt"] = ""
    if "auth_check_results" not in st.session_state:
        st.session_state["auth_check_results"] = {}


def _login_as(role: str):
    if not IS_DEMO_MODE:
        return
    for email, rec in USERS.items():
        if rec["role"] == role:
            st.session_state["auth_user"] = {
                "email": email,
                "role": rec["role"],
                "display_name": rec["display_name"],
            }
            st.rerun()


def _render_login_sidebar():
    with st.sidebar:
        st.markdown("### 🔐 ระบบเข้าสู่ระบบ")
        auth_user = st.session_state.get("auth_user")
        if auth_user:
            st.success(f"**{auth_user['display_name']}**")
            st.caption(f"`{auth_user['email']}`")
            if st.button("🚪 ออกจากระบบ", use_container_width=True):
                st.session_state["auth_user"] = None
                st.rerun()
            return

        email = st.text_input("อีเมล", placeholder="กรอกอีเมลบัญชี")
        password = st.text_input("รหัสผ่าน", type="password")
        if st.button("เข้าสู่ระบบ", type="primary", use_container_width=True):
            user_rec = USERS.get(email.strip().lower())
            if user_rec and user_rec["password"] and password == user_rec["password"]:
                st.session_state["auth_user"] = {
                    "email": email.strip().lower(),
                    "role": user_rec["role"],
                    "display_name": user_rec["display_name"],
                }
                st.rerun()
            else:
                st.error("อีเมลหรือรหัสผ่านไม่ถูกต้อง")

        if IS_DEMO_MODE:
            st.divider()
            st.caption("⚡ ล็อกอินด่วน (Demo Mode)")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("ผู้สมัคร", use_container_width=True, key="login_cand"):
                    _login_as("candidate")
            with c2:
                if st.button("HR", use_container_width=True, key="login_hr"):
                    _login_as("hr")


def _render_landing_screen():
    st.markdown(
        """
        <div class="hero-card">
            <div class="hero-title">💼 AI Resume Screening & Career Coaching</div>
            <p class="hero-subtitle">ระบบคัดกรองเรซูเม่ ตรวจสอบความน่าเชื่อถือของข้อมูล และแนะแนวอาชีพด้วย AI อัจฉริยะ ใช้งานง่าย อ่านสบายตา</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if IS_DEMO_MODE:
        b1, b2, _ = st.columns([1.2, 1.2, 3.6])
        with b1:
            if st.button("🧑‍💼 ใช้งานฝั่งผู้สมัคร", type="primary", use_container_width=True):
                _login_as("candidate")
        with b2:
            if st.button("📊 ใช้งานฝั่ง HR", use_container_width=True):
                _login_as("hr")
    else:
        st.info("กรุณาเข้าสู่ระบบผ่านแถบด้านซ้ายเพื่อเริ่มใช้งาน")


def _render_candidate_portal():
    st.markdown("### 🧑‍💼 Candidate Portal & AI Career Coach")
    current_cand = st.session_state.get("current_candidate") or {}
    cand_id = str(current_cand.get("id") or "draft")

    if current_cand:
        m1, m2 = st.columns(2)
        with m1:
            st.metric("ผู้สมัครปัจจุบัน", current_cand.get("name", "-"))
        with m2:
            st.metric("ตำแหน่งที่สนใจ", current_cand.get("target_role", "-"))

    nonce = st.session_state["form_nonce"]
    k_name, k_contact, k_role, k_resp, k_resume = (
        f"cand_name_{nonce}",
        f"cand_contact_{nonce}",
        f"cand_role_{nonce}",
        f"cand_resp_{nonce}",
        f"cand_resume_{nonce}",
    )

    if st.session_state["form_initialized_nonce"] != nonce:
        if nonce == 0 and current_cand:
            st.session_state[k_name] = current_cand.get("name", "")
            st.session_state[k_contact] = current_cand.get("contact", "")
            st.session_state[k_role] = current_cand.get("target_role", "")
            st.session_state[k_resp] = current_cand.get("responsibilities", "")
            st.session_state[k_resume] = current_cand.get("resume_text", "")
        else:
            for k in [k_name, k_contact, k_role, k_resp, k_resume]:
                st.session_state[k] = ""
        st.session_state["form_initialized_nonce"] = nonce

    with st.expander("📝 แก้ไข / อัปเดตข้อมูลเรซูเม่", expanded=False):
        uploaded_pdf = st.file_uploader("อัปโหลดเรซูเม่ (PDF)", type=["pdf"], key=f"pdf_up_{nonce}")
        if uploaded_pdf is not None and uploaded_pdf.name != st.session_state["last_uploaded_pdf_name"]:
            try:
                txt = _extract_pdf_text(uploaded_pdf)
                st.session_state["last_uploaded_pdf_name"] = uploaded_pdf.name
                _clear_chat("candidate", cand_id)
                if txt:
                    st.session_state[k_resume] = txt
                    st.success(f"ดึงข้อมูลจาก {uploaded_pdf.name} เรียบร้อยแล้ว")
                    st.rerun()
            except Exception as e:
                st.error(f"ไม่สามารถอ่าน PDF: {e}")

        with st.form(f"cand_form_{nonce}"):
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("ชื่อ-นามสกุล", key=k_name)
                contact = st.text_input("ข้อมูลติดต่อ", key=k_contact)
            with c2:
                target_role = st.text_input("ตำแหน่งที่สนใจ", key=k_role)
                responsibilities = st.text_area("ประสบการณ์สำคัญ", height=90, key=k_resp)
            resume_text = st.text_area("เนื้อหาเรซูเม่", height=150, key=k_resume)

            if st.form_submit_button("💾 บันทึกโปรไฟล์", type="primary"):
                saved = save_candidate(
                    name.strip(),
                    contact.strip(),
                    target_role.strip(),
                    responsibilities.strip(),
                    resume_text.strip(),
                )
                st.session_state["current_candidate"] = saved
                st.session_state["last_uploaded_pdf_name"] = ""
                st.session_state["form_nonce"] = nonce + 1
                st.success("บันทึกข้อมูลเรียบร้อยแล้ว")
                st.rerun()

    st.markdown("#### 💬 คุยกับ AI Career Coach")
    _, clear_col = st.columns([5, 1])
    history = _get_chat("candidate", cand_id)
    with clear_col:
        if history and st.button("🗑️ ล้างแชท", key="cand_clear_chat", use_container_width=True):
            _clear_chat("candidate", cand_id)
            st.rerun()

    for msg in history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_msg = st.chat_input("ถาม AI Coach (เช่น ควรปรับแก้เรซูเม่ตรงไหน หรือเตรียมสัมภาษณ์อย่างไร)...")
    if user_msg:
        _append_chat("candidate", "user", user_msg, cand_id)
        with st.chat_message("user"):
            st.markdown(user_msg)
        with st.chat_message("assistant"):
            with st.spinner("AI กำลังคิดคำแนะนำ..."):
                reply = ask_career_agent(
                    current_cand or {"name": "-", "target_role": "-", "responsibilities": "-", "resume_text": ""},
                    user_msg,
                )
            st.markdown(reply)
        _append_chat("candidate", "assistant", reply, cand_id)


def _render_side_by_side_comparison(eval_records: list[tuple[dict, dict, int]]):
    if len(eval_records) < 2:
        return

    st.markdown("#### ⚖️ เปรียบเทียบผู้สมัครแบบเคียงข้างกัน (Side-by-Side)")
    options_map = {
        f"{c.get('name', '-')} ({c.get('target_role', '-')}) — {ev['score']}/100": (c, ev)
        for c, ev, _ in sorted(eval_records, key=lambda x: x[1]["score"], reverse=True)
    }
    default_keys = list(options_map.keys())[: min(3, len(options_map))]
    selected_labels = st.multiselect(
        "เลือกผู้สมัครเพื่อเปรียบเทียบ (แนะนำ 2–3 คน)",
        options=list(options_map.keys()),
        default=default_keys,
        max_selections=3,
        key="hr_compare_select",
    )

    if len(selected_labels) >= 2:
        cols = st.columns(len(selected_labels))
        for col, lbl in zip(cols, selected_labels):
            cand, ev = options_map[lbl]
            with col:
                st.markdown('<div class="compare-card">', unsafe_allow_html=True)
                st.markdown(f"**👤 {cand.get('name', '-')}**")
                st.caption(f"🎯 {cand.get('target_role', '-')} | 📞 {cand.get('contact', '-')}")
                st.metric("Fit Score", f"{ev['score']}/100", ev["level"])
                st.progress(ev["score"] / 100)
                st.write(f"- **Skills:** {ev['skills_score']}/100")
                st.write(f"- **Experience:** {ev['exp_score']}/100")
                st.write(f"- **Completeness:** {ev['completeness_score']}/100")
                kw_text = ", ".join(ev["matched_keywords"]) if ev["matched_keywords"] else "-"
                st.caption(f"**คีย์เวิร์ดตรง:** {kw_text}")
                st.caption(f"**เหตุผล:** {ev['reason']}")
                st.markdown("</div>", unsafe_allow_html=True)


def _render_hr_dashboard():
    st.markdown(
        """
        <div class="hr-banner">
            <div class="hr-banner-title">📊 HR Dashboard & Authenticity Check</div>
            <p class="hr-banner-sub">คัดกรองคะแนนเทียบ Job Description ตรวจสอบความน่าเชื่อถือของเรซูเม่ และเปรียบเทียบผู้สมัครได้ในที่เดียว</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    candidates = load_candidates()

    with st.expander("📄 เกณฑ์ตำแหน่งงาน / Job Description (ใช้คำนวณคะแนน Fit Score)", expanded=bool(st.session_state["hr_jd_text"])):
        jd_input = st.text_area(
            "วาง Job Description หรือทักษะสำคัญของตำแหน่งที่เปิดรับ",
            value=st.session_state["hr_jd_text"],
            height=95,
            placeholder="เช่น ต้องการ Data Analyst ที่ใช้ Python, SQL, Power BI ได้ และมีประสบการณ์วิเคราะห์ยอดขาย...",
        )
        st.session_state["hr_jd_text"] = jd_input

    jd_text = st.session_state["hr_jd_text"].strip()
    eval_records = [
        (c, evaluate_candidate_against_jd(c, jd_text), idx)
        for idx, c in enumerate(candidates)
    ]

    tab_overview, tab_verify, tab_ai = st.tabs([
        "📊 ภาพรวมและอันดับ",
        "🔍 ตรวจสอบความน่าเชื่อถือ & เทียบคน",
        "🤖 ผู้ช่วย HR (AI)",
    ])

    # ---------- TAB 1: ภาพรวมและอันดับ ----------
    with tab_overview:
        if not candidates:
            st.info("ยังไม่มีข้อมูลผู้สมัครในระบบ กรุณาให้ผู้สมัครอัปโหลดหรือกรอกเรซูเม่ก่อนนะครับ")
        else:
            total_cand = len(candidates)
            roles = [c.get("target_role", "").strip() for c in candidates if c.get("target_role", "").strip()]
            avg_score = int(sum(ev["score"] for _, ev, _ in eval_records) / total_cand)
            top_score = max(ev["score"] for _, ev, _ in eval_records)

            k1, k2, k3, k4 = st.columns(4)
            with k1:
                st.markdown(f'<div class="kpi-card"><div class="kpi-label">👥 ผู้สมัครทั้งหมด</div><div class="kpi-value">{total_cand}</div><div class="kpi-hint">ในระบบ</div></div>', unsafe_allow_html=True)
            with k2:
                st.markdown(f'<div class="kpi-card indigo"><div class="kpi-label">🎯 ตำแหน่งงาน</div><div class="kpi-value">{len(set(roles))}</div><div class="kpi-hint">สายงานที่สนใจ</div></div>', unsafe_allow_html=True)
            with k3:
                st.markdown(f'<div class="kpi-card teal"><div class="kpi-label">📊 คะแนนเฉลี่ย</div><div class="kpi-value">{avg_score}</div><div class="kpi-hint">จาก 100 คะแนน</div></div>', unsafe_allow_html=True)
            with k4:
                st.markdown(f'<div class="kpi-card amber"><div class="kpi-label">🏆 คะแนนสูงสุด</div><div class="kpi-value">{top_score}</div><div class="kpi-hint">อันดับ 1</div></div>', unsafe_allow_html=True)

            st.write("")
            d1, d2 = st.columns(2)
            with d1:
                _render_donut_overview(candidates)
            with d2:
                _render_score_donut(eval_records)

            ranked = sorted(eval_records, key=lambda x: x[1]["score"], reverse=True)
            summary_df = pd.DataFrame([
                {
                    "อันดับ": rank,
                    "ชื่อ-นามสกุล": c.get("name", "-"),
                    "ตำแหน่ง": c.get("target_role", "-"),
                    "รวม": ev["score"],
                    "Skills": ev["skills_score"],
                    "Exp": ev["exp_score"],
                    "Complete": ev["completeness_score"],
                    "ระดับ": ev["level"],
                    "ติดต่อ": c.get("contact", "-"),
                    "คีย์เวิร์ดที่ตรง": ", ".join(ev["matched_keywords"]),
                    "เหตุผล": ev["reason"],
                }
                for rank, (c, ev, _) in enumerate(ranked, 1)
            ])

            t_head, t_export = st.columns([4, 1.3], vertical_alignment="center")
            with t_head:
                st.markdown("<div style='font-weight:700; font-size:1.05rem;'>📋 สรุปอันดับและคะแนนผู้สมัคร</div>", unsafe_allow_html=True)
            with t_export:
                csv_bytes = summary_df.to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    "📥 ส่งออกตาราง (CSV)",
                    data=csv_bytes,
                    file_name="hr_candidate_ranking.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            st.dataframe(summary_df, hide_index=True, use_container_width=True)

    # ---------- TAB 2: ตรวจสอบความน่าเชื่อถือ & เทียบคน ----------
    with tab_verify:
        if not candidates:
            st.info("ยังไม่มีข้อมูลผู้สมัครในระบบ")
        else:
            _render_side_by_side_comparison(eval_records)
            st.divider()

            c_s, c_b = st.columns([4, 1])
            with c_s:
                sq = st.text_input(
                    "ค้นหา",
                    value=st.session_state["hr_search_query"],
                    placeholder="ค้นหาตามชื่อ, ตำแหน่ง หรือทักษะ...",
                    label_visibility="collapsed",
                )
                st.session_state["hr_search_query"] = sq
            with c_b:
                if st.button("🧹 ล้างทั้งหมด", use_container_width=True, key="hr_clear_btn"):
                    clear_all_candidates()
                    st.session_state.pop("current_candidate", None)
                    st.session_state["hr_search_query"] = ""
                    st.session_state["auth_check_results"] = {}
                    st.rerun()

            q_tags = ["Data", "Python", "Marketing", "SQL", "รีเซ็ต"]
            t_cols = st.columns(len(q_tags) + 4)
            for i, t in enumerate(q_tags):
                with t_cols[i]:
                    if t == "รีเซ็ต":
                        if st.button("รีเซ็ต", key="tag_reset"):
                            st.session_state["hr_search_query"] = ""
                            st.rerun()
                    elif st.button(t, key=f"tag_{t}"):
                        st.session_state["hr_search_query"] = t
                        st.rerun()

            active_q = st.session_state["hr_search_query"].strip().lower()
            filtered = []
            for c, ev, orig_idx in eval_records:
                content = f"{c.get('name', '')} {c.get('target_role', '')} {c.get('contact', '')} {c.get('responsibilities', '')} {c.get('resume_text', '')}".lower()
                if not active_q or active_q in content:
                    filtered.append((c, ev, orig_idx))

            filtered.sort(key=lambda x: x[1]["score"], reverse=True)
            st.caption(f"แสดง {len(filtered)} จาก {len(candidates)} รายการ (เรียงตาม Fit Score)")

            for pos, (cand, ev, orig_idx) in enumerate(filtered, 1):
                cand_id = str(cand.get("id", orig_idx))
                with st.expander(f"#{pos} {cand.get('name', '-')} — 🎯 {cand.get('target_role', '-')} | ⭐ {ev['score']}/100 ({ev['level']})"):
                    b1, b2, b3 = st.columns(3)
                    with b1:
                        st.metric("Skills Fit", f"{ev['skills_score']}/100")
                    with b2:
                        st.metric("Experience", f"{ev['exp_score']}/100")
                    with b3:
                        st.metric("Completeness", f"{ev['completeness_score']}/100")
                    st.progress(ev["score"] / 100)
                    st.caption(
                        f"เหตุผล: {ev['reason']}"
                        + (f" | คีย์เวิร์ดที่ตรง: {', '.join(ev['matched_keywords'])}" if ev["matched_keywords"] else "")
                    )
                    st.write(f"**ติดต่อ:** {cand.get('contact', '-')} | **ประสบการณ์:** {cand.get('responsibilities', '-')}")
                    st.text_area("Resume", cand.get("resume_text", ""), height=100, disabled=True, key=f"txt_{cand_id}")

                    # ปุ่มตรวจสอบความน่าเชื่อถือ
                    c_auth, c_dl, c_del = st.columns([2.2, 1.8, 1])
                    with c_auth:
                        if st.button("🛡️ ตรวจความน่าเชื่อถือ / ซ้ำซ้อน", key=f"auth_{cand_id}", use_container_width=True):
                            with st.spinner("กำลังตรวจความซ้ำซ้อนและวิเคราะห์ความสมเหตุสมผล..."):
                                res = check_resume_authenticity(cand, candidates)
                                st.session_state["auth_check_results"][cand_id] = res
                    with c_dl:
                        st.download_button(
                            "📄 ดาวน์โหลด PDF",
                            data=_build_candidate_pdf(cand, ev),
                            file_name=f"resume_{cand.get('name', 'cand')}.pdf",
                            mime="application/pdf",
                            key=f"dl_{cand_id}",
                            use_container_width=True,
                        )
                    with c_del:
                        if st.button("🗑️ ลบ", key=f"del_{cand_id}", use_container_width=True):
                            delete_candidate(cand_id)
                            st.session_state["auth_check_results"].pop(cand_id, None)
                            st.rerun()

                    # แสดงผลการตรวจความน่าเชื่อถือ (ถ้ามี)
                    auth_res = st.session_state["auth_check_results"].get(cand_id)
                    if auth_res:
                        sim_pct = auth_res["similarity_pct"]
                        sim_to = auth_res["similar_to"]
                        status = auth_res["dup_status"]
                        if sim_pct >= 70:
                            st.error(f"⚠️ **{status}** — ความคล้ายคลึงสูงสุด {sim_pct}% (คล้ายกับ: {sim_to})")
                        elif sim_pct >= 45:
                            st.warning(f"🟡 **{status}** — ความคล้ายคลึงสูงสุด {sim_pct}% (คล้ายกับ: {sim_to})")
                        else:
                            st.success(f"✅ **{status}** — ความคล้ายคลึงสูงสุด {sim_pct}%")
                        st.markdown(f"**ผลการวิเคราะห์ความน่าเชื่อถือจาก AI:**\n\n{auth_res['ai_analysis']}")

    # ---------- TAB 3: ผู้ช่วย HR (AI) ----------
    with tab_ai:
        st.markdown("#### 🤖 AI HR Talent Assistant & Authenticity Advisor")

        qa1, qa2, qa3, qa4 = st.columns(4)
        with qa1:
            if st.button("🏆 เทียบ Top 3", use_container_width=True):
                st.session_state["pending_hr_prompt"] = "เปรียบเทียบผู้สมัคร Top 3 ตามเกณฑ์ JD พร้อมจุดแข็งและจุดอ่อน"
        with qa2:
            if st.button("🛡️ หาจุดน่าสงสัย", use_container_width=True):
                st.session_state["pending_hr_prompt"] = "ช่วยตรวจสอบว่าผู้สมัครคนไหนมีข้อมูลที่น่าสงสัย ไม่สมเหตุสมผล หรือเขียนแบบลอยๆ เหมือนคัดลอกเทมเพลตมา"
        with qa3:
            if st.button("🎤 ร่างคำถามจับโป๊ะ", use_container_width=True):
                st.session_state["pending_hr_prompt"] = "ร่างคำถามสัมภาษณ์เชิงลึก 2 ข้อต่อคน เพื่อยืนยันว่าผู้สมัครมีประสบการณ์และทักษะตามที่เขียนไว้จริง"
        with qa4:
            if st.button("🗑️ ล้างแชท HR", use_container_width=True):
                _clear_chat("hr", "global")
                st.rerun()

        hr_history = _get_chat("hr", "global")
        for msg in hr_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        hr_in = st.chat_input("สั่งงาน HR Agent...") or st.session_state.pop("pending_hr_prompt", "")
        if hr_in:
            _append_chat("hr", "user", hr_in, "global")
            with st.chat_message("user"):
                st.markdown(hr_in)
            with st.chat_message("assistant"):
                with st.spinner("AI กำลังวิเคราะห์..."):
                    ans = ask_hr_agent(candidates, hr_in, job_description=jd_text)
                st.markdown(ans)
            _append_chat("hr", "assistant", ans, "global")


def main():
    _init_session_state()
    _render_login_sidebar()

    auth_user = st.session_state.get("auth_user")
    if not auth_user:
        _render_landing_screen()
        return

    if auth_user["role"] == "candidate":
        _render_candidate_portal()
    elif auth_user["role"] == "hr":
        _render_hr_dashboard()


if __name__ == "__main__":
    main()
