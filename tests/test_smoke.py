import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import storage
from agent import evaluate_candidate_against_jd


def run_tests():
    with tempfile.TemporaryDirectory() as tmpdir:
        storage.DB_FILE = os.path.join(tmpdir, "test_candidates.db")
        storage.LEGACY_JSON_FILE = os.path.join(tmpdir, "missing.json")

        # 1. บันทึกและตรวจ Deduplication
        c1 = storage.save_candidate(
            "สมชาย ใจดี",
            "081-111-1111",
            "Data Analyst",
            "วิเคราะห์ยอดขายด้วย SQL และ Python",
            "Python SQL Power BI Pandas dashboard sales analytics",
        )
        c1_dup = storage.save_candidate(
            "สมชาย ใจดี",
            "081-222-2222",
            "Data Analyst",
            "วิเคราะห์ยอดขายด้วย SQL Python และ Excel",
            "Python SQL Power BI Pandas dashboard sales analytics",
        )
        all_cands = storage.load_candidates()
        assert len(all_cands) == 1, f"Expected 1 record after dedup, got {len(all_cands)}"
        assert c1_dup["id"] == c1["id"]

        # 2. แยกประวัติแชทตาม candidate_id
        storage.append_chat_message("candidate", "user", "คำถามของคนแรก", c1["id"])
        storage.append_chat_message("candidate", "user", "คำถามของคนอื่น", "other-id")
        assert len(storage.load_chat_history("candidate", c1["id"])) == 1
        assert len(storage.load_chat_history("candidate", "other-id")) == 1

        # 3. ให้คะแนนเทียบ JD และแยกมิติ
        ev = evaluate_candidate_against_jd(
            all_cands[0],
            "ต้องการ Data Analyst ที่ใช้ Python, SQL, Power BI ได้",
        )
        assert 0 <= ev["score"] <= 100
        assert ev["level"] in {"Strong Fit", "Good Fit", "Moderate", "Needs Info"}

        # 4. ลบรายบุคคลและล้างทั้งหมด
        assert storage.delete_candidate(c1["id"]) is True
        assert storage.load_candidates() == []
        storage.clear_all_candidates()
        print("ALL SMOKE TESTS PASSED!")


if __name__ == "__main__":
    run_tests()
