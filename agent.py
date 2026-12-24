import json
import os
import re
import time
from google import genai

try:
    import streamlit as st
except ImportError:
    st = None


def _get_secret_or_env(key: str, default: str = "") -> str:
    val = os.environ.get(key)
    if not val and st is not None:
        try:
            val = st.secrets.get(key)
        except Exception:
            val = None
    return str(val or default).strip()


MODEL_NAME = _get_secret_or_env("GEMINI_MODEL", "gemini-2.5-flash")
FALLBACK_MODELS = [
    MODEL_NAME,
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]


def _get_client():
    api_key = _get_secret_or_env("GEMINI_API_KEY", "")
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


def _generate_with_retry(client, model_name: str, prompt: str, retries: int = 1) -> str:
    models_to_try = []
    for m in [model_name] + FALLBACK_MODELS:
        if m and m not in models_to_try:
            models_to_try.append(m)

    last_error = None

    for current_model in models_to_try:
        for attempt in range(retries):
            try:
                response = client.models.generate_content(model=current_model, contents=prompt)
                if response and response.text:
                    return response.text.strip()
            except Exception as e:
                last_error = e
                err_str = str(e)
                if "503" in err_str or "UNAVAILABLE" in err_str or "429" in err_str:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                if "404" in err_str or "NOT_FOUND" in err_str:
                    break
                break

    raise last_error or RuntimeError("ไม่สามารถเชื่อมต่อโมเดล AI ได้ในขณะนี้ครับ")


