"""storage.py - 資料處理層
內容：輸入驗證、JSON 讀寫。
"""
import json
import math
import os
from energy import Appliance


def validate_appliance(name, watts, hours):
    """驗證輸入，通過回傳 Appliance，失敗丟出 ValueError（UI 以 QMessageBox 顯示）。"""
    name = str(name).strip()
    if not name:
        raise ValueError("名稱不可空白")
    try:
        watts, hours = float(watts), float(hours)
    except (TypeError, ValueError):
        raise ValueError("功率與時數必須是數字")
    if not (math.isfinite(watts) and math.isfinite(hours)):  # 擋下 nan、inf
        raise ValueError("功率與時數必須是有限的數字")
    if watts <= 0:
        raise ValueError("功率必須大於 0")
    if not 0 <= hours <= 24:
        raise ValueError("每日使用時數必須介於 0～24")
    return Appliance(name, watts, hours)


def save_appliances(appliances, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump([a.to_dict() for a in appliances], f, ensure_ascii=False, indent=2)


def load_appliances(path):
    """讀取電器清單。檔案不存在回傳空清單；
    內容損壞則將原檔改名為 .bak 保留，再回傳空清單，避免程式無法啟動。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [validate_appliance(d["name"], d["watts"], d["hours_per_day"])
                    for d in json.load(f)]
    except FileNotFoundError:
        return []
    except (ValueError, KeyError, TypeError):
        os.replace(path, path + ".bak")
        return []
