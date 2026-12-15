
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

            # 特殊公休日，例如每月最後一個星期二（再過 7 天就到下個月）
            last = re.fullmatch(r"每月最後一個?星期([一二三四五六日])", rule)
            if last and day == last.group(1):
                if (day_date + timedelta(days=7)).month != day_date.month:
                    return True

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

    # 找出某一天適用的營業時段
    # 支援三種寫法（可以混用，用 | 隔開）：
    #   10:00-19:00                              每天都一樣
    #   星期二、三、四、五13:00-16:30|星期六09:30-16:30   只有列出的星期
    #   星期一、二、日11:30-19:40|其他日子11:30-21:30     「其他」= 沒列出的星期
    weekdays = ["一", "二", "三", "四", "五", "六", "日"]

    def periods_on(day_date):
        day = weekdays[day_date.weekday()]
        every, listed, others, named = [], [], [], set()

        for segment in hours.split("|"):
            segment = "".join(segment.split())  # 去掉空白、tab、換行
            match = re.fullmatch(r"(.*?)(\d{1,2}:\d{2})-(\d{1,2}:\d{2})", segment)
            if not match:
                continue
            prefix = match.group(1)
            try:
                period = (to_minutes(match.group(2)), to_minutes(match.group(3)))
            except ValueError:
                continue

            if not prefix:
                every.append(period)
            elif "其他" in prefix:
                others.append(period)
            else:
                days = {d for d in prefix.replace("天", "日") if d in weekdays}
                named |= days
                if day in days:
                    listed.append(period)

        return every + listed + (others if day not in named else [])

    # 今天的時段
    for opening, closing in periods_on(current_date):

        # 一般營業時間
        if opening < closing:
            if not is_closed(current_date):
                if opening <= arrival < closing:
                    return True

        # 跨午夜營業時間：當天開門後至午夜
        elif closing < opening:
            if not is_closed(current_date):
                if arrival >= opening:
                    return True

    # 前一天的跨午夜時段延續到今天凌晨
    for opening, closing in periods_on(yesterday):
        if closing < opening and not is_closed(yesterday):
            if arrival < closing:
                return True

    return False