def _extract_keywords(text: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9+#.-]{2,}|[ก-๙]{2,}", (text or "").lower())
    stop_words = {
        "and", "the", "for", "with", "from", "this", "that", "are", "job", "role",
        "งาน", "ตำแหน่ง", "ต้องการ", "สามารถ", "มี", "และ", "หรือ", "ของ", "ใน", "ที่",
    }
    seen = []
    for tok in tokens:
        if tok not in stop_words and tok not in seen:
            seen.append(tok)
    return seen


def evaluate_candidate_against_jd(candidate_profile: dict, job_description: str = "") -> dict:
    """ประเมินคะแนน 0-100 แยกมิติ (skills, experience, completeness) แบบมี fallback เสมอ"""
    name = (candidate_profile.get("name") or "").strip()
    role = (candidate_profile.get("target_role") or "").strip()
    contact = (candidate_profile.get("contact") or "").strip()
    resp = (candidate_profile.get("responsibilities") or "").strip()
    resume_text = (candidate_profile.get("resume_text") or "").strip()
    combined = f"{name} {role} {contact} {resp} {resume_text}".lower()

    completeness = 0
    if name and name != "-":
        completeness += 20
    if role and role != "-":
        completeness += 25
    if contact and contact != "-":
        completeness += 15
    if len(resp) >= 15:
        completeness += 20
    elif resp and resp != "-":
        completeness += 10
    if len(resume_text) >= 200:
        completeness += 20
    elif len(resume_text) >= 50:
        completeness += 12
    elif resume_text:
        completeness += 6
    completeness = min(100, completeness)

    jd_clean = (job_description or "").strip()
    if jd_clean:
        jd_terms = _extract_keywords(jd_clean)
        if jd_terms:
            matched_terms = [t for t in jd_terms if t in combined]
            skills_score = min(100, int((len(matched_terms) / len(jd_terms)) * 100))
        else:
            skills_score = 50
            matched_terms = []
    else:
        default_skills = [
            "python", "sql", "data", "analyst", "excel", "power bi", "tableau",
            "react", "javascript", "marketing", "seo", "machine learning", "ai",
        ]
        matched_terms = [s for s in default_skills if s in combined]
        skills_score = min(100, 35 + len(matched_terms) * 10)

    exp_score = 20
    if len(resp) >= 20:
        exp_score += 35
    elif resp and resp != "-":
        exp_score += 20
    if len(resume_text) >= 250:
        exp_score += 45
    elif len(resume_text) >= 80:
        exp_score += 30
    elif resume_text:
        exp_score += 15
    exp_score = min(100, exp_score)

    total_score = round(skills_score * 0.45 + exp_score * 0.35 + completeness * 0.20)
    total_score = max(0, min(100, total_score))

    if total_score >= 80:
        level = "Strong Fit"
    elif total_score >= 60:
        level = "Good Fit"
    elif total_score >= 40:
        level = "Moderate"
    else:
        level = "Needs Info"

    reason = (
        f"ตรงคีย์เวิร์ด {len(matched_terms)} รายการ"
        if matched_terms
        else "อิงจากความครบถ้วนของโปรไฟล์และเรซูเม่"
    )

    client = _get_client()
    if client is not None and jd_clean:
        prompt = (
            "ประเมินความเหมาะสมของผู้สมัครกับ Job Description เป็น JSON เท่านั้น "
            'รูปแบบ: {"score": 0-100, "level": "Strong Fit|Good Fit|Moderate|Needs Info", "reason": "สรุปสั้น 1 ประโยค"}\n'
            f"JD:\n{jd_clean[:1000]}\n\n"
            f"Candidate:\nชื่อ: {name}\nตำแหน่งที่สนใจ: {role}\nประสบการณ์: {resp[:500]}\nเรซูเม่: {resume_text[:1200]}"
        )
        try:
            raw = _generate_with_retry(client, MODEL_NAME, prompt, retries=1)
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                ai_score = max(0, min(100, int(parsed.get("score", total_score))))
                ai_level = str(parsed.get("level") or level)
                ai_reason = str(parsed.get("reason") or reason)
                return {
                    "score": ai_score,
                    "level": ai_level,
                    "skills_score": skills_score,
                    "exp_score": exp_score,
                    "completeness_score": completeness,
                    "matched_keywords": matched_terms[:8],
                    "reason": ai_reason,
                }
        except Exception:
            pass

    return {
        "score": total_score,
        "level": level,
        "skills_score": skills_score,
        "exp_score": exp_score,
        "completeness_score": completeness,
        "matched_keywords": matched_terms[:8],
        "reason": reason,
    }


def ask_career_agent(candidate_profile: dict, user_message: str) -> str:
    """AI Career Coach สำหรับแนะนำผู้สมัครงาน"""
    client = _get_client()
    role = candidate_profile.get("target_role", "ตำแหน่งที่สนใจ")
    context_text = (
        f"ชื่อผู้สมัคร: {candidate_profile.get('name', '-')}\n"
        f"ตำแหน่งที่สนใจ: {role}\n"
        f"หน้าที่และความรับผิดชอบ: {candidate_profile.get('responsibilities', '-')}\n"
        f"เนื้อหาจากเรซูเม่: {candidate_profile.get('resume_text', '')[:1500]}"
    )

    if client is None:
        return (
            "ยังไม่ได้ตั้งค่า GEMINI_API_KEY (โหมดแนะนำเบื้องต้น):\n"
            f"- ตรวจดูว่าประสบการณ์ที่กรอกสอดคล้องกับตำแหน่ง '{role}' หรือไม่\n"
            "- เพิ่มตัวเลขผลงานหรือเครื่องมือที่ใช้จริงในเรซูเม่ และเตรียมตัวอย่างงานที่ทำได้จริงครับ"
        )

    prompt = (
        "คุณคือ AI Career Coach ที่ช่วยแนะนำผู้สมัครงานอย่างตรงไปตรงมาและเป็นประโยชน์\n"
        f"ข้อมูลผู้สมัคร:\n{context_text}\n\n"
        f"คำถามของผู้สมัคร:\n{user_message}\n\n"
        "ตอบเป็นภาษาไทยให้กระชับ อ่านง่าย และนำไปปรับใช้ได้จริง"
    )

    try:
        return _generate_with_retry(client, MODEL_NAME, prompt)
    except Exception:
        return (
            f"ขณะนี้เซิร์ฟเวอร์ AI กำลังมีผู้ใช้งานหนาแน่นชั่วคราว จึงขอให้คำแนะนำเบื้องต้นสำหรับตำแหน่ง **{role}** ก่อนนะครับ:\n"
            "- ตรวจสอบว่าทักษะและเครื่องมือสำคัญในเรซูเม่ตรงกับคีย์เวิร์ดของตำแหน่งที่สมัครหรือไม่\n"
            "- ใส่ผลลัพธ์เชิงตัวเลขหรือตัวอย่างผลงานที่ทำสำเร็จจริงให้ชัดเจน\n"
            "- ลองกดส่งคำถามนี้อีกครั้งในอีกไม่กี่วินาทีเพื่อให้ AI วิเคราะห์เชิงลึกครับ"
        )


def ask_hr_agent(candidates: list[dict], user_message: str, job_description: str = "") -> str:
    """AI HR Talent Assistant สำหรับค้นหา คัดกรอง และเปรียบเทียบผู้สมัคร"""
    client = _get_client()

    if not candidates:
        return "ยังไม่มีข้อมูลผู้สมัครในระบบครับ ลองให้ผู้สมัครฝากเรซูเม่ก่อนนะครับ"

    summaries = []
    for c in candidates[:15]:
        ev = evaluate_candidate_against_jd(c, job_description)
        summaries.append(
            f"- ชื่อ: {c.get('name')} | ตำแหน่งที่สนใจ: {c.get('target_role')} | คะแนนเบื้องต้น: {ev['score']}/100 ({ev['level']}) | ติดต่อ: {c.get('contact')}\n"
            f"  หน้าที่/ประสบการณ์: {c.get('responsibilities', '-')}\n"
            f"  เนื้อหาเรซูเม่: {c.get('resume_text', '')[:600]}"
        )
    pool_text = "\n\n".join(summaries)
    jd_block = f"เกณฑ์ตำแหน่ง / Job Description:\n{job_description}\n\n" if (job_description or "").strip() else ""

    if client is None:
        keywords = [w.lower() for w in user_message.split() if len(w) >= 2]
        matched = [
            c.get("name")
            for c in candidates
            if any(
                k in f"{c.get('name', '')} {c.get('target_role', '')} {c.get('responsibilities', '')} {c.get('resume_text', '')}".lower()
                for k in keywords
            )
        ]
        if matched:
            return "โหมดค้นหาเบื้องต้นพบผู้สมัครที่เกี่ยวข้อง: " + ", ".join(matched)
        return "โหมดค้นหาเบื้องต้นยังไม่พบคำที่ตรงชัดเจน ลองระบุตำแหน่งหรือทักษะ เช่น Data, Python, การตลาด ครับ"

    prompt = (
        "คุณคือ AI HR Talent Assistant ที่ช่วย HR ค้นหาและคัดเลือกผู้สมัคร\n"
        f"{jd_block}"
        f"รายชื่อและข้อมูลผู้สมัครในระบบ:\n{pool_text}\n\n"
        f"ความต้องการหรือคำถามของ HR:\n{user_message}\n\n"
        "ให้ระบุชื่อผู้สมัครที่ตรงกับความต้องการ เรียงตามความเหมาะสม พร้อมเหตุผลสั้นๆ และจุดที่ควรซักถามเพิ่มเติม"
    )

    try:
        return _generate_with_retry(client, MODEL_NAME, prompt)
    except Exception:
        keywords = [w.lower() for w in user_message.split() if len(w) >= 2]
        matched = [
            f"{c.get('name')} ({c.get('target_role')})"
            for c in candidates
            if any(
                k in f"{c.get('name', '')} {c.get('target_role', '')} {c.get('responsibilities', '')} {c.get('resume_text', '')}".lower()
                for k in keywords
            )
        ]
        extra = ("\nผู้สมัครที่เกี่ยวข้องกับคำค้นหาเบื้องต้น: " + ", ".join(matched)) if matched else ""
        return (
            "ขณะนี้เซิร์ฟเวอร์ AI กำลังมีผู้ใช้งานหนาแน่นชั่วคราว แนะนำให้ลองส่งคำถามอีกครั้งในอีกสักครู่ครับ"
            + extra
        )


def run_hr_agent(user_message: str, candidates: list[dict] | None = None, **kwargs) -> str:
    """ฟังก์ชันหลักที่รองรับการเรียกใช้งาน HR Agent"""
    return ask_hr_agent(candidates or [], user_message, job_description=kwargs.get("job_description", ""))

from difflib import SequenceMatcher


def check_resume_authenticity(target_cand: dict, all_candidates: list[dict]) -> dict:
    """ตรวจสอบความซ้ำซ้อนกับผู้สมัครคนอื่นในระบบ และวิเคราะห์ความน่าเชื่อถือด้วย AI"""
    target_id = str(target_cand.get("id", ""))
    target_text = (target_cand.get("resume_text") or "").strip().lower()
    target_words = set(_extract_keywords(target_text))

    # 1. ตรวจความซ้ำซ้อนกับเรซูเม่คนอื่นในระบบ
    max_sim = 0.0
    most_similar_name = None

    if target_text:
        for other in all_candidates:
            if str(other.get("id", "")) == target_id:
                continue
            other_text = (other.get("resume_text") or "").strip().lower()
            if not other_text:
                continue

            # ผสม SequenceMatcher กับ Word Overlap เพื่อความแม่นยำ
            seq_ratio = SequenceMatcher(None, target_text[:2000], other_text[:2000]).ratio()
            other_words = set(_extract_keywords(other_text))
            word_ratio = (
                len(target_words & other_words) / len(target_words | other_words)
                if (target_words and other_words)
                else 0.0
            )
            sim = max(seq_ratio, word_ratio)
            if sim > max_sim:
                max_sim = sim
                most_similar_name = other.get("name", "ไม่ระบุชื่อ")

    sim_pct = round(max_sim * 100)
    if sim_pct >= 70:
        dup_status = "เสี่ยงสูง (คล้ายคนอื่นมาก)"
    elif sim_pct >= 45:
        dup_status = "ปานกลาง (มีข้อความซ้ำบางส่วน)"
    else:
        dup_status = "ปกติ (ไม่พบความซ้ำซ้อนเด่นชัด)"

    # 2. ให้ AI วิเคราะห์ความสมเหตุสมผลและสร้างคำถามยืนยันความจริง
    client = _get_client()
    ai_analysis = (
        "ยังไม่ได้ตั้งค่า GEMINI_API_KEY (ตรวจสอบเบื้องต้นเฉพาะความซ้ำซ้อนในระบบ)"
    )
    if client is not None:
        prompt = (
            "คุณคือผู้เชี่ยวชาญด้านการตรวจสอบประวัติผู้สมัคร (HR Background & Authenticity Verifier)\n"
            "จงวิเคราะห์เรซูเม่ต่อไปนี้เพื่อหาจุดที่น่าสงสัยหรือควรตรวจสอบเพิ่มเติม:\n"
            "1. ความสมเหตุสมผลของข้อมูล (เช่น ช่วงเวลาทำงาน ประสบการณ์เทียบกับตำแหน่ง)\n"
            "2. ลักษณะข้อความที่ดูเหมือนคัดลอกเทมเพลต/AI สร้างมาแบบลอยๆ ไม่มีรายละเอียดหรือตัวเลขจริง\n"
            "3. สร้างคำถามสัมภาษณ์เชิงลึก 2 ข้อ เพื่อยืนยันว่าผู้สมัครทำสิ่งนั้นจริงหรือไม่\n\n"
            f"ชื่อ: {target_cand.get('name', '-')}\n"
            f"ตำแหน่งที่สมัคร: {target_cand.get('target_role', '-')}\n"
            f"ประสบการณ์ที่ระบุ: {target_cand.get('responsibilities', '-')}\n"
            f"เนื้อหาเรซูเม่:\n{target_cand.get('resume_text', '')[:1800]}\n\n"
            "ตอบเป็นภาษาไทยให้กระชับ เป็นข้อๆ อ่านง่ายสำหรับ HR"
        )
        try:
            ai_analysis = _generate_with_retry(client, MODEL_NAME, prompt)
        except Exception:
            ai_analysis = "ไม่สามารถเชื่อมต่อ AI เพื่อวิเคราะห์เชิงลึกได้ชั่วคราว แนะนำให้ดูผลตรวจความซ้ำซ้อนด้านบนประกอบครับ"

    return {
        "similarity_pct": sim_pct,
        "similar_to": most_similar_name,
        "dup_status": dup_status,
        "ai_analysis": ai_analysis,
    }
