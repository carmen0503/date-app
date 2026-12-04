
# ==================================================
# task.py：隨機抽題與答案比對
# 負責人：陳映瑄
# ==================================================

import pandas as pd
import random


# 功能一：隨機抽題
def draw_task(place, suitable_for):

    # 讀取題庫
    tasks = pd.read_csv("tasks.csv", dtype=str).fillna("")

    # 排除 EX 開頭的範例題
    tasks = tasks[
        ~tasks["task_id"].str.startswith("EX")
    ]

    # 取得店家編號及類別
    place_id = str(place["id"]).zfill(3)
    category = place["category"]

    # 篩選地點專屬題及類別通用題
    candidates = tasks[
        (tasks["scope"] == place_id) |
        (tasks["scope"] == category)
    ]

    # 篩選適合對象：情侶、朋友、家人
    candidates = candidates[
        candidates["suitable_for"].apply(
            lambda x: suitable_for in x.split("|")
        )
    ]

    # 沒有符合條件的題目
    if candidates.empty:
        return None

    # 隨機抽出一道題目
    return random.choice(
        candidates.to_dict("records")
    )


# 功能二：答案比對
def check_answer(task, user_answer):

    # 開放題不需要判斷正誤
    if task["type"] == "開放":
        return None

    # 取得正確答案
    correct_answers = str(task["answer"])

    # 分開多種可接受答案
    answers = correct_answers.split("|")

    # 移除空格並統一英文大小寫
    answers = [
        a.strip().casefold()
        for a in answers
        if a.strip()
    ]

    # 處理使用者輸入
    user_answer = str(user_answer).strip().casefold()

    # 回傳答案是否正確
    return user_answer in answers
