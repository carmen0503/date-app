
# ==================================================
# task.py：隨機抽題與答案比對
# 負責人：陳映瑄
# ==================================================

import pandas as pd


# 功能一：隨機抽題
def draw_task(tasks_df, place_id, category, who):

    tasks = tasks_df.fillna("").copy()

    # 排除範例題
    tasks = tasks[
        ~tasks["task_id"].str.startswith("EX")
    ]

    # 篩選適合的約會對象
    tasks = tasks[
        tasks["suitable_for"].apply(
            lambda x: who in [
                s.strip() for s in x.split("|")
            ]
        )
    ]

    # 優先選擇地點專屬題
    pool = tasks[tasks["scope"] == place_id]

    # 沒有專屬題，改選類別通用題
    if pool.empty:
        pool = tasks[tasks["scope"] == category]

    # 沒有適合的題目，提供預設任務
    if pool.empty:
        return {
            "type": "開放",
            "question": "在這裡拍一張兩人合照",
            "answer": ""
        }

    # 隨機抽出一道題目
    row = pool.sample(1).iloc[0]

    return {
        "type": row["type"],
        "question": row["question"],
        "answer": row["answer"]
    }


# 功能二：答案比對
def check_answer(user_answer, answer):

    # 處理使用者輸入
    user_answer = str(user_answer).strip().casefold()

    # 空白答案不算正確
    if not user_answer:
        return False

    # 分開所有可接受的答案
    answers = [
        a.strip().casefold()
        for a in str(answer).split("|")
        if a.strip()
    ]

    # 判斷是否答對
    return user_answer in answers
