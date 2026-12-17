# ============================================================
# route.py：行程相關功能（鍾欣庭）
# 目前完成：maps_link、filter_places、best_order（含 check_order）
# ============================================================

import math
import re
from datetime import datetime, timedelta
from itertools import permutations
from urllib.parse import urlencode

import pandas as pd

# 讀捷運站表（試算表的 Station 分頁匯出成 stations.csv）
# 做成 {"大安站": "25.033311,121.54237", ...}，用站名就能查到位置
_stations = pd.read_csv("stations.csv", dtype=str)
STATION_POS = {row["name"]: f'{row["lat"]},{row["lng"]}' for _, row in _stations.iterrows()}

# 篩選規則（企劃書）
NEAR_KM = 3.0      # 地點要離起點或終點直線 3 公里內（原本 2 公里，太嚴會常常排不出行程）
MIN_CANDIDATES = 3  # 每個類別至少要有 3 個候選，不夠就放寬條件

# 排順序的規則（企劃書）
MAX_LEG_KM = 2.5                                 # 相鄰兩站直線不能超過 2.5 公里（原本 1.5 公里，太嚴會常常排不出行程）
MEAL_WINDOWS = [("11:00", "14:00"), ("17:00", "20:00")]  # 餐廳要在這兩個時段抵達
DEFAULT_STAY = {"餐廳": 90}                      # 沒填 duration_min 時的預設停留時間
DEFAULT_STAY_OTHER = 60

# Google Maps 規定：手機瀏覽器最多只能放 3 個中途點
MAX_WAYPOINTS_MOBILE = 3


def _maps_text(row):
    """把一個地點變成給 Google Maps 搜尋的文字。

    優先用「店名 + 地址」：例如「心潮飯店（微風信義） 臺北市信義區忠孝東路五段68號」。
    用經緯度的話位置雖然對，但 Google 會顯示旁邊別家店的名字，使用者看不懂要去哪。
    地址去掉樓層和括號裡的說明，Google 比較容易找到。
    沒有地址才用經緯度，兩個都沒有就只用店名。
    """
    address = re.sub(r"（.*?）|\(.*?\)", "", str(row["address"])).strip()
    address = re.sub(r"(\d+樓|B\d+).*$", "", address).strip()
    if address:
        return f'{row["name"]} {address}'
    if row["lat"] and row["lng"]:
        return f'{row["lat"]},{row["lng"]}'
    return row["name"]


def maps_link(start_station, df, ids, end_station):
    """產生 Google Maps 步行導航網址。

    start_station、end_station：站名，例如 "大安站"
    df：places 資料（DataFrame）
    ids：排好順序的地點 id 清單，例如 ["086", "112", "145"]
    回傳：一串網址（文字）
    """
    # 1. 依照順序，把每一站換成 Google 搜得到的文字
    stops = [_maps_text(df[df["id"] == place_id].iloc[0]) for place_id in ids]

    # 2. 決定起點、終點、中途點
    #    完整路線：起點站 → 每一站 → 終點站
    #    捷運站用「捷運○○站」站名，不用經緯度：
    #    用經緯度的話 Google 會顯示旁邊店家的名字（例如大安站變成某家手機殼店），
    #    捷運站名不會撞名，Google 找得到，畫面上也會顯示站名
    origin = "捷運" + start_station
    destination = "捷運" + end_station
    waypoints = stops

    #    手機最多 3 個中途點：站數太多時，終點改成最後一站，
    #    使用者到了最後一站再自己導航去捷運站
    if len(waypoints) > MAX_WAYPOINTS_MOBILE:
        destination = stops[-1]
        waypoints = stops[:-1]

    # 3. 組成網址（urlencode 會自動把逗號、| 轉成網址用的格式）
    params = {
        "api": 1,
        "origin": origin,
        "destination": destination,
        "travelmode": "walking",
    }
    if waypoints:
        params["waypoints"] = "|".join(waypoints)
    return "https://www.google.com/maps/dir/?" + urlencode(params)


