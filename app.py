from io import BytesIO
import os
import pandas as pd
import streamlit as st
from fpdf import FPDF

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

from agent import ask_career_agent, ask_hr_agent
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
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@300;400;500;600;700&family=Sarabun:wght@400;500;600;700&display=swap');

    html, body, .stApp, [class*="css"], [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {
        font-family: 'Noto Sans Thai', 'Sarabun', sans-serif !important;
        font-size: 14.5px;
    }

    [data-testid="stChatMessage"], [data-testid="stChatMessage"] p, [data-testid="stMarkdownContainer"] p {
        font-family: 'Sarabun', 'Noto Sans Thai', sans-serif !important;
        font-size: 0.98rem !important;
        line-height: 1.65 !important;
    }

    .hero-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #2563eb 100%);
        color: #ffffff;
        padding: 1.5rem 1.8rem;
        border-radius: 16px;
        margin-bottom: 1.2rem;
    }
    .hero-title { font-size: 1.7rem; font-weight: 800; margin: 0 0 0.3rem 0; }
    .hero-subtitle { font-size: 0.92rem; color: #dbeafe; margin: 0; line-height: 1.5; }

    .hr-banner {
        background: linear-gradient(120deg, #1e1b4b 0%, #1d4ed8 60%, #0284c7 100%);
        color: #ffffff;
        padding: 1.1rem 1.4rem;
        border-radius: 14px;
        margin-bottom: 1rem;
    }
    .hr-banner-title { font-size: 1.35rem; font-weight: 700; margin: 0 0 0.15rem 0; }
    .hr-banner-sub { font-size: 0.88rem; color: #e0f2fe; margin: 0; }

    .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 3.5px solid #2563eb;
        border-radius: 12px;
        padding: 0.75rem 0.95rem;
    }
    .kpi-card.indigo { border-top-color: #4f46e5; }
    .kpi-card.teal { border-top-color: #0d9488; }
    .kpi-card.amber { border-top-color: #d97706; }
    .kpi-label { font-size: 0.78rem; color: #64748b; font-weight: 600; margin-bottom: 0.15rem; }
    .kpi-value { font-size: 1.45rem; font-weight: 800; color: #0f172a; line-height: 1.15; }
    .kpi-hint { font-size: 0.74rem; color: #475569; margin-top: 0.15rem; }

    .donut-panel {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 1rem 1.2rem;
        margin-bottom: 1rem;
    }
    .legend-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0.35rem 0;
        border-bottom: 1px dashed #f1f5f9;
        font-size: 0.88rem;
    }
    .legend-left { display: flex; align-items: center; gap: 0.5rem; color: #334155; }
    .legend-dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
    .legend-pct { font-weight: 700; color: #0f172a; }

    div[data-testid="stExpander"] {
        border-radius: 12px;
        margin-bottom: 0.45rem;
    }
    .stButton > button, .stDownloadButton > button {
        border-radius: 8px;
        font-weight: 600;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

DEMO_USERS = {
    "candidate@demo.com": {
        "password": os.environ.get("CANDIDATE_PASSWORD", "1234"),
        "role": "candidate",
        "display_name": "บัญชีผู้หางาน (Candidate)",
    },
    "hr@demo.com": {
        "password": os.environ.get("HR_PASSWORD", "admin123"),
        "role": "hr",
        "display_name": "บัญชีฝ่ายบุคคล (HR)",
    },
}


def _extract_pdf_text(uploaded_file) -> str:
    if PdfReader is None:
        raise RuntimeError("ยังไม่ได้ติดตั้ง pypdf")
    reader = PdfReader(BytesIO(uploaded_file.getvalue()))
    return "\n\n".join(
        p.extract_text().strip() for p in reader.pages if p.extract_text()
    )


def _find_thai_font() -> str | None:
    paths = [
        r"C:\Windows\Fonts\Tahoma.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    return next((p for p in paths if os.path.exists(p)), None)


def _build_candidate_pdf(cand: dict, score: int | None = None) -> bytes:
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
    if score is not None:
        pdf.cell(0, 7, _safe_text(f"Fit Score: {score}/100"), ln=True)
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


def _calculate_candidate_score(cand: dict, query: str = "") -> tuple[int, str]:
    name = (cand.get("name") or "").strip()
    role = (cand.get("target_role") or "").strip()
    contact = (cand.get("contact") or "").strip()
    resp = (cand.get("responsibilities") or "").strip()
    resume_text = (cand.get("resume_text") or "").strip()

    score = 0
    if name: score += 10
    if role: score += 15
    if contact: score += 10
    score += 20 if len(resp) >= 15 else (10 if resp else 0)
    score += 25 if len(resume_text) >= 200 else (15 if len(resume_text) >= 50 else (8 if resume_text else 0))

    combined = f"{name} {role} {contact} {resp} {resume_text}".lower()
    kw_pool = ["python", "sql", "data", "analyst", "excel", "power bi", "tableau", "react", "marketing", "ai"]
    matched = sum(1 for k in kw_pool if k in combined)
    score += min(matched * 4, 20)

    q = query.strip().lower()
    if q:
        terms = [t for t in q.split() if t]
        hits = sum(1 for t in terms if t in combined)
        score = min(100, score + int((hits / len(terms)) * 15)) if hits > 0 else max(15, score - 25)

    score = max(0, min(100, score))
    if score >= 80: level = "Strong Fit"
    elif score >= 60: level = "Good Fit"
    elif score >= 40: level = "Moderate"
    else: level = "Needs Info"
    return score, level


def _build_donut_html(
    title: str,
    center_value: str,
    center_label: str,
    items: list[tuple[str, str, int, str]],
):
    """สร้างการ์ด Donut Chart สไตล์เดียวกัน (items: [(label, sub_text, pct, color), ...])"""
    total_pct = sum(max(0, it[2]) for it in items)
    if total_pct <= 0:
        total_pct = 100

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
        st.markdown(
            f"<div style='font-weight:700; font-size:0.98rem; margin-bottom:0.4rem;'>{title}</div>",
            unsafe_allow_html=True,
        )
        for label, sub_text, pct, color in items:
            st.markdown(
                f"""
                <div class="legend-row">
                    <div class="legend-left">
                        <span class="legend-dot" style="background:{color};"></span>
                        <span style="font-weight:600;">{label}</span>
                        <span style="color:#64748b; font-size:0.8rem;">{sub_text}</span>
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
                <div style="
                    width:170px; height:170px; border-radius:50%;
                    background:conic-gradient({conic_css});
                    display:flex; align-items:center; justify-content:center;
                    box-shadow:0 4px 14px rgba(15, 23, 42, 0.08);
                ">
                    <div style="
                        width:110px; height:110px; border-radius:50%; background:#ffffff;
                        display:flex; flex-direction:column; align-items:center; justify-content:center;
                    ">
                        <div style="font-size:1.55rem; font-weight:800; color:#0f172a; line-height:1;">
                            {center_value}
                        </div>
                        <div style="font-size:0.75rem; font-weight:600; color:#64748b; margin-top:0.2rem;">
                            {center_label}
                        </div>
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
    items = []
    for i, (role_name, cnt) in enumerate(counts.items()):
        cnt_int = int(cnt)
        pct = round((cnt_int / total_count) * 100)
        items.append((role_name, f"({cnt_int} คน)", pct, palette[i % len(palette)]))

    _build_donut_html(
        title="📌 สัดส่วนผู้สมัครตามตำแหน่ง",
        center_value=f"{total_count:,}",
        center_label="ผู้สมัครรวม",
        items=items,
    )


def _render_score_donut(scored_items: list):
    """แสดงสรุปคะแนนผู้สมัครเป็น Donut Chart สไตล์เดียวกับด้านบน"""
    if not scored_items:
        return

    total_count = len(scored_items)
    avg_score = round(sum(item[1] for item in scored_items) / total_count)

    # จัดกลุ่มระดับคะแนนของผู้สมัครทั้งหมด
    tiers = [
        ("Strong Fit (80–100)", "#0d9488", sum(1 for item in scored_items if item[1] >= 80)),
        ("Good Fit (60–79)", "#2563eb", sum(1 for item in scored_items if 60 <= item[1] < 80)),
        ("Moderate (40–59)", "#d97706", sum(1 for item in scored_items if 40 <= item[1] < 60)),
        ("Needs Info (<40)", "#94a3b8", sum(1 for item in scored_items if item[1] < 40)),
    ]

    items = []
    for label, color, cnt in tiers:
        if cnt > 0:
            pct = round((cnt / total_count) * 100)
            items.append((label, f"({cnt} คน)", pct, color))

    _build_donut_html(
        title="⭐ สัดส่วนระดับคะแนนผู้สมัคร",
        center_value=f"{avg_score}",
        center_label="คะแนนเฉลี่ย",
        items=items,
    )


def _init_session_state():
    all_candidates = load_candidates()
    if "auth_user" not in st.session_state:
        st.session_state["auth_user"] = None
    if "current_candidate" not in st.session_state and all_candidates:
        st.session_state["current_candidate"] = all_candidates[0]
    if "candidate_chat_history" not in st.session_state:
        st.session_state["candidate_chat_history"] = []
    if "hr_chat_history" not in st.session_state:
        st.session_state["hr_chat_history"] = []
    if "pdf_extracted_text" not in st.session_state:
        st.session_state["pdf_extracted_text"] = ""
    if "last_uploaded_pdf_name" not in st.session_state:
        st.session_state["last_uploaded_pdf_name"] = ""
    if "form_nonce" not in st.session_state:
        st.session_state["form_nonce"] = 0
    if "form_initialized_nonce" not in st.session_state:
        st.session_state["form_initialized_nonce"] = -1
    if "hr_search_query" not in st.session_state:
        st.session_state["hr_search_query"] = ""


def _login_as(role: str):
    user_info = DEMO_USERS["candidate@demo.com"] if role == "candidate" else DEMO_USERS["hr@demo.com"]
    st.session_state["auth_user"] = {
        "email": "candidate@demo.com" if role == "candidate" else "hr@demo.com",
        "role": user_info["role"],
        "display_name": user_info["display_name"],
    }
    st.rerun()


def _render_login_sidebar():
    with st.sidebar:
        st.markdown("### 🔐 ระบบเข้าสู่ระบบ")
        auth_user = st.session_state.get("auth_user")

        if auth_user:
            role_label = "ผู้หางาน" if auth_user["role"] == "candidate" else "HR"
            st.success(f"**{auth_user['display_name']}**")
            st.caption(f"`{auth_user['email']}`")
            if st.button("🚪 ออกจากระบบ", use_container_width=True):
                st.session_state["auth_user"] = None
                st.rerun()
            return

        email = st.text_input("อีเมล", placeholder="candidate@demo.com หรือ hr@demo.com")
        password = st.text_input("รหัสผ่าน", type="password")

        if st.button("เข้าสู่ระบบ", type="primary", use_container_width=True):
            user_rec = DEMO_USERS.get(email.strip().lower())
            if user_rec and password == user_rec["password"]:
                st.session_state["auth_user"] = {
                    "email": email.strip().lower(),
                    "role": user_rec["role"],
                    "display_name": user_rec["display_name"],
                }
                st.rerun()
            else:
                st.error("อีเมลหรือรหัสผ่านไม่ถูกต้อง")

        st.divider()
        st.caption("⚡ ล็อกอินด่วน")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("ผู้สมัคร", use_container_width=True, key="login_cand"): _login_as("candidate")
        with c2:
            if st.button("HR", use_container_width=True, key="login_hr"): _login_as("hr")


def _render_landing_screen():
    st.markdown(
        """
        <div class="hero-card">
            <div class="hero-title">💼 AI Resume Screening & Career Coaching</div>
            <p class="hero-subtitle">
                ระบบจัดการและคัดกรองเรซูเม่ด้วย AI อัจฉริยะ อัปโหลด PDF ได้ทันที พร้อมโค้ชแนะแนวอาชีพสำหรับผู้หางาน และแดชบอร์ดสรุปคะแนนสำหรับ HR
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    b1, b2, _ = st.columns([1.2, 1.2, 3.6])
    with b1:
        if st.button("🧑‍💼 ใช้งานฝั่งผู้สมัคร", type="primary", use_container_width=True): _login_as("candidate")
    with b2:
        if st.button("📊 ใช้งานฝั่ง HR", use_container_width=True): _login_as("hr")


def _render_candidate_portal():
    st.markdown("### 🧑‍💼 Candidate Portal & AI Career Coach")

    current_cand = st.session_state.get("current_candidate")
    if current_cand:
        m1, m2 = st.columns(2)
        with m1: st.metric("ผู้สมัครปัจจุบัน", current_cand.get("name", "-"))
        with m2: st.metric("ตำแหน่งที่สนใจ", current_cand.get("target_role", "-"))

    nonce = st.session_state["form_nonce"]
    k_name = f"cand_name_{nonce}"
    k_contact = f"cand_contact_{nonce}"
    k_role = f"cand_role_{nonce}"
    k_resp = f"cand_resp_{nonce}"
    k_resume = f"cand_resume_{nonce}"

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
                st.session_state["pdf_extracted_text"] = txt
                st.session_state["candidate_chat_history"] = []
                if txt:
                    st.session_state[k_resume] = txt
                    st.success(f"ดึงข้อมูลจาก {uploaded_pdf.name} เรียบร้อยแล้ว (รีเซ็ตแชท AI)")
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
                responsibilities = st.text_area("ประสบการณ์สำคัญ", height=85, key=k_resp)

            resume_text = st.text_area("เนื้อหาเรซูเม่", height=140, key=k_resume)

            if st.form_submit_button("💾 บันทึกโปรไฟล์", type="primary"):
                saved = save_candidate(name.strip(), contact.strip(), target_role.strip(), responsibilities.strip(), resume_text.strip())
                st.session_state["current_candidate"] = saved
                st.session_state["candidate_chat_history"] = []
                st.session_state["form_nonce"] = nonce + 1
                st.success("บันทึกข้อมูลเรียบร้อยแล้ว")
                st.rerun()

    st.markdown("#### 💬 คุยกับ AI Career Coach")
    head_col, clear_col = st.columns([5, 1])
    with clear_col:
        if st.session_state["candidate_chat_history"] and st.button("🗑️ ล้างแชท", key="cand_clear_chat", use_container_width=True):
            st.session_state["candidate_chat_history"] = []
            st.rerun()

    active_profile = st.session_state.get("current_candidate") or {"name": "-", "target_role": "-", "responsibilities": "-", "resume_text": ""}

    for msg in st.session_state["candidate_chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_msg = st.chat_input("ถาม AI Coach (เช่น ควรปรับแก้เรซูเม่ตรงไหน หรือเตรียมสัมภาษณ์อย่างไร)...")
    if user_msg:
        st.session_state["candidate_chat_history"].append({"role": "user", "content": user_msg})
        with st.chat_message("user"): st.markdown(user_msg)
        with st.chat_message("assistant"):
            with st.spinner("AI กำลังคิดคำแนะนำ..."):
                reply = ask_career_agent(active_profile, user_msg)
            st.markdown(reply)
        st.session_state["candidate_chat_history"].append({"role": "assistant", "content": reply})


def _render_hr_dashboard():
    st.markdown(
        """
        <div class="hr-banner">
            <div class="hr-banner-title">📊 HR Dashboard & Talent Analytics</div>
            <p class="hr-banner-sub">สรุปสัดส่วนผู้สมัคร คะแนนความเหมาะสมรายบุคคล และสั่งงาน AI Talent Assistant</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    candidates = load_candidates()
    active_query = st.session_state["hr_search_query"].strip().lower()

    if candidates:
        scored_items = [
            (c, *_calculate_candidate_score(c, active_query), idx)
            for idx, c in enumerate(candidates)
        ]

        total_cand = len(candidates)
        roles = [c.get("target_role", "").strip() for c in candidates if c.get("target_role", "").strip()]
        unique_roles = len(set(roles))
        avg_score = int(sum(item[1] for item in scored_items) / total_cand)
        top_score = max(item[1] for item in scored_items)

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(f'<div class="kpi-card"><div class="kpi-label">👥 ผู้สมัครทั้งหมด</div><div class="kpi-value">{total_cand}</div><div class="kpi-hint">ในระบบ</div></div>', unsafe_allow_html=True)
        with k2:
            st.markdown(f'<div class="kpi-card indigo"><div class="kpi-label">🎯 ตำแหน่งงาน</div><div class="kpi-value">{unique_roles}</div><div class="kpi-hint">สายงานที่สนใจ</div></div>', unsafe_allow_html=True)
        with k3:
            st.markdown(f'<div class="kpi-card teal"><div class="kpi-label">📊 คะแนนเฉลี่ย</div><div class="kpi-value">{avg_score}</div><div class="kpi-hint">จาก 100 คะแนน</div></div>', unsafe_allow_html=True)
        with k4:
            st.markdown(f'<div class="kpi-card amber"><div class="kpi-label">🏆 คะแนนสูงสุด</div><div class="kpi-value">{top_score}</div><div class="kpi-hint">ผู้สมัครอันดับ 1</div></div>', unsafe_allow_html=True)

        st.write("")
        _render_donut_overview(candidates)
        _render_score_donut(scored_items)

        st.markdown("<div style='font-weight:700; font-size:0.95rem; margin-bottom:0.3rem;'>📋 สรุปอันดับและคะแนนผู้สมัคร</div>", unsafe_allow_html=True)
        ranked = sorted(scored_items, key=lambda x: x[1], reverse=True)
        st.dataframe(
            pd.DataFrame([
                {
                    "อันดับ": rank,
                    "ชื่อ-นามสกุล": c.get("name", "-"),
                    "ตำแหน่งที่สนใจ": c.get("target_role", "-"),
                    "คะแนน": f"{sc}/100",
                    "ระดับ": lvl,
                    "ข้อมูลติดต่อ": c.get("contact", "-"),
                }
                for rank, (c, sc, lvl, _) in enumerate(ranked, 1)
            ]),
            hide_index=True,
            use_container_width=True,
        )

    st.write("")
    st.markdown("<div style='font-weight:700; font-size:0.95rem;'>🔍 ค้นหาและดูโปรไฟล์ผู้สมัคร</div>", unsafe_allow_html=True)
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
    for idx, c in enumerate(candidates):
        sc, lvl = _calculate_candidate_score(c, active_q)
        content = f"{c.get('name', '')} {c.get('target_role', '')} {c.get('contact', '')} {c.get('responsibilities', '')} {c.get('resume_text', '')}".lower()
        if not active_q or active_q in content:
            filtered.append((c, sc, lvl, idx))

    filtered.sort(key=lambda x: x[1], reverse=True)
    st.caption(f"แสดง {len(filtered)} จาก {len(candidates)} รายการ (เรียงตามคะแนน)")

    if not filtered:
        st.info("ยังไม่มีข้อมูลผู้สมัคร หรือไม่พบผลลัพธ์ที่ตรงกับคำค้นหา")
    else:
        for pos, (cand, score, level, orig_idx) in enumerate(filtered, 1):
            cand_id = str(cand.get("id", orig_idx))
            with st.expander(f"#{pos} {cand.get('name', '-')} — 🎯 {cand.get('target_role', '-')} | ⭐ {score}/100 ({level})"):
                col_info, col_bar = st.columns([1, 2])
                with col_info:
                    st.write(f"**ติดต่อ:** {cand.get('contact', '-')}")
                with col_bar:
                    st.progress(score / 100)

                st.write(f"**ประสบการณ์:** {cand.get('responsibilities', '-')}")
                st.text_area("Resume", cand.get("resume_text", ""), height=100, disabled=True, key=f"txt_{cand_id}")

                cdl, cdel = st.columns([3, 1])
                with cdl:
                    pdf_data = _build_candidate_pdf(cand, score)
                    st.download_button(
                        "📄 ดาวน์โหลด PDF",
                        data=pdf_data,
                        file_name=f"resume_{cand.get('name', 'cand')}.pdf",
                        mime="application/pdf",
                        key=f"dl_{cand_id}",
                    )
                with cdel:
                    if st.button("🗑️ ลบคนนี้", key=f"del_{cand_id}", use_container_width=True):
                        delete_candidate(cand_id)
                        st.rerun()

    st.divider()
    st.markdown("#### 🤖 AI HR Talent Assistant")

    for msg in st.session_state["hr_chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    hr_in = st.chat_input("สั่งงาน HR Agent (เช่น ช่วยสรุปคนที่เหมาะกับ Data Analyst และคำถามสัมภาษณ์)...")
    if hr_in:
        st.session_state["hr_chat_history"].append({"role": "user", "content": hr_in})
        with st.chat_message("user"): st.markdown(hr_in)
        with st.chat_message("assistant"):
            with st.spinner("AI กำลังวิเคราะห์..."):
                ans = ask_hr_agent(candidates, hr_in)
            st.markdown(ans)
        st.session_state["hr_chat_history"].append({"role": "assistant", "content": ans})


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
