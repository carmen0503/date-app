# ============================================================
# 一日約會路線推薦網站：Streamlit 骨架（梁佳文）
#
# 執行方式：在終端機進到這個資料夾，輸入
#     python3 -m streamlit run app.py
#
# 這是「骨架」：四個頁面都能操作、能互相切換，
# 但推薦、排順序、抽題這些功能先用「暫代函式」頂著。
# 組員寫好真的函式後，只要把暫代函式換掉，畫面不用改。
#
# 畫面以手機為主（寬度約 390px），在電腦上看會置中顯示成手機寬度。
# ============================================================

import random
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

# 組員寫好的功能
from route import maps_links, filter_places, best_order, check_order  # 鍾欣庭：導航、篩選、排順序
from recommendation import recommend, refresh
from summary_templates import make_summary_image, STYLES
from task import draw_task, check_answer

st.set_page_config(page_title="一日約會", page_icon="📍", layout="centered")


# ------------------------------------------------------------
# 一、外觀設定（CSS）
# 顏色、字型、圓角都照 Claude 上的介面原型。
# 這段只管「長什麼樣子」，不影響功能。
# ------------------------------------------------------------
ORANGE = "#C2410C"      # 主色：按鈕、站號
ORANGE_DARK = "#9A3412" # 標籤文字
ORANGE_LIGHT = "#FFF1E8"
TEAL = "#0F766E"        # 類別文字、完成
GRAY = "#5E5866"        # 次要文字
LINE = "#E6E1DC"        # 邊框

