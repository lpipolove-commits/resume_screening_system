from io import BytesIO
import os
import altair as alt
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
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@300;400;500;600;700;800&family=Sarabun:wght@400;500;600;700&display=swap');

    :root {
        --app-font: 'Noto Sans Thai', 'Sarabun', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    html, body, .stApp, [class*="css"], [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {
        font-family: var(--app-font) !important;
        font-size: 15px;
        line-height: 1.65;
    }

    /* ฟอนต์ส่วนคำตอบของ AI Agent และข้อความแชทให้อ่านง่าย สบายตา */
    [data-testid="stChatMessage"],
    [data-testid="stChatMessage"] p,
    [data-testid="stChatMessage"] li,
    [data-testid="stChatMessage"] span,
    [data-testid="stChatMessage"] div,
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li {
        font-family: 'Sarabun', 'Noto Sans Thai', sans-serif !important;
        font-size: 1.02rem !important;
        line-height: 1.75 !important;
        letter-spacing: 0.01em;
    }

    [data-testid="stChatMessage"] code,
    [data-testid="stMarkdownContainer"] code {
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important;
        font-size: 0.9em !important;
    }

    [data-testid="stChatInput"] textarea,
    input, textarea, select {
        font-family: var(--app-font) !important;
    }

    .stApp {
        background: linear-gradient(180deg, #f8fafc 0%, #eef2ff 50%, #f8fafc 100%);
    }
    .hero-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 55%, #2563eb 100%);
        color: #ffffff;
        padding: 2rem 2.25rem;
        border-radius: 20px;
        box-shadow: 0 14px 30px -10px rgba(30, 58, 138, 0.35);
        margin-bottom: 1.5rem;
    }
    .hero-badge {
        display: inline-block;
        background: rgba(255, 255, 255, 0.16);
        border: 1px solid rgba(255, 255, 255, 0.25);
        color: #e0f2fe;
        padding: 0.25rem 0.75rem;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
        margin-bottom: 0.75rem;
    }
    .hero-title {
        font-size: 2rem;
        font-weight: 800;
        margin: 0 0 0.5rem 0;
        line-height: 1.25;
    }
    .hero-subtitle {
        font-size: 1rem;
        color: #dbeafe;
        margin: 0;
        max-width: 780px;
        line-height: 1.65;
    }
    .hr-banner {
        background: linear-gradient(120deg, #1e1b4b 0%, #1d4ed8 60%, #0284c7 100%);
        color: #ffffff;
        padding: 1.4rem 1.75rem;
        border-radius: 18px;
        margin-bottom: 1.2rem;
        box-shadow: 0 10px 24px -8px rgba(29, 78, 216, 0.3);
    }
    .hr-banner-title {
        font-size: 1.55rem;
        font-weight: 800;
        margin: 0 0 0.25rem 0;
    }
    .hr-banner-sub {
        font-size: 0.95rem;
        color: #e0f2fe;
        margin: 0;
    }
    .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 4px solid #2563eb;
        border-radius: 14px;
        padding: 1rem 1.15rem;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
    }
    .kpi-card.teal {
        border-top-color: #0d9488;
    }
    .kpi-card.indigo {
        border-top-color: #4f46e5;
    }
    .kpi-card.amber {
        border-top-color: #d97706;
    }
    .kpi-label {
        font-size: 0.85rem;
        color: #64748b;
        font-weight: 600;
        margin-bottom: 0.25rem;
    }
    .kpi-value {
        font-size: 1.65rem;
        font-weight: 800;
        color: #0f172a;
        line-height: 1.2;
    }
    .kpi-hint {
        font-size: 0.8rem;
        color: #475569;
        margin-top: 0.25rem;
    }
    .donut-panel {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 16px;
        padding: 1.25rem 1.5rem;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
    }
    .legend-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0.35rem 0;
        border-bottom: 1px dashed #f1f5f9;
        font-size: 0.94rem;
    }
    .legend-left {
        display: flex;
        align-items: center;
        gap: 0.5rem;
        color: #334155;
        font-weight: 500;
    }
    .legend-dot {
        width: 10px;
        height: 10px;
        border-radius: 999px;
        display: inline-block;
    }
    .legend-pct {
        font-weight: 700;
        color: #0f172a;
    }
    .feature-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 16px;
        padding: 1.35rem 1.5rem;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
        height: 100%;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    .feature-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 24px rgba(15, 23, 42, 0.08);
    }
    .feature-icon {
        font-size: 1.6rem;
        margin-bottom: 0.5rem;
    }
    .feature-title {
        font-size: 1.1rem;
        font-weight: 700;
        color: #0f172a;
        margin-bottom: 0.35rem;
    }
    .feature-desc {
        font-size: 0.95rem;
        color: #475569;
        line-height: 1.6;
        margin: 0;
    }
    div[data-testid="stExpander"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
        margin-bottom: 0.6rem;
    }
    div[data-testid="stExpander"] summary {
        font-weight: 600;
        color: #0f172a;
    }
    .stButton > button, .stDownloadButton > button {
        border-radius: 10px;
        font-weight: 600;
        transition: all 0.15s ease;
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
        raise RuntimeError("ยังไม่ได้ติดตั้ง pypdf (รัน: pip install pypdf)")
    reader = PdfReader(BytesIO(uploaded_file.getvalue()))
    pages_text = []
    for page in reader.pages:
        extracted = page.extract_text() or ""
        if extracted.strip():
            pages_text.append(extracted.strip())
    return "\n\n".join(pages_text)


def _find_thai_font() -> str | None:
    candidates_fonts = [
        r"C:\Windows\Fonts\Tahoma.ttf",
        r"C:\Windows\Fonts\angsana.ttc",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ]
    for path in candidates_fonts:
        if os.path.exists(path):
            return path
    return None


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

    def _safe_text(text: str) -> str:
        s = str(text or "-")
        if font_name == "Helvetica":
            return s.encode("latin-1", "replace").decode("latin-1")
        return s

    pdf.set_font(font_name, size=16)
    pdf.cell(0, 10, _safe_text("Candidate Resume & Profile Report"), ln=True)
    pdf.ln(2)

    pdf.set_font(font_name, size=11)
    pdf.cell(0, 8, _safe_text(f"Name: {cand.get('name', '-')}"), ln=True)
    pdf.cell(0, 8, _safe_text(f"Target Role: {cand.get('target_role', '-')}"), ln=True)
    if score is not None:
        pdf.cell(0, 8, _safe_text(f"Candidate Fit Score: {score}/100"), ln=True)
    pdf.cell(0, 8, _safe_text(f"Contact: {cand.get('contact', '-')}"), ln=True)
    pdf.ln(4)

    pdf.set_font(font_name, size=12)
    pdf.cell(0, 8, _safe_text("Responsibilities & Key Experience:"), ln=True)
    pdf.set_font(font_name, size=10)
    pdf.multi_cell(0, 6, _safe_text(cand.get("responsibilities", "-")))
    pdf.ln(4)

    pdf.set_font(font_name, size=12)
    pdf.cell(0, 8, _safe_text("Resume Content:"), ln=True)
    pdf.set_font(font_name, size=10)
    pdf.multi_cell(0, 6, _safe_text(cand.get("resume_text", "-")))

    output = pdf.output(dest="S")
    if isinstance(output, (bytes, bytearray)):
        return bytes(output)
    return output.encode("latin-1")


def _calculate_candidate_score(cand: dict, query: str = "") -> tuple[int, str]:
    name = (cand.get("name") or "").strip()
    role = (cand.get("target_role") or "").strip()
    contact = (cand.get("contact") or "").strip()
    resp = (cand.get("responsibilities") or "").strip()
    resume_text = (cand.get("resume_text") or "").strip()

    score = 0
    if name:
        score += 10
    if role:
        score += 15
    if contact:
        score += 10
    if len(resp) >= 15:
        score += 20
    elif resp:
        score += 10

    if len(resume_text) >= 250:
        score += 25
    elif len(resume_text) >= 60:
        score += 15
    elif resume_text:
        score += 8

    combined_lower = f"{name} {role} {contact} {resp} {resume_text}".lower()
    keywords = [
        "python", "sql", "data", "analyst", "excel", "power bi", "tableau",
        "react", "javascript", "java", "machine learning",
        "ai", "management", "project", "communication", "sales", "finance",
    ]
    matched_kw = sum(1 for kw in keywords if kw in combined_lower)
    score += min(matched_kw * 4, 20)

    q = query.strip().lower()
    if q:
        terms = [t for t in q.split() if t]
        if terms:
            hits = sum(1 for t in terms if t in combined_lower)
            q_bonus = int((hits / len(terms)) * 15)
            if hits == 0:
                score = max(15, score - 25)
            else:
                score = min(100, score + q_bonus)

    score = max(0, min(100, score))
    if score >= 80:
        level = "โดดเด่นมาก (Strong Fit)"
    elif score >= 60:
        level = "เหมาะสมดี (Good Fit)"
    elif score >= 40:
        level = "พอใช้ / ควรเติมข้อมูล (Moderate)"
    else:
        level = "ข้อมูลน้อย (Needs Info)"
    return score, level


def _render_donut_overview(candidates: list[dict]):
    roles = [
        (c.get("target_role") or "ไม่ระบุตำแหน่ง").strip()
        for c in candidates
    ]
    counts = pd.Series(roles).value_counts()
    total_count = int(counts.sum())

    palette = [
        "#6e699c",
        "#a47ec8",
        "#c9e8ea",
        "#2171c7",
        "#0d9488",
        "#d97706",
    ]

    df_donut = pd.DataFrame({
        "Category": counts.index.tolist(),
        "Count": counts.values.tolist(),
    })
    df_donut["Percent"] = (df_donut["Count"] / total_count * 100).round(0).astype(int)
    df_donut["Color"] = [palette[i % len(palette)] for i in range(len(df_donut))]

    st.markdown(
        """
        <div class="donut-panel">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.5rem;">
                <span style="font-weight:700; font-size:1.05rem; color:#0f172a;">
                    Total candidates by target role
                </span>
                <span style="font-size:0.82rem; color:#64748b; background:#f8fafc; border:1px solid #e2e8f0; padding:0.2rem 0.6rem; border-radius:8px;">
                    Role Breakdown
                </span>
            </div>
        """,
        unsafe_allow_html=True,
    )

    col_leg, col_chart = st.columns([1.05, 1.45], vertical_alignment="center")

    with col_leg:
        for _, row in df_donut.iterrows():
            st.markdown(
                f"""
                <div class="legend-row">
                    <div class="legend-left">
                        <span class="legend-dot" style="background:{row['Color']};"></span>
                        <span>{row['Category']} ({row['Count']})</span>
                    </div>
                    <span class="legend-pct">{row['Percent']}%</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with col_chart:
        color_scale = alt.Scale(
            domain=df_donut["Category"].tolist(),
            range=df_donut["Color"].tolist(),
        )

        arc = (
            alt.Chart(df_donut)
            .mark_arc(innerRadius=68, outerRadius=108, stroke="#ffffff", strokeWidth=3)
            .encode(
                theta=alt.Theta(field="Count", type="quantitative"),
                color=alt.Color(field="Category", type="nominal", scale=color_scale, legend=None),
                tooltip=[
                    alt.Tooltip("Category:N", title="ตำแหน่ง"),
                    alt.Tooltip("Count:Q", title="จำนวนผู้สมัคร"),
                    alt.Tooltip("Percent:Q", title="สัดส่วน (%)"),
                ],
            )
        )

        pct_text = (
            alt.Chart(df_donut[df_donut["Percent"] >= 6])
            .mark_text(radius=88, fill="#ffffff", fontSize=13, fontWeight="bold")
            .encode(
                theta=alt.Theta(field="Count", type="quantitative", stack=True),
                text=alt.Text("LabelPct:N"),
            )
            .transform_calculate(LabelPct="datum.Percent + '%'")
        )

        center_num = (
            alt.Chart(pd.DataFrame({"val": [f"{total_count:,}"]}))
            .mark_text(y=-8, fontSize=24, fontWeight="bold", color="#0f172a")
            .encode(text="val:N")
        )
        center_sub = (
            alt.Chart(pd.DataFrame({"sub": ["Total"]}))
            .mark_text(y=14, fontSize=13, color="#64748b")
            .encode(text="sub:N")
        )

        chart = (arc + pct_text + center_num + center_sub).properties(height=240)
        st.altair_chart(chart, use_container_width=True)

    st.markdown("</div>", unsafe_allow_html=True)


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
    if role == "candidate":
        st.session_state["auth_user"] = {
            "email": "candidate@demo.com",
            "role": "candidate",
            "display_name": "บัญชีผู้หางาน (Candidate)",
        }
    else:
        st.session_state["auth_user"] = {
            "email": "hr@demo.com",
            "role": "hr",
            "display_name": "บัญชีฝ่ายบุคคล (HR)",
        }
    st.rerun()


def _render_login_sidebar():
    with st.sidebar:
        st.markdown("### 🔐 ระบบเข้าสู่ระบบ")
        auth_user = st.session_state.get("auth_user")

        if auth_user:
            role_label = "ผู้หางาน (Candidate)" if auth_user["role"] == "candidate" else "ฝ่ายบุคคล (HR)"
            st.success(f"**{auth_user['display_name']}**")
            st.caption(f"บทบาท: {role_label} · `{auth_user['email']}`")

            if st.button("🚪 ออกจากระบบ", use_container_width=True):
                st.session_state["auth_user"] = None
                st.rerun()
            return

        email = st.text_input("อีเมลบัญชี", placeholder="candidate@demo.com หรือ hr@demo.com")
        password = st.text_input("รหัสผ่าน", type="password", placeholder="กรอกรหัสผ่าน")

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
                st.error("อีเมลหรือรหัสผ่านไม่ถูกต้องครับ")

        st.divider()
        st.caption("⚡ ล็อกอินด่วนสำหรับทดสอบ")
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("ผู้สมัคร", use_container_width=True, key="sidebar_login_cand"):
                _login_as("candidate")
        with col_b:
            if st.button("HR", use_container_width=True, key="sidebar_login_hr"):
                _login_as("hr")


def _render_landing_screen():
    st.markdown(
        """
        <div class="hero-card">
            <div class="hero-badge">✨ AI-Powered Talent & Career Platform</div>
            <div class="hero-title">💼 AI Resume Screening & Career Coaching</div>
            <p class="hero-subtitle">
                ยกระดับการสมัครงานและการคัดกรองบุคลากรด้วย AI อัจฉริยะ อัปโหลดเรซูเม่ PDF ได้ทันที
                พร้อมโค้ชแนะแนวอาชีพส่วนตัวสำหรับผู้หางาน และแดชบอร์ดค้นหาผู้สมัคร + ส่งออก PDF สำหรับทีม HR
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            """
            <div class="feature-card">
                <div class="feature-icon">📄</div>
                <div class="feature-title">Smart PDF Resume Reader</div>
                <p class="feature-desc">อัปโหลดไฟล์เรซูเม่ PDF และดึงข้อความเข้าสู่ระบบอัตโนมัติ แก้ไขและบันทึกโปรไฟล์ได้ง่ายในคลิกเดียว</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """
            <div class="feature-card">
                <div class="feature-icon">💬</div>
                <div class="feature-title">AI Career Coach</div>
                <p class="feature-desc">วิเคราะห์จุดแข็ง จุดที่ควรปรับปรุง แนะนำการเขียนผลงานเชิงตัวเลข และเตรียมพร้อมก่อนสัมภาษณ์</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            """
            <div class="feature-card">
                <div class="feature-icon">📊</div>
                <div class="feature-title">HR Talent Hub & PDF Export</div>
                <p class="feature-desc">ค้นหาผู้สมัครตามทักษะหรือตำแหน่ง ให้ AI ช่วยคัดเลือกผู้สมัคร และดาวน์โหลดโปรไฟล์เป็น PDF ได้ทันที</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    st.markdown("#### 🚀 เริ่มต้นใช้งานด่วน")
    b1, b2, _ = st.columns([1.4, 1.4, 3.2])
    with b1:
        if st.button("🧑‍💼 เข้าใช้งานฝั่งผู้หางาน", type="primary", use_container_width=True, key="hero_btn_cand"):
            _login_as("candidate")
    with b2:
        if st.button("📊 เข้าใช้งานฝั่ง HR", use_container_width=True, key="hero_btn_hr"):
            _login_as("hr")


def _render_candidate_portal():
    st.markdown("## 🧑‍💼 Candidate Portal & AI Career Coach")

    current_cand = st.session_state.get("current_candidate")
    if current_cand:
        m1, m2 = st.columns(2)
        with m1:
            st.metric("ผู้สมัครปัจจุบัน", current_cand.get("name", "-"))
        with m2:
            st.metric("ตำแหน่งที่สนใจ", current_cand.get("target_role", "-"))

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
            st.session_state[k_name] = ""
            st.session_state[k_contact] = ""
            st.session_state[k_role] = ""
            st.session_state[k_resp] = ""
            st.session_state[k_resume] = ""
        st.session_state["form_initialized_nonce"] = nonce

    with st.expander("📝 แก้ไข / อัปเดตข้อมูลเรซูเม่และโปรไฟล์", expanded=False):
        if st.button("🔄 โหลดข้อมูลผู้สมัครปัจจุบันมาแก้ไข", key=f"load_current_btn_{nonce}"):
            if current_cand:
                st.session_state[k_name] = current_cand.get("name", "")
                st.session_state[k_contact] = current_cand.get("contact", "")
                st.session_state[k_role] = current_cand.get("target_role", "")
                st.session_state[k_resp] = current_cand.get("responsibilities", "")
                st.session_state[k_resume] = current_cand.get("resume_text", "")
                st.rerun()

        uploaded_pdf = st.file_uploader(
            "อัปโหลดไฟล์เรซูเม่ (PDF) เพื่อดึงข้อความอัตโนมัติ",
            type=["pdf"],
            key=f"candidate_pdf_uploader_{nonce}",
        )

        if uploaded_pdf is not None and uploaded_pdf.name != st.session_state["last_uploaded_pdf_name"]:
            try:
                extracted_text = _extract_pdf_text(uploaded_pdf)
                st.session_state["last_uploaded_pdf_name"] = uploaded_pdf.name
                st.session_state["pdf_extracted_text"] = extracted_text
                st.session_state["candidate_chat_history"] = []
                if extracted_text:
                    st.session_state[k_resume] = extracted_text
                    st.success(f"ดึงข้อความจากไฟล์ **{uploaded_pdf.name}** สำเร็จแล้วครับ (รีเซ็ตแชท AI สำหรับคนใหม่)")
                    st.rerun()
                else:
                    st.warning(
                        "อ่านไฟล์ PDF ได้ แต่ไม่พบข้อความตัวอักษร (อาจเป็น PDF แบบรูปภาพสแกน) สามารถพิมพ์หรือวางข้อความเพิ่มเติมเองได้ครับ"
                    )
            except Exception as e:
                st.error(f"ไม่สามารถอ่านไฟล์ PDF ได้: {e}")

        with st.form(f"candidate_form_{nonce}"):
            col1, col2 = st.columns(2)
            with col1:
                name = st.text_input("ชื่อ-นามสกุล", key=k_name)
                contact = st.text_input("ข้อมูลติดต่อ (อีเมล / โทรศัพท์)", key=k_contact)
            with col2:
                target_role = st.text_input("ตำแหน่งที่สนใจ", key=k_role)
                responsibilities = st.text_area(
                    "หน้าที่และความรับผิดชอบ / ประสบการณ์สำคัญ",
                    height=100,
                    key=k_resp,
                )

            resume_text = st.text_area(
                "เนื้อหาเรซูเม่ (วางข้อความเรซูเม่ที่นี่ หรืออัปโหลด PDF ด้านบน)",
                height=180,
                key=k_resume,
            )

            submitted = st.form_submit_button("💾 บันทึกโปรไฟล์และเรซูเม่", type="primary")
            if submitted:
                saved_profile = save_candidate(
                    name.strip(),
                    contact.strip(),
                    target_role.strip(),
                    responsibilities.strip(),
                    resume_text.strip(),
                )
                st.session_state["current_candidate"] = saved_profile
                st.session_state["pdf_extracted_text"] = ""
                st.session_state["last_uploaded_pdf_name"] = ""
                st.session_state["candidate_chat_history"] = []

                next_nonce = nonce + 1
                st.session_state["form_nonce"] = next_nonce
                st.session_state[f"cand_name_{next_nonce}"] = ""
                st.session_state[f"cand_contact_{next_nonce}"] = ""
                st.session_state[f"cand_role_{next_nonce}"] = ""
                st.session_state[f"cand_resp_{next_nonce}"] = ""
                st.session_state[f"cand_resume_{next_nonce}"] = ""
                st.session_state["form_initialized_nonce"] = next_nonce

                st.success("บันทึกข้อมูลผู้สมัครเรียบร้อยแล้วครับ")
                st.rerun()

    st.markdown("### 💬 คุยกับ AI Career Coach")

    c_head, c_clear = st.columns([5, 1])
    with c_clear:
        if st.session_state["candidate_chat_history"]:
            if st.button("🗑️ ล้างแชท", key="clear_chat_btn", use_container_width=True):
                st.session_state["candidate_chat_history"] = []
                st.rerun()

    active_profile = st.session_state.get("current_candidate") or {
        "name": "-",
        "target_role": "-",
        "responsibilities": "-",
        "resume_text": "",
    }

    for msg in st.session_state["candidate_chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_msg = st.chat_input(
        "ถาม AI Career Coach (เช่น โปรไฟล์นี้ควรปรับจุดไหน หรือควรเตรียมตัวสัมภาษณ์อย่างไร)..."
    )
    if user_msg:
        st.session_state["candidate_chat_history"].append({"role": "user", "content": user_msg})
        with st.chat_message("user"):
            st.markdown(user_msg)

        with st.chat_message("assistant"):
            with st.spinner("AI กำลังวิเคราะห์ข้อมูลและคิดคำแนะนำ..."):
                reply = ask_career_agent(active_profile, user_msg)
            st.markdown(reply)

        st.session_state["candidate_chat_history"].append({"role": "assistant", "content": reply})


def _render_hr_dashboard():
    st.markdown(
        """
        <div class="hr-banner">
            <div class="hr-banner-title">📊 HR Dashboard & Candidate Scoring</div>
            <p class="hr-banner-sub">
                สรุปสัดส่วนผู้สมัคร คะแนนรายบุคคล ค้นหาตามทักษะหรือตำแหน่ง ส่งออก PDF และให้ AI HR Talent Assistant ช่วยคัดกรอง
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    candidates = load_candidates()
    active_query = st.session_state["hr_search_query"].strip().lower()

    if candidates:
        scored_items = []
        for idx, c in enumerate(candidates):
            sc, lvl = _calculate_candidate_score(c, active_query)
            scored_items.append((c, sc, lvl, idx))

        total_cand = len(candidates)
        roles = [
            c.get("target_role", "").strip()
            for c in candidates
            if c.get("target_role", "").strip()
        ]
        unique_roles = len(set(roles))
        avg_score = int(sum(item[1] for item in scored_items) / total_cand)
        top_score = max(item[1] for item in scored_items)

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">👥 ผู้สมัครทั้งหมด</div>
                    <div class="kpi-value">{total_cand}</div>
                    <div class="kpi-hint">รายชื่อในระบบปัจจุบัน</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k2:
            st.markdown(
                f"""
                <div class="kpi-card indigo">
                    <div class="kpi-label">🎯 ตำแหน่งที่สนใจ</div>
                    <div class="kpi-value">{unique_roles}</div>
                    <div class="kpi-hint">สายงานที่หลากหลาย</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k3:
            st.markdown(
                f"""
                <div class="kpi-card teal">
                    <div class="kpi-label">📊 คะแนนเฉลี่ยผู้สมัคร</div>
                    <div class="kpi-value">{avg_score}/100</div>
                    <div class="kpi-hint">จากความครบถ้วนและทักษะ</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k4:
            st.markdown(
                f"""
                <div class="kpi-card amber">
                    <div class="kpi-label">🏆 คะแนนสูงสุด</div>
                    <div class="kpi-value">{top_score}/100</div>
                    <div class="kpi-hint">ผู้สมัครคะแนนสูงสุดในระบบ</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.write("")
        _render_donut_overview(candidates)

        st.markdown("#### 📋 ตารางคะแนนและสรุปผู้สมัครรายบุคคล")
        ranked_summary = sorted(scored_items, key=lambda x: x[1], reverse=True)
        summary_rows = []
        for rank, (c, sc, lvl, _) in enumerate(ranked_summary, start=1):
            summary_rows.append({
                "อันดับ": rank,
                "ชื่อ-นามสกุล": c.get("name", "-"),
                "ตำแหน่งที่สนใจ": c.get("target_role", "-"),
                "คะแนน": f"{sc} / 100",
                "ระดับความเหมาะสม": lvl,
                "ข้อมูลติดต่อ": c.get("contact", "-"),
            })
        st.dataframe(pd.DataFrame(summary_rows), hide_index=True, use_container_width=True)

    st.divider()

    st.markdown("#### 🔍 ค้นหาและดูคะแนนผู้สมัครแต่ละคน")
    top_col1, top_col2 = st.columns([4, 1])
    with top_col1:
        search_query = st.text_input(
            "ค้นหาผู้สมัคร (ระบบจะคำนวณคะแนนตามคีย์เวิร์ดที่ค้นหาให้ด้วย)",
            value=st.session_state["hr_search_query"],
            placeholder="เช่น Data Analyst, Python, SQL, การตลาด...",
            key="hr_search_input",
        )
        st.session_state["hr_search_query"] = search_query
    with top_col2:
        st.write("")
        st.write("")
        if st.button("🧹 ล้างทั้งหมด", use_container_width=True, key="hr_clear_all_btn"):
            clear_all_candidates()
            st.session_state.pop("current_candidate", None)
            st.session_state["hr_search_query"] = ""
            st.rerun()

    quick_tags = ["Data", "Python", "Marketing", "SQL", "รีเซ็ต"]
    q_cols = st.columns(len(quick_tags) + 3)
    for i, tag in enumerate(quick_tags):
        with q_cols[i]:
            if tag == "รีเซ็ต":
                if st.button("รีเซ็ต", key=f"qtag_{i}", use_container_width=True):
                    st.session_state["hr_search_query"] = ""
                    st.rerun()
            else:
                if st.button(tag, key=f"qtag_{i}", use_container_width=True):
                    st.session_state["hr_search_query"] = tag
                    st.rerun()

    active_query = st.session_state["hr_search_query"].strip().lower()
    filtered_with_scores = []
    for idx, c in enumerate(candidates):
        sc, lvl = _calculate_candidate_score(c, active_query)
        haystack = f"{c.get('name', '')} {c.get('target_role', '')} {c.get('contact', '')} {c.get('responsibilities', '')} {c.get('resume_text', '')}".lower()
        if not active_query or active_query in haystack:
            filtered_with_scores.append((c, sc, lvl, idx))

    filtered_with_scores.sort(key=lambda x: x[1], reverse=True)
    st.caption(f"แสดงผู้สมัคร {len(filtered_with_scores)} จากทั้งหมด {len(candidates)} รายการ (เรียงตามคะแนนสูงสุด)")

    if not filtered_with_scores:
        st.info("ยังไม่มีข้อมูลผู้สมัครในระบบ หรือไม่พบรายชื่อที่ตรงกับคำค้นหาครับ")
    else:
        for pos, (cand, score, level, orig_idx) in enumerate(filtered_with_scores):
            cand_id = str(cand.get("id", orig_idx))
            with st.expander(
                f"#{pos + 1} 👤 {cand.get('name', '-')} — 🎯 {cand.get('target_role', '-')} | ⭐ {score}/100 ({level})"
            ):
                m_col1, m_col2 = st.columns([1, 3])
                with m_col1:
                    st.metric("คะแนนผู้สมัคร", f"{score} / 100")
                with m_col2:
                    st.write(f"**ระดับ:** {level}")
                    st.progress(score / 100)

                st.write(f"**ข้อมูลติดต่อ:** {cand.get('contact', '-')}")
                st.write(f"**หน้าที่และความรับผิดชอบ:** {cand.get('responsibilities', '-')}")
                st.text_area(
                    "Resume Text",
                    cand.get("resume_text", ""),
                    height=130,
                    disabled=True,
                    key=f"hr_resume_{cand_id}_{orig_idx}",
                )

                col_dl, col_del = st.columns([3, 1])
                with col_dl:
                    pdf_bytes = _build_candidate_pdf(cand, score=score)
                    safe_filename = f"resume_{cand.get('name', 'candidate').replace(' ', '_')}_{cand_id[:6]}.pdf"
                    st.download_button(
                        label="📄 ดาวน์โหลดโปรไฟล์ & เรซูเม่ (PDF)",
                        data=pdf_bytes,
                        file_name=safe_filename,
                        mime="application/pdf",
                        key=f"hr_pdf_dl_{cand_id}_{orig_idx}",
                    )
                with col_del:
                    if st.button("🗑️ ลบรายชื่อนี้", key=f"hr_del_{cand_id}_{orig_idx}", use_container_width=True):
                        delete_candidate(cand_id)
                        st.rerun()

    st.divider()
    st.markdown("### 🤖 AI HR Talent Assistant")

    for msg in st.session_state["hr_chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    hr_prompt = st.chat_input(
        "สั่งงาน HR Agent (เช่น ช่วยคัดผู้สมัครที่เหมาะกับ Data Analyst พร้อมจุดที่ควรสัมภาษณ์)..."
    )
    if hr_prompt:
        st.session_state["hr_chat_history"].append({"role": "user", "content": hr_prompt})
        with st.chat_message("user"):
            st.markdown(hr_prompt)

        with st.chat_message("assistant"):
            with st.spinner("AI กำลังวิเคราะห์รายชื่อผู้สมัคร..."):
                hr_reply = ask_hr_agent(candidates, hr_prompt)
            st.markdown(hr_reply)

        st.session_state["hr_chat_history"].append({"role": "assistant", "content": hr_reply})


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
