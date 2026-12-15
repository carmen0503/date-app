"""12/15 修正的測試：python3 -m pytest tests"""
import importlib.util
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from check import is_open  # noqa: E402
from route import filter_places, maps_links  # noqa: E402

PLACES = pd.read_csv(ROOT / "places.csv", dtype=str).fillna("")
SAT, MON = "2026-12-19", "2026-12-21"


def P(hours, closed="無"):
    return {"hours": hours, "closed_days": closed}


def test_weekday_specific_hours():
    p = P("星期二、三、四、五13:00-16:30|星期六09:30-16:30", "日|一")
    assert is_open(p, SAT, "10:00")
    assert not is_open(p, SAT, "17:00")
    assert not is_open(p, MON, "14:00")
    assert is_open(p, "2026-12-15", "14:00")      # 星期二
    q = P("星期一、二、日11:30–19:40|其他日子\t\n11:30–21:30")
    assert not is_open(q, MON, "20:00") and is_open(q, SAT, "20:00")


def test_last_weekday_closed():
    p = P("11:00-20:00", "每月最後一個星期一")
    assert not is_open(p, "2026-12-28", "12:00")
    assert is_open(p, MON, "12:00")


def test_original_formats_unchanged():
    """一般寫法的結果要跟組員原本的 is_open 完全一樣。"""
    spec = importlib.util.spec_from_file_location("check_orig", "/tmp/check_orig.py")
    orig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(orig)
    days = [f"2026-12-{d:02d}" for d in range(14, 21)] + ["2026-12-01", "2026-12-07"]
    times = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)] + ["24:00"]
    rows = PLACES[~PLACES["hours"].str.contains("星期")]
    for _, r in rows.iterrows():
        for d in days:
            for t in times:
                assert is_open(r, d, t) == orig.is_open(r, d, t), (r["id"], d, t)


def test_missing_marker_does_not_crash():
    df = PLACES.copy()
    df.loc[df.index[1:4], ["lat", "lng"]] = "找不到資料"
    out = filter_places(df, "情侶", "紀念日", ["餐廳", "景點"], "大安站", "市政府站")
    assert not out["lat"].eq("找不到資料").any()


def test_maps_links_max_three_waypoints():
    ids = list(PLACES[PLACES["id"] != "000"]["id"][:5])
    for n in range(1, 6):
        links = maps_links("大安站", PLACES, ids[:n], "市政府站")
        assert len(links) == (1 if n <= 3 else 2)
        total = 0
        for _, url in links:
            q = parse_qs(urlparse(url).query)
            wps = q["waypoints"][0].split("|") if "waypoints" in q else []
            assert len(wps) <= 3
            total += len(wps) + (2 if total == 0 else 1)
        assert total == n + 2  # 起點站 + n 站 + 終點站都在


def test_task_ids_point_to_right_place():
    tasks = pd.read_csv(ROOT / "tasks.csv", dtype=str).fillna("")
    expect = {"T009": "SALT", "T010": "白狐院", "T011": "黎和", "T012": "農業陳列館", "T013": "樂埔町"}
    names = dict(zip(PLACES["id"], PLACES["name"]))
    for tid, key in expect.items():
        scope = tasks.loc[tasks["task_id"] == tid, "scope"].iloc[0]
        assert key in names.get(scope, ""), (tid, scope, names.get(scope))
