
# ==================================================
# check.py：步行時間計算與營業時間判斷
# 負責人：陳映瑄
# ==================================================

import math
import re
from datetime import datetime, timedelta


# 功能一：步行時間計算
def walk_minutes(place_a, place_b):

    from route import distance_km

    km = distance_km(
        float(place_a["lat"]),
        float(place_a["lng"]),
        float(place_b["lat"]),
        float(place_b["lng"])
    )

    # 直線距離乘以道路修正係數
    walking_distance = km * 1.3 * 1000

    # 假設每分鐘步行 75 公尺
    return math.ceil(walking_distance / 75)


# 功能二：營業時間判斷
def is_open(place, date, time):

    # 將日期轉成 datetime
    try:
        current_date = datetime.strptime(
            date, "%Y-%m-%d"
        )
    except (ValueError, TypeError):
        return False

    # 將時間轉成分鐘
    def to_minutes(value):
        h, m = map(int, value.strip().split(":"))

        if not (0 <= h <= 24 and 0 <= m < 60):
            raise ValueError("時間格式錯誤")

        if h == 24 and m != 0:
            raise ValueError("時間格式錯誤")

        return h * 60 + m

    # 判斷指定日期是否為公休日
    def is_closed(day_date):

        weekdays = ["一", "二", "三", "四",
                    "五", "六", "日"]

        day = weekdays[day_date.weekday()]

        closed = str(
            place.get("closed_days", "")
        ).strip()

        for symbol in ["、", "，", ","]:
            closed = closed.replace(symbol, "|")

        for rule in closed.split("|"):

            rule = rule.strip()

            # 一般每週公休日
            if rule in [
                day,
                "星期" + day,
                "週" + day
            ]:
                return True

            # 特殊公休日，例如每月第二個星期二
            match = re.fullmatch(
                r"每月第([一二三四五1-5])個?星期([一二三四五六日])",
                rule
            )

            if match:
                numbers = {
                    "一": 1, "二": 2, "三": 3,
                    "四": 4, "五": 5
                }

                number = match.group(1)

                nth = (
                    numbers[number]
                    if number in numbers
                    else int(number)
                )

                week_number = (
                    (day_date.day - 1) // 7 + 1
                )

                if (
                    day == match.group(2)
                    and week_number == nth
                ):
                    return True

        return False

    # 讀取營業時間
    hours = str(
        place.get("hours", "")
    ).strip()

    if hours in ("", "nan", "None"):
        return False

    # 統一不同的時間連接符號
    for symbol in ["–", "—", "－", "～", "~", "−"]:
        hours = hours.replace(symbol, "-")

    try:
        arrival = to_minutes(time)
    except (ValueError, TypeError):
        return False

    # 處理 24:00
    if arrival == 1440:
        current_date += timedelta(days=1)
        arrival = 0

    yesterday = current_date - timedelta(days=1)

    # 逐一檢查營業時段
    for period in hours.split("|"):

        try:
            start, end = period.split("-")

            opening = to_minutes(start)
            closing = to_minutes(end)

        except (ValueError, TypeError):
            continue

        # 一般營業時間
        if opening < closing:

            if not is_closed(current_date):
                if opening <= arrival < closing:
                    return True

        # 跨午夜營業時間
        elif closing < opening:

            # 當天開門後至午夜
            if not is_closed(current_date):
                if arrival >= opening:
                    return True

            # 前一天營業延續至今天凌晨
            if not is_closed(yesterday):
                if arrival < closing:
                    return True

    return False