def _url(points):
    """依序的地點文字（至少 2 個）→ 一個 Google Maps 步行導航網址。"""
    params = {"api": 1, "origin": points[0], "destination": points[-1], "travelmode": "walking"}
    if len(points) > 2:
        params["waypoints"] = "|".join(points[1:-1])
    return "https://www.google.com/maps/dir/?" + urlencode(params)


def maps_links(start_station, df, ids, end_station):
    """跟 maps_link 一樣，但站數多時拆成幾段，整條路線（含終點站）都不會漏。

    手機一個網址最多 3 個中途點 = 起點 + 3 + 終點，共 5 個點。
    超過就拆段，上一段的終點是下一段的起點。
    例：1～3 站 → 1 段；4～5 站 → 2 段。
    回傳：[(按鈕文字, 網址), ...]
    """
    stops = [_maps_text(df[df["id"] == place_id].iloc[0]) for place_id in ids]
    points = ["捷運" + start_station] + stops + ["捷運" + end_station]
    names = [start_station] + [f"第 {n} 站" for n in range(1, len(ids) + 1)] + [end_station]

    size = MAX_WAYPOINTS_MOBILE + 2  # 一段最多幾個點
    if len(points) <= size:
        return [("用 Google Maps 開啟整條路線", _url(points))]
    links, i, n = [], 0, 1
    while i < len(points) - 1:
        j = min(i + size - 1, len(points) - 1)
        links.append((f"導航第 {n} 段：{names[i]} → {names[j]}", _url(points[i:j + 1])))
        i, n = j, n + 1
    return links


def distance_km(lat1, lng1, lat2, lng2):
    """兩個經緯度之間的直線距離（公里），用 haversine 公式。
    陳映瑄的 walk_minutes 也會用到，跟她講好共用這一個。"""
    r = 6371  # 地球半徑（公里）
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _has(cell, word):
    """欄位裡用 | 隔開的多個值，有沒有包含 word。例如 "情侶|朋友" 有包含 "情侶"。"""
    return word in cell.split("|")


def filter_places(df, who, theme, categories, start_station, end_station):
    """篩選出符合條件的地點。

    who：約會對象，例如 "情侶"
    theme：主題，例如 "紀念日"
    categories：想去的類型清單，例如 ["餐廳", "甜點"]
    start_station、end_station：站名
    回傳：篩選後的 DataFrame，多兩個欄位
        near_km：離起點或終點比較近的那個距離（公里）
        relaxed：這筆是在哪個條件下選進來的（"" = 全部符合、"主題" = 放寬主題、"主題+對象" = 兩個都放寬）
    """
    # 1. 沒有經緯度的地點沒辦法算距離，先拿掉
    #    （「找不到資料」之類不是數字的也算沒有，避免 float() 出錯）
    has_pos = pd.to_numeric(df["lat"], errors="coerce").notna() & \
        pd.to_numeric(df["lng"], errors="coerce").notna()
    data = df[has_pos].copy()

    # 2. 算每個地點離起點、終點多遠，取比較近的那個
    s_lat, s_lng = map(float, STATION_POS[start_station].split(","))
    e_lat, e_lng = map(float, STATION_POS[end_station].split(","))
    data["near_km"] = [
        min(distance_km(float(r["lat"]), float(r["lng"]), s_lat, s_lng),
            distance_km(float(r["lat"]), float(r["lng"]), e_lat, e_lng))
        for _, r in data.iterrows()
    ]
    data = data[data["near_km"] <= NEAR_KM]

    # 3. 每個類別分開篩：先用全部條件，不夠 3 個就放寬主題，再不夠就連對象也放寬
    results = []
    for category in categories:
        pool = data[data["category"] == category]
        # astype(bool)：確保結果是 True/False（類別一個地點都沒有時，不加這個會出錯）
        who_ok = pool["suitable_for"].apply(_has, word=who).astype(bool)
        theme_ok = pool["themes"].apply(_has, word=theme).astype(bool)
        strict = pool[who_ok & theme_ok]
        no_theme = pool[who_ok]

        if len(strict) >= MIN_CANDIDATES:
            chosen, relaxed = strict, ""
        elif len(no_theme) >= MIN_CANDIDATES:
            chosen, relaxed = no_theme, "主題"
        else:
            chosen, relaxed = pool, "主題+對象"
        results.append(chosen.assign(relaxed=relaxed))

    if not results:
        return data.iloc[0:0]  # 沒選類別就回傳空的表
    return pd.concat(results).sort_values("near_km")


