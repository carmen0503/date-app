
# ============================================================
# check.py：步行時間與營業時間檢查
# 負責人：陳映瑄
# ============================================================

import math
from datetime import datetime


# 功能一：計算步行時間
def walk_minutes(place_a, place_b):
    from route import distance_km

    km = distance_km(
        float(place_a["lat"]),
        float(place_a["lng"]),
        float(place_b["lat"]),
        float(place_b["lng"])
    )

    # 直線距離乘以繞路係數 1.3
    walking_distance = km * 1.3 * 1000

    # 每分鐘走 75 公尺，無條件進位
    minutes = math.ceil(walking_distance / 75)

    return minutes


# 功能二：檢查店家是否營業
def is_open(place, date, time):

    # 將日期轉換成星期
    weekday = datetime.strptime(date, "%Y-%m-%d").weekday()
    day = ["一", "二", "三", "四", "五", "六", "日"][weekday]

    # 取得店家的公休日
    closed_days = str(place.get("closed_days", "")).strip()
    closed_days = closed_days.replace("、", "|")
    closed_days = closed_days.replace("，", "|")
    closed_days = closed_days.replace(",", "|")

    # 如果當天是公休日，回傳 False
    if day in [d.strip() for d in closed_days.split("|")]:
        return False

    # 取得店家的營業時間
    hours = str(place.get("hours", "")).strip()

    # 沒有營業時間資料，暫時視為無法安排
    if hours in ("", "nan", "None"):
        return False

    # 將時間轉換成分鐘
    def to_minutes(value):
        h, m = map(int, value.strip().split(":"))
        if not (0 <= h <= 24 and 0 <= m < 60):
            raise ValueError("時間格式錯誤")
        if h == 24 and m != 0:
            raise ValueError("時間格式錯誤")
        return h * 60 + m

    try:
        arrival = to_minutes(time)

        # 處理中間有休息的店家
        for period in hours.split("|"):
            start, end = period.split("-")

            opening = to_minutes(start)
            closing = to_minutes(end)

            if opening <= arrival < closing:
                return True

    except (ValueError, TypeError):
        return False

    return False
