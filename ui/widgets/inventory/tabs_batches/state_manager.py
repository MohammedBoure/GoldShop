import json
import os


STATE_FILE = "inventory_last_state.json"

# ============================================================
# 2. StateManager — حفظ/تحميل حالة النموذج على القرص
# ============================================================
class StateManager:
    """
    يقرأ ويكتب آخر حالة للنموذج من/إلى ملف JSON.
    """

    @staticmethod
    def save(state: dict) -> None:
        try:
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"[StateManager] Error saving: {e}")

    @staticmethod
    def load() -> dict:
        if not os.path.exists(STATE_FILE):
            return {}
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[StateManager] Error loading: {e}")
            return {}