st.html(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&display=swap');
html, body, [class*="st-"], button, input, textarea {{ font-family: 'Noto Sans TC', sans-serif; }}
/* 圖示要用 Streamlit 自己的圖示字型，不然會變成英文字（例如 upload） */
[data-testid="stIconMaterial"] {{ font-family: 'Material Symbols Rounded' !important; }}

/* 整頁做成手機寬度，並隱藏右上角的 Deploy 選單 */
.block-container {{ max-width: 430px; padding: 1.25rem 1rem 3rem; }}
header[data-testid="stHeader"] {{ display: none; }}

/* 主要按鈕：橘色、大顆 */
[data-testid="stBaseButton-primary"] {{
  background: {ORANGE}; border-color: {ORANGE}; border-radius: 14px;
  min-height: 54px; font-size: 17px; font-weight: 700;
}}
[data-testid="stBaseButton-primary"]:hover {{ background: {ORANGE_DARK}; border-color: {ORANGE_DARK}; }}

/* 一般按鈕、選項按鈕：圓角，至少 44px 高，手指好按 */
[data-testid="stBaseButton-secondary"] {{ border-radius: 12px; min-height: 44px; }}
button[data-variant="pills"] {{ min-height: 44px; padding: 0 18px; border-radius: 999px; font-size: 15px; }}
button[data-variant="pills"][data-selected="true"] {{ background: {ORANGE} !important; border-color: {ORANGE} !important; color: #FFFFFF !important; }}
button[data-variant="pills"][data-selected="true"] * {{ color: #FFFFFF !important; }}

/* 卡片外框 */
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: 14px; }}
</style>
""")


# ------------------------------------------------------------
# 二、讀資料
# places.csv、tasks.csv：從試算表的 places、tasks 分頁
# 「檔案 → 下載 → 逗號分隔值」匯出，放在跟 app.py 同一個資料夾
# ------------------------------------------------------------
MISSING = "找不到資料"  # 試算表裡查不到資料的格子會寫這個


@st.cache_data  # 只讀一次，之後重新整理頁面不會一直重讀
def load_csv(filename):
    # dtype=str：全部先當文字讀，避免 id 的 001 變成數字 1
    df = pd.read_csv(filename, dtype=str)
    df = df.fillna("")  # 空白格子換成空字串，比較好處理
    # 「找不到資料」一律當成空白：經緯度空白的地點不排，營業時間空白的地點 is_open 會回傳 False
    df = df.replace(MISSING, "")
    # 經緯度不是數字的（打錯字、多了空白以外的文字）也當成空白，避免 float() 讓整個網站當掉
    for col in ("lat", "lng"):
        if col in df.columns:
            df.loc[pd.to_numeric(df[col], errors="coerce").isna(), col] = ""
    return df


try:
    places = load_csv("places.csv")
    tasks = load_csv("tasks.csv")
    stations = load_csv("stations.csv")  # 試算表的 Station 分頁
except FileNotFoundError:
    st.error("找不到 places.csv、tasks.csv 或 stations.csv。請從試算表匯出，放在跟 app.py 同一個資料夾。")
    st.stop()

# 去掉範例列（id 000、task_id EX 開頭）
places = places[places["id"] != "000"]
tasks = tasks[~tasks["task_id"].str.startswith("EX")]


# ------------------------------------------------------------
# 三、暫代函式
# 名稱和「收什麼、回傳什麼」都照功能約定表（Google 文件分頁 2）。
# 裡面的做法是假的，之後由負責的組員換成真的。
# ------------------------------------------------------------

# 捷運站經緯度表：讀試算表的 Station 分頁（鍾欣庭負責維護）
# 做成 {"大安站": (緯度, 經度), ...} 的樣子，之後用站名就能查到位置
STATIONS = {row["name"]: (float(row["lat"]), float(row["lng"])) for _, row in stations.iterrows()}





# ------------------------------------------------------------
# 四、記住使用者的狀態
# Streamlit 每按一次按鈕，整個程式會從頭跑一次，
# 所以要記住的東西都放在 st.session_state 裡。
# ------------------------------------------------------------
def init_state():
    defaults = {
        "page": "選條件",       # 現在在哪一頁
        "conditions": {},       # 使用者選的條件
        "plan": [],             # 行程中的地點 id（照順序）
        "shown": [],            # 推過的地點 id（刷新時要避開）
        "task_of": {},          # 每個地點抽到的題目
        "done": {},             # 每個地點的任務有沒有完成
        "photos": {},           # 每個地點上傳的照片
        "candidates": None,     # filter_places 篩出來的候選地點
        "notice": "",           # 要提醒使用者的話
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def go(page):
    """換頁：改掉 page，再叫 Streamlit 重跑一次。"""
    st.session_state.page = page
    st.rerun()


def place(place_id):
    """用 id 找出那一列地點資料。"""
    return places[places["id"] == place_id].iloc[0]


def add_minutes(hhmm, minutes):
    """'13:00' 加 90 分鐘 → '14:30'"""
    t = datetime.strptime(hhmm, "%H:%M") + timedelta(minutes=minutes)
    return t.strftime("%H:%M")


init_state()


# ------------------------------------------------------------
# 五、小元件：用 HTML 畫出原型裡的標籤、卡片
# 注意：HTML 裡面放不了 Streamlit 按鈕，
# 所以卡片內容用 HTML 畫，按鈕放在卡片下方。
# ------------------------------------------------------------
def chips(words):
    """一排淺橘色小標籤，例如：情侶 紀念日 13:00–19:00"""
    tags = "".join(
        f'<span style="font-size:13px;padding:4px 10px;border-radius:999px;'
        f'background:{ORANGE_LIGHT};color:{ORANGE_DARK}">{w}</span>' for w in words
    )
    st.html(f'<div style="display:flex;flex-wrap:wrap;gap:6px">{tags}</div>')


def stat_boxes(items):
    """一排灰底小方塊，例如：地點 4 站 / 總步行 約 30 分鐘 / 結束 19:00"""
    boxes = "".join(
        f'<div style="flex:1;padding:12px;border-radius:12px;background:#F7F5F3">'
        f'<div style="font-size:12px;color:{GRAY}">{label}</div>'
        f'<div style="font-size:17px;font-weight:700">{value}</div></div>'
        for label, value in items
    )
    st.html(f'<div style="display:flex;gap:8px">{boxes}</div>')


def stop_badge(n):
    return (f'<span style="display:inline-flex;align-items:center;justify-content:center;'
            f'width:24px;height:24px;border-radius:999px;background:{ORANGE};color:#FFFFFF;'
            f'font-size:13px;font-weight:700">{n}</span>')


# ------------------------------------------------------------
# 六、四個頁面
# ------------------------------------------------------------
def page_conditions():
    st.html(f'<div style="font-size:15px;font-weight:700;color:{ORANGE}">一日約會</div>')
    st.html('<h1 style="margin:0;font-size:28px;line-height:1.3">今天想怎麼約會？</h1>'
            f'<p style="margin:6px 0 0;font-size:15px;color:{GRAY}">選好條件，幫你排好一整天的路線和小任務。</p>')

    # 手機上一行放不下兩個下拉選單，所以起點、終點上下排
    names = list(STATIONS)
    start = st.selectbox("起點捷運站", names, index=names.index("大安站") if "大安站" in names else 0)
    end = st.selectbox("終點捷運站", names, index=names.index("市政府站") if "市政府站" in names else 0)
    date = st.date_input("日期")

    times = [f"{h:02d}:00" for h in range(9, 23)]
    with st.container(horizontal=True):  # 兩個時間並排，手機上也不會被拆開
        start_time = st.selectbox("開始", times, index=times.index("13:00"))
        end_time = st.selectbox("結束", times, index=times.index("19:00"))

    who = st.pills("約會對象", ["情侶", "朋友", "家人"], default="情侶")
    theme = st.pills("約會主題", ["慶生", "紀念日", "citywalk"], default="紀念日")

    # 先選想去的類型，再設定每種幾站
    categories = sorted(places["category"].unique())
    picked = st.pills("想去哪些類型？（可複選）", categories, selection_mode="multi")
    counts = {}
    if picked:
        with st.container(horizontal=True):
            for category in picked:
                counts[category] = st.number_input(category, min_value=1, max_value=3,
                                                   value=1, step=1, width=110)
    total = sum(counts.values())
    if total and not 2 <= total <= 5:
        st.caption(f"目前 {total} 站，請調整成 2～5 站")
    else:
        st.caption(f"目前共 {total} 站（2～5 站）")

    ok = who and theme and 2 <= total <= 5 and start_time < end_time
    if st.button("產生行程", type="primary", width="stretch", disabled=not ok):
        st.session_state.conditions = {
            "start": start, "end": end, "date": str(date),
            "start_time": start_time, "end_time": end_time,
            "who": who, "theme": theme, "counts": counts,
        }
        # 先用 filter_places 篩出候選，推薦和刷新都只從候選裡挑
        candidates = filter_places(places, who, theme, list(counts), start, end)
        st.session_state.candidates = candidates
        with st.spinner("正在尋找合適的行程…"):
            plan = recommend(candidates, counts, st.session_state.conditions)
        if not plan:
            st.warning("目前找不到符合站數和時間的行程。請試著減少站數、延長時間或更換捷運站。")
            return
        st.session_state.notice = ""
        st.session_state.plan = plan
        st.session_state.shown = list(plan)
        st.session_state.task_of, st.session_state.done, st.session_state.photos = {}, {}, {}
        st.session_state.pop("summary_note", None)
        go("行程")
    st.html(f'<div style="text-align:center;font-size:12px;color:{GRAY}">目前收錄：中山區、大安區、信義區</div>')


def page_route():
    c = st.session_state.conditions
    plan = st.session_state.plan
    if st.button("‹ 重新選擇", type="tertiary"):
        go("選條件")
    st.html('<h1 style="margin:0;font-size:26px">你們的約會行程</h1>')
    chips([c["who"], c["theme"], f"{c['start']} → {c['end']}", f"{c['start_time']}–{c['end_time']}"])

    # 照目前的順序（使用者可能手動上下移過）計算時間，並檢查有沒有違規
    result = check_order(places, plan, c["start"], c["end"], c["date"], c["start_time"], c["end_time"])
    if st.session_state.notice:
        st.info(st.session_state.notice)
    # 依實際選中的地點提示是否放寬原始條件。
    relaxed = [r["name"] for _, r in places[places["id"].isin(plan)].iterrows()
               if c["who"] not in r["suitable_for"].split("|") or c["theme"] not in r["themes"].split("|")]
    if relaxed:
        st.caption("部分地點放寬了對象或主題條件：" + "、".join(relaxed))
    if not result["ok"]:
        st.warning("這個順序有問題：" + result["reason"])
    rows = [place(pid) for pid in plan]
    arrive = result["arrive_times"]

    # 地圖：只畫有經緯度的地點
    points = pd.DataFrame(
        [{"lat": float(r["lat"]), "lon": float(r["lng"])} for r in rows if r["lat"] and r["lng"]]
    )
    if not points.empty:
        st.map(points, height=220, color=ORANGE, size=60)

    walks = result["walks"]  # 起點站→第1站、第1站→第2站…、最後一站→終點站
    stat_boxes([("地點", f"{len(rows)} 站"),
                ("總步行", f"約 {result['total_walk']} 分鐘"),
                ("到終點站", result["end_arrive"])])

    def walk_line(text):
        st.html(f'<div style="margin-left:20px;padding:2px 0 2px 14px;border-left:2px dashed #D9D3CE;'
                f'font-size:12px;color:{GRAY}">{text}</div>')

    # 出發前提醒：試算表 reminder 欄有寫的地點，排進行程後一定要讓使用者看到
    reminders = [(i + 1, row["name"], str(row.get("reminder", "")).strip())
                 for i, row in enumerate(rows)]
    reminders = [r for r in reminders if r[2]]
    if reminders:
        st.warning("**出發前請注意**\n\n" +
                   "\n".join(f"- 第 {n} 站 {name}：{text}" for n, name, text in reminders),
                   icon="⚠️")

    walk_line(f"從{c['start']}步行約 {walks[0]} 分鐘")

    # 每一站：卡片 + 下方三個按鈕；兩站之間顯示步行時間
    for i, row in enumerate(rows):
        with st.container(border=True):
            note = f"停留 {row['duration_min']} 分鐘"
            if result["waits"][i]:
                note += f" · 先等 {result['waits'][i]} 分鐘（用餐時段）"
            if row["min_charge"]:
                note += f" · 低消 {row['min_charge']}"
            reminder = str(row.get("reminder", "")).strip()
            if reminder:
                note += (f'<div style="margin-top:6px;padding:6px 10px;border-radius:8px;'
                         f'background:#FFF4E5;color:#9A4A00;font-size:13px">⚠️ {reminder}</div>')
            st.html(
                f'<div style="display:flex;align-items:center;gap:8px">{stop_badge(i + 1)}'
                f'<span style="font-size:15px;font-weight:700">{arrive[i]}</span>'
                f'<span style="font-size:12px;color:{TEAL};font-weight:500">{row["category"]}</span></div>'
                f'<div style="font-size:17px;font-weight:700;margin-top:6px">{row["name"]}</div>'
                f'<div style="font-size:13px;color:{GRAY};margin-top:2px">{note}</div>'
            )
            with st.container(horizontal=True):
                if st.button("刷新", key=f"refresh{i}",
                             disabled=bool(st.session_state.done.get(plan[i]) or plan[i] in st.session_state.photos)):
                    with st.spinner("正在尋找替代地點…"):
                        new_id = refresh(st.session_state.candidates, plan, i, st.session_state.shown, c)
                    if new_id is None:
                        st.toast("沒有其他可排入行程且未推薦過的同類型地點")
                    else:
                        old_id = plan[i]
                        trial = list(plan)
                        trial[i] = new_id
                        # 換了一間，重新排最佳順序；成功後才更新原行程。
                        new_result = best_order(places, trial, c["start"], c["end"], c["date"],
                                                c["start_time"], c["end_time"])
                        if new_result["ok"]:
                            st.session_state.plan = new_result["order"]
                            st.session_state.shown.append(new_id)
                            for key in ("task_of", "done", "photos"):
                                st.session_state[key].pop(old_id, None)
                            st.rerun()
                        else:
                            st.toast("這個替代地點無法排入行程")
                if st.button("上移", key=f"up{i}", disabled=i == 0):
                    plan[i - 1], plan[i] = plan[i], plan[i - 1]
                    st.rerun()
                if st.button("下移", key=f"down{i}", disabled=i == len(plan) - 1):
                    plan[i + 1], plan[i] = plan[i], plan[i + 1]
                    st.rerun()
        if i < len(rows) - 1:
            walk_line(f"步行約 {walks[i + 1]} 分鐘")
        else:
            walk_line(f"步行約 {walks[i + 1]} 分鐘到{c['end']}")

    if st.button("整組重新推薦", width="stretch"):
        if any(st.session_state.done.get(pid) or pid in st.session_state.photos for pid in plan):
            st.warning("已經有任務或照片紀錄，為保留紀錄，請使用單站刷新或重新選擇。")
        else:
            with st.spinner("正在重新推薦…"):
                new_plan = recommend(st.session_state.candidates, c["counts"], c, shown_ids=plan)
            if new_plan:
                st.session_state.plan = new_plan
                st.session_state.shown = list(dict.fromkeys(st.session_state.shown + new_plan))
                st.session_state.task_of = {pid: task for pid, task in st.session_state.task_of.items() if pid in new_plan}
                st.rerun()
            else:
                st.toast("暫時找不到另一組合格行程，保留目前的行程。")
    if st.button("開始約會任務", type="primary", width="stretch"):
        go("任務")
    # 手機版 Google Maps 一個網址最多 3 個中途點，站數多時自動拆成兩段，每段一個按鈕
    links = maps_links(c["start"], places, plan, c["end"])
    if len(links) > 1:
        st.caption("站數較多，導航分成兩段：走完第 1 段再按第 2 段。")
    for label, url in links:
        st.link_button(label, url, width="stretch")


def page_tasks():
    plan = st.session_state.plan
    who = st.session_state.conditions["who"]
    if st.button("‹ 回到行程", type="tertiary"):
        go("行程")
    st.html('<h1 style="margin:0;font-size:26px">約會任務</h1>')

    done_count = sum(st.session_state.done.get(pid, False) for pid in plan)
    bars = "".join(
        f'<div style="flex:1;height:8px;border-radius:4px;background:{TEAL if i < done_count else LINE}"></div>'
        for i in range(len(plan))
    )
    st.html(f'<div style="display:flex;justify-content:space-between;font-size:14px;color:{GRAY}">'
            f'<span>每到一站，完成小任務並上傳照片</span>'
            f'<b style="color:#1F1A24">{done_count} / {len(plan)}</b></div>'
            f'<div style="display:flex;gap:4px;margin-top:8px">{bars}</div>')

    for i, pid in enumerate(plan):
        row = place(pid)
        # 每個地點只抽一次題，存起來，避免每次重跑都換題
        if pid not in st.session_state.task_of:
            st.session_state.task_of[pid] = draw_task(tasks, pid, row["category"], who)
        task = st.session_state.task_of[pid]

        st.html(f'<div style="display:flex;align-items:center;gap:8px;margin-top:8px">{stop_badge(i + 1)}'
                f'<span style="font-size:16px;font-weight:700">{row["name"]}</span></div>')
        with st.container(border=True):
            if task["type"] == "答案":
                badge = f'<span style="font-size:12px;padding:3px 8px;border-radius:6px;background:{ORANGE_LIGHT};color:{ORANGE_DARK}">問答任務</span>'
            else:
                badge = f'<span style="font-size:12px;padding:3px 8px;border-radius:6px;background:#E6F4F1;color:{TEAL}">開放任務</span>'
            st.html(f'{badge}<div style="font-size:15px;line-height:1.5;margin-top:8px">{task["question"]}</div>')

            photo = st.file_uploader("上傳照片", type=["jpg", "jpeg", "png"], key=f"photo{pid}",
                                     label_visibility="collapsed")
            if photo is not None:
                st.session_state.photos[pid] = photo

            if task["type"] == "答案":
                with st.container(horizontal=True, vertical_alignment="bottom"):
                    ans = st.text_input("輸入答案", key=f"ans{pid}", placeholder="輸入答案",
                                        label_visibility="collapsed")
                    sent = st.button("送出", key=f"send{pid}")
                if sent:
                    if check_answer(ans, task["answer"]):
                        st.session_state.done[pid] = True
                        st.rerun()
                    else:
                        st.error("再想想看")
                if st.session_state.done.get(pid):
                    st.success("答對了！")
            else:
                st.session_state.done[pid] = st.checkbox(
                    "標記完成", value=st.session_state.done.get(pid, False), key=f"done{pid}")

    if st.button("結束約會，產生今日總結", type="primary", width="stretch"):
        go("總結")
    st.html(f'<div style="text-align:center;font-size:12px;color:{GRAY}">沒完成的任務也沒關係，總結只會放已完成的</div>')


def page_summary():
    c = st.session_state.conditions
    plan = st.session_state.plan
    if st.button("‹ 回到任務", type="tertiary"):
        go("任務")
    st.html('<h1 style="margin:0;font-size:26px">今日總結</h1>')
    style = STYLES[c["who"]]
    st.caption(f"已依照約會對象套用{c['who']}版回饋圖")
    note = st.text_area(style["note"], max_chars=100, key="summary_note",
                        placeholder="寫下一句想留下的回憶（選填）")
    # 沿用行程目前順序；不把計畫時間當作實際抵達時間。
    result = check_order(places, plan, c["start"], c["end"], c["date"],
                         c["start_time"], c["end_time"])
    stops = [{"id": pid, "name": place(pid)["name"], "time": t}
             for pid, t in zip(plan, result["arrive_times"])]
    target = {"朋友": 3, "情侶": 6, "家人": 5}[c["who"]]
    uploaded = sum(
        bool(st.session_state.photos.get(pid))
        for pid in plan
    )
    remaining = max(0, target - uploaded)

    st.markdown("### 今日回憶照片")
    st.caption(f"此版型建議上傳 {target} 張照片")
    
    extra_photos = []
    if remaining > 0:
        extra_photos = st.file_uploader(
            f"還可以補充 {remaining} 張照片（選填）",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True,
            key="summary_extra_photos"
        ) or []
        extra_photos = extra_photos[:remaining]

    total = min(target, uploaded + len(extra_photos))
    st.progress(total / target)
    st.caption(f"已收集 {total} / {target} 張照片")

    if total < target:
        st.info(f"剩餘 {target - total} 個相框將自動使用原始範本素材。")
    else:
        st.success("已收集足夠的照片！")

    try:
        png = make_summary_image(
            c, stops, st.session_state.photos,
            st.session_state.done, note,
            extra_photos=extra_photos
        )

    except RuntimeError as exc:
        st.error(str(exc))
    else:
        st.image(png, width="stretch")
        st.download_button("下載今日總結圖", data=png,
                           file_name=f"date-{c['date']}-{c['who']}.png",
                           mime="image/png", type="primary", width="stretch")
    if st.button("再排一次約會", width="stretch"):
        go("選條件")


# ------------------------------------------------------------
# 七、依照 page 顯示對應的頁面
# ------------------------------------------------------------
pages = {"選條件": page_conditions, "行程": page_route, "任務": page_tasks, "總結": page_summary}
pages[st.session_state.page]()