# ------------------------------------------------------------
# 陳映瑄的函式：她把 check.py 放進資料夾後，這裡會自動改用她的版本
# 還沒有 check.py 時，先用下面的暫代版本
# 約定：兩個函式收的「地點」都是有 lat、lng 欄位的資料（地點那一列，或捷運站）
# ------------------------------------------------------------
try:
    from check import walk_minutes, is_open
except ImportError:
    def walk_minutes(place_a, place_b):
        """【暫代｜陳映瑄】直線距離 × 1.3 繞路係數 ÷ 每分鐘 75 公尺，無條件進位。"""
        km = distance_km(float(place_a["lat"]), float(place_a["lng"]),
                         float(place_b["lat"]), float(place_b["lng"]))
        return math.ceil(km * 1.3 * 1000 / 75)

    def is_open(place, date, time):
        """【暫代｜陳映瑄】一律當作有營業。"""
        return True


def _to_min(hhmm):
    """13:30 → 810（從 0 點開始算的分鐘數），方便加減。"""
    t = datetime.strptime(hhmm, "%H:%M")
    return t.hour * 60 + t.minute


def _to_hhmm(minutes):
    """810 → 13:30"""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _station(name):
    """把站名變成有 lat、lng 的資料，跟地點一樣可以丟進 walk_minutes。"""
    lat, lng = STATION_POS[name].split(",")
    return {"name": name, "lat": lat, "lng": lng}


def _stay(row):
    if str(row["duration_min"]).isdigit():
        return int(row["duration_min"])
    return DEFAULT_STAY.get(row["category"], DEFAULT_STAY_OTHER)


def check_order(df, ids, start_station, end_station, date, start_time, end_time):
    """照「給定的順序」走一遍，算出每站抵達時間，並檢查有沒有違反規則。
    使用者手動上移、下移後，網站用這個重新計算。

    回傳：{
        "ok": 有沒有違反規則（True/False）,
        "reason": 違反的原因（沒違反就是 ""）,
        "order": 地點 id 清單（就是傳進來的順序）,
        "arrive_times": 每站抵達時間,
        "walks": 每段步行分鐘數（起點站→第1站、第1站→第2站…、最後一站→終點站）,
        "waits": 每站抵達前等了幾分鐘（例如提早到，等餐廳的用餐時段）,
        "total_walk": 總步行分鐘數,
        "end_arrive": 走到終點站的時間,
    }
    """
    rows = [df[df["id"] == pid].iloc[0] for pid in ids]
    t = _to_min(start_time)
    prev = _station(start_station)
    problems, arrive_times, walks, waits = [], [], [], []

    for i, row in enumerate(rows):
        # 走到這一站
        w = walk_minutes(prev, row)
        walks.append(w)
        t += w

        # 相鄰兩站（不含捷運站）不能超過 MAX_LEG_KM 公里
        if i > 0:
            km = distance_km(float(prev["lat"]), float(prev["lng"]), float(row["lat"]), float(row["lng"]))
            if km > MAX_LEG_KM:
                problems.append(f"{prev['name']} 到 {row['name']} 太遠（{km:.1f} 公里）")

        # 餐廳：太早到就等到用餐時段開始；太晚到就違規
        wait = 0
        if row["category"] == "餐廳":
            in_window = any(_to_min(a) <= t <= _to_min(b) for a, b in MEAL_WINDOWS)
            if not in_window:
                later = [_to_min(a) for a, _ in MEAL_WINDOWS if _to_min(a) > t]
                if later:
                    wait = later[0] - t
                else:
                    problems.append(f"{_to_hhmm(t)} 到 {row['name']}，已經過了用餐時段")
        t += wait
        waits.append(wait)
        arrive_times.append(_to_hhmm(t))

        # 抵達時、離開前都要有營業
        stay = _stay(row)
        if not is_open(row, date, _to_hhmm(t)):
            problems.append(f"{_to_hhmm(t)} 到 {row['name']} 時沒有營業")
        elif not is_open(row, date, _to_hhmm(t + stay - 1)):
            problems.append(f"在 {row['name']} 停留期間會打烊")
        t += stay
        prev = row

    # 最後走到終點站，不能超過結束時間
    w = walk_minutes(prev, _station(end_station))
    walks.append(w)
    t += w
    if t > _to_min(end_time):
        problems.append(f"走到{end_station}已經 {_to_hhmm(t)}，超過結束時間 {end_time}")

    return {
        "ok": not problems,
        "reason": "；".join(problems),
        "order": list(ids),
        "arrive_times": arrive_times,
        "walks": walks,
        "waits": waits,
        "total_walk": sum(walks),
        "end_arrive": _to_hhmm(t),
    }


