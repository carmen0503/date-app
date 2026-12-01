"""推薦與刷新：沿用 route.py 的篩選與排序規則。"""
import random
from collections import Counter
from route import best_order, distance_km, MAX_LEG_KM

MAX_TRIES = 40


def _order(df, ids, c):
    return best_order(df, ids, c['start'], c['end'], c['date'],
                      c['start_time'], c['end_time'])


def _weight(row, c):
    # filter_places 可能已放寬條件；仍優先推薦符合原始條件的地點。
    return 1 + 3 * (c['who'] in row['suitable_for'].split('|')) + 2 * (c['theme'] in row['themes'].split('|'))


def recommend(df, counts, conditions, shown_ids=()):
    """回傳完整且可排序的地點 ID 清單；找不到時回傳 []。"""
    rows = {r['id']: r for r in df.to_dict('records')}
    pools = {cat: [pid for pid, r in rows.items() if r['category'] == cat]
             for cat, n in counts.items() if n > 0}
    needs = [cat for cat, n in counts.items() for _ in range(int(n))]
    if not needs or any(len(pools.get(cat, [])) < n for cat, n in Counter(needs).items()):
        return []
    old = set(shown_ids)
    tested = set()
    # 預先計算距離，避免每次挑選都重算。
    nearby = {pid: set() for pid in rows}
    keys = list(rows)
    for i, a in enumerate(keys):
        for b in keys[i+1:]:
            p, q = rows[a], rows[b]
            if distance_km(float(p['lat']), float(p['lng']), float(q['lat']), float(q['lng'])) <= MAX_LEG_KM:
                nearby[a].add(b)
                nearby[b].add(a)
    checked = 0
    for _ in range(MAX_TRIES * 3):
        remaining = needs.copy()
        random.shuffle(remaining)
        # 優先抽候選較少的類別。
        remaining.sort(key=lambda cat: len(pools[cat]))
        chosen = []
        while remaining:
            available = set(rows) if not chosen else set.union(*(nearby[p] for p in chosen))
            options = [(i, [p for p in pools[cat] if p in available and p not in chosen])
                       for i, cat in enumerate(remaining)]
            options = [(i, ps) for i, ps in options if ps]
            if not options:
                break
            i, pool = min(options, key=lambda x: len(x[1]))
            pid = random.choices(pool, weights=[_weight(rows[p], conditions) * (0.25 if p in old else 1) for p in pool])[0]
            chosen.append(pid)
            remaining.pop(i)
        if remaining:
            continue
        key = frozenset(chosen)
        if key in tested or (old and key == old):
            continue
        tested.add(key)
        result = _order(df, chosen, conditions)
        checked += 1
        if result['ok']:
            return result['order']
        if checked >= MAX_TRIES:
            break
    return []


def refresh(df, current_ids, index, shown_ids, conditions):
    """保留其他景點，替換指定站點。只回傳同類、未推薦過、可重新排序的 ID。"""
    if not 0 <= index < len(current_ids):
        return None
    old = df[df['id'] == current_ids[index]]
    if old.empty:
        return None
    category = old.iloc[0]['category']
    excluded = set(shown_ids) | set(current_ids)
    pool = df[(df['category'] == category) & (~df['id'].isin(excluded))].to_dict('records')
    random.shuffle(pool)
    pool.sort(key=lambda r: _weight(r, conditions), reverse=True)
    for row in pool:
        trial = list(current_ids)
        trial[index] = row['id']
        if _order(df, trial, conditions)['ok']:
            return row['id']
    return None