def best_order(df, ids, start_station, end_station, date, start_time, end_time):
    """試遍所有順序，找出合格、而且「步行 + 等待」最少的排法。

    回傳：成功 → check_order 的結果（"ok" 是 True）
          失敗 → {"ok": False, "reason": 原因}
    """
    best = None
    reasons = {}
    for order in permutations(ids):  # 4 站 24 種、5 站 120 種
        result = check_order(df, list(order), start_station, end_station, date, start_time, end_time)
        if result["ok"]:
            # 分數：步行時間 + 等待時間，越少越好
            score = result["total_walk"] + sum(result["waits"])
            if best is None or score < best[0]:
                best = (score, result)
        else:
            # 記下每種失敗原因出現幾次，全部失敗時回報最常見的
            for reason in result["reason"].split("；"):
                key = reason.split("，")[-1] if "超過結束時間" in reason else reason
                reasons[key] = reasons.get(key, 0) + 1

    if best:
        return best[1]
    if not reasons:
        return {"ok": False, "reason": "沒有可以排的地點"}
    top = max(reasons, key=reasons.get)
    return {"ok": False, "reason": f"排不出合格的行程，最常見的原因：{top}。可以試試延長結束時間或減少站數。"}


# ------------------------------------------------------------
# 測試：在終端機執行 python3 route.py 就會跑這一段
# 用 Demo 情境：大安站出發、市政府站結束，隨便挑幾個地點
# ------------------------------------------------------------
if __name__ == "__main__":
    places = pd.read_csv("places.csv", dtype=str).fillna("")
    ids = list(places[places["category"].isin(["餐廳", "甜點", "展覽"])]["id"].head(4))
    print("測試的地點：", list(places[places["id"].isin(ids)]["name"]))
    print()
    print("4 站：", maps_link("大安站", places, ids, "市政府站"))
    print()
    print("2 站：", maps_link("大安站", places, ids[:2], "市政府站"))
    print()

    # 測試 filter_places：Demo 情境
    result = filter_places(places[places["id"] != "000"], "情侶", "紀念日",
                           ["餐廳", "甜點", "展覽"], "大安站", "市政府站")
    for category, group in result.groupby("category"):
        note = f"（放寬：{group['relaxed'].iloc[0]}）" if group["relaxed"].iloc[0] else ""
        print(f"{category}：{len(group)} 個候選{note}")
        for _, r in group.head(3).iterrows():
            print(f"   {r['name']}　{r['near_km']:.2f} 公里")
    print()

    # 測試 best_order：Demo 情境，從候選裡每類挑最近的
    demo = {"餐廳": 2, "甜點": 1, "展覽": 1}
    picked = []
    for category, n in demo.items():
        picked += list(result[result["category"] == category]["id"].head(n))
    out = best_order(places, picked, "大安站", "市政府站", "2026-12-12", "13:00", "19:00")
    if out["ok"]:
        print(f"最佳順序（總步行 {out['total_walk']} 分鐘，{out['end_arrive']} 到終點站）：")
        for pid, t, wait in zip(out["order"], out["arrive_times"], out["waits"]):
            row = places[places["id"] == pid].iloc[0]
            note = f"（先等 {wait} 分鐘）" if wait else ""
            print(f"   {t}  {row['category']}  {row['name']}{note}")
    else:
        print("排不出來：", out["reason"])
