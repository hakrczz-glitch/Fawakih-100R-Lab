import os
import time
import json
from datetime import datetime

try:
    from curl_cffi import requests as req_lib
    USING_CURL_CFFI = True
except ImportError:
    import requests as req_lib
    USING_CURL_CFFI = False

import requests as std_requests

FIREBASE_URL = os.environ.get("FIREBASE_URL", "").strip() or "https://chatapi-1ca71-default-rtdb.europe-west1.firebasedatabase.app/fawakih_100r_lab.json"
BASE_URL = os.environ.get("GAME_BASE_URL", "").strip() or "https://play.worknfp.com/Webservers/Game"
USER_ID = int(os.environ.get("GAME_USER_ID", "0").strip() or 396846368)
TOKEN = os.environ.get("GAME_TOKEN", "").strip() or "B9224813934B7376C014CBB1F45D5EE3A1F33A2CB759D0602EEA2A22EB4A53BE"
COOKIES = os.environ.get("GAME_COOKIES", "").strip()

POLL_INTERVAL = 1.5
MAX_MEMORY_ROUNDS = 100

FRUITS = {
    1: {"id": 1, "name": "برتقال", "en": "Orange",     "icon": "🍊", "mult": 5,  "weight": 22},
    2: {"id": 2, "name": "ليمون",  "en": "Lemon",      "icon": "🍋", "mult": 5,  "weight": 22},
    3: {"id": 3, "name": "عنب",    "en": "Grapes",     "icon": "🍇", "mult": 5,  "weight": 20},
    4: {"id": 4, "name": "تفاح",   "en": "Apple",      "icon": "🍎", "mult": 5,  "weight": 20},
    5: {"id": 5, "name": "فراولة", "en": "Strawberry", "icon": "🍓", "mult": 10, "weight": 9},
    6: {"id": 6, "name": "مانجو",  "en": "Mango",      "icon": "🥭", "mult": 15, "weight": 4},
    7: {"id": 7, "name": "بطيخ",   "en": "Watermelon", "icon": "🍉", "mult": 25, "weight": 2},
    8: {"id": 8, "name": "كرز",    "en": "Cherry",     "icon": "🍒", "mult": 45, "weight": 1},
}

NAME_TO_ID = {v["en"].lower(): k for k, v in FRUITS.items()}
NAME_TO_ID["grape"] = 3

logs = []
last_ping_ms = 45
rolling_memory = []

state = {
    "round_id": 0,
    "bureau_ident": 0,
    "start_second_num": 0,
    "is_open_draw": False,
    "stats": {"total_tracked": 0, "hits": 0, "accuracy": 0.0},
    "last_pred_ids": []
}


def add_log(tag, msg):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] [{tag}] {msg}"
    logs.append(line)
    if len(logs) > 25:
        logs.pop(0)
    print(line, flush=True)


def load_existing_memory():
    global rolling_memory
    try:
        r = std_requests.get(FIREBASE_URL, timeout=6)
        if r.status_code == 200:
            doc = r.json() or {}
            old_hist = doc.get("history") or []
            restored = []
            for item in old_hist:
                rid = int(item.get("id", 0))
                fname = str(item.get("fruit", "")).strip().lower()
                fid = NAME_TO_ID.get(fname, 0)
                if rid > 0 and fid in FRUITS:
                    restored.append({
                        "round_id": rid,
                        "fruit_id": fid,
                        "name": FRUITS[fid]["name"],
                        "icon": FRUITS[fid]["icon"],
                        "mult": FRUITS[fid]["mult"],
                        "time": item.get("time") or datetime.now().strftime("%H:%M:%S")
                    })
            rolling_memory = restored[-MAX_MEMORY_ROUNDS:]
            add_log("MEM", f"Loaded {len(rolling_memory)}/100 rounds from isolated DB.")
    except Exception as e:
        add_log("WARN", f"Restore skipped: {str(e)[:40]}")


def merge_into_rolling_memory(new_items_newest_first):
    global rolling_memory
    if not new_items_newest_first:
        return
    chronological_batch = list(reversed(new_items_newest_first))
    if rolling_memory and chronological_batch:
        last_stored_id = rolling_memory[-1]["round_id"]
        first_new_id = chronological_batch[0]["round_id"]
        if last_stored_id > 100 and first_new_id < 25:
            rolling_memory = rolling_memory[-85:]

    recent_ids = {x["round_id"] for x in rolling_memory[-30:]}
    for item in chronological_batch:
        rid = int(item.get("round_id", 0))
        fid = int(item.get("fruit_id", 0))
        if rid > 0 and fid in FRUITS and rid not in recent_ids:
            rolling_memory.append(item)
            recent_ids.add(rid)

    if len(rolling_memory) > MAX_MEMORY_ROUNDS:
        rolling_memory = rolling_memory[-MAX_MEMORY_ROUNDS:]


def build_headers():
    domain = BASE_URL.split("/Webservers")[0]
    h = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 16; 2412DPC0AG Build/BP2A.250605.031.A3; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/158.0.8127.92 Mobile Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8;",
        "x-requested-with": "com.weieyu.yalla",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
        "referer": f"{domain}/games/yallaFruitGame4/index.html?&userid={USER_ID}&token={TOKEN}",
        "accept-language": "ar-IN,ar;q=0.9,en-US;q=0.8,en;q=0.7",
        "pragma": "no-cache",
        "cache-control": "no-cache",
    }
    if COOKIES:
        h["Cookie"] = COOKIES
    return h


def detect_juhfala_and_regime(newest_first):
    total = len(newest_first)
    if total < 4:
        return {
            "bait_score": 20,
            "bait_status": "SAFE",
            "regime_name": "بداية الرصد",
            "regime_desc": "تجميع الجولات الأولى في الذاكرة المستقلة",
            "recommended_slots": 4,
            "advice": "بداية الرصد — التزم بـ 4 خانات متوازنة.",
            "drought_5x": False,
            "is_ping_pong": False,
            "post_high_trap": False
        }

    ids = [x["fruit_id"] for x in newest_first]
    mults = [x["mult"] for x in newest_first]

    streak_len = 1
    for i in range(1, total):
        if ids[i] == ids[0]:
            streak_len += 1
        else:
            break

    is_ping_pong = (total >= 4 and ids[0] == ids[2] and ids[1] == ids[3] and ids[0] != ids[1])
    drought_5x = (total >= 9 and all(m == 5 for m in mults[:9]))
    post_high_trap = any(m >= 15 for m in mults[:2])

    recent_15_high = sum(1 for m in mults[:15] if m >= 10)
    older_slice = mults[15:]
    older_high_rate = (sum(1 for m in older_slice if m >= 10) / len(older_slice)) if len(older_slice) >= 10 else 0.16
    recent_high_rate = recent_15_high / min(15, total)

    bait_score = 20
    reasons = []

    if streak_len >= 3:
        bait_score += 48
        reasons.append(f"جحفلة تكرار ({FRUITS[ids[0]]['name']} تكرر {streak_len} مرات)")
    elif streak_len == 2:
        bait_score += 18
        reasons.append(f"تكرار مزدوج لـ {FRUITS[ids[0]]['name']}")

    if drought_5x:
        bait_score += 22
        reasons.append("قفل 5x طويل (9+ جولات بدون 10x+)")

    if post_high_trap:
        bait_score += 18
        reasons.append("فترة تهدئة بعد مضاعف كبير")

    bait_score = min(95, bait_score)

    regime_name = "تدوير طبيعي"
    regime_desc = "توزيع الفواكه متوازن وقريب من الأوزان القياسية."

    if streak_len >= 3:
        regime_name = "عاصفة تكرار وجحفلة"
        regime_desc = "تكرار متتالي لنفس الفاكهة لاستنزاف مطاردي الفجوات."
    elif is_ping_pong:
        regime_name = "نمط الارتداد (ABAB)"
        regime_desc = f"تناوب متكرر بين {FRUITS[ids[0]]['name']} و {FRUITS[ids[1]]['name']}."
    elif recent_high_rate > older_high_rate * 1.65 and recent_15_high >= 4:
        regime_name = "موجة مضاعفات عالية"
        regime_desc = f"نشاط مرتفع لـ 10x–45x في آخر 15 جولة ({recent_15_high} مرات)."
    elif drought_5x:
        regime_name = "انحباس المضاعفات"
        regime_desc = "سيطرة 5x مع اقتراب ظهور مضاعف 10x أو 15x."

    if bait_score >= 68:
        bait_status = "HIGH_TRAP"
        rec_slots = 5
        advice = f"خطر جحفلة مرتفع ({bait_score}%): {' + '.join(reasons)} — يفضل تخطي الجولة أو تقليل الرهان."
    elif bait_score >= 42:
        bait_status = "CAUTION"
        rec_slots = 4
        advice = f"حذر متوسط ({bait_score}%): {' + '.join(reasons) if reasons else 'تغير في رتم الطاولة'} — الأفضل 4 خانات مع خانة تحوّط."
    else:
        bait_status = "SAFE"
        rec_slots = 3
        advice = f"الشريط مستقر ({bait_score}%): لا توجد جحفلة نشطة — مناسب لقنص 3 إلى 4 خانات."

    return {
        "bait_score": bait_score,
        "bait_status": bait_status,
        "regime_name": regime_name,
        "regime_desc": regime_desc,
        "recommended_slots": rec_slots,
        "advice": advice,
        "drought_5x": drought_5x,
        "is_ping_pong": is_ping_pong,
        "post_high_trap": post_high_trap
    }


def analyze_100_rounds():
    newest_first = list(reversed(rolling_memory[-MAX_MEMORY_ROUNDS:]))
    recent_ids = [item["fruit_id"] for item in newest_first if item.get("fruit_id") in FRUITS]
    total_recent = len(recent_ids)
    radar = detect_juhfala_and_regime(newest_first)

    scored = []
    last1 = recent_ids[0] if len(recent_ids) >= 1 else 0
    last2 = recent_ids[1] if len(recent_ids) >= 2 else 0

    for fid, info in FRUITS.items():
        gap = total_recent
        for idx, past_id in enumerate(recent_ids):
            if past_id == fid:
                gap = idx
                break

        appearances = recent_ids.count(fid)
        actual_rate = round((appearances / total_recent) * 100.0, 1) if total_recent > 0 else float(info["weight"])
        empirical_deficit = max(0.0, info["weight"] - actual_rate)

        score = float(info["weight"]) + (empirical_deficit * 0.65)
        expected_cycle = max(4, int(round(100.0 / info["weight"])))
        if gap >= expected_cycle:
            score += min(20.0, (gap - expected_cycle + 1) * (3.1 if info["mult"] <= 10 else 2.0))
        else:
            score += gap * 1.15

        if radar["drought_5x"] and info["mult"] in (10, 15):
            score += 7.5
        if radar["post_high_trap"] and info["mult"] == 5:
            score += 3.0

        if last1 == fid and last2 == fid:
            score *= 0.38
        elif last1 == fid:
            score *= 0.65
        elif radar["is_ping_pong"] and last2 == fid:
            score *= 1.22

        scored.append({
            "id": fid,
            "name": info["name"],
            "en": info["en"],
            "icon": info["icon"],
            "mult": info["mult"],
            "gap": gap,
            "appearances": appearances,
            "actual_rate": actual_rate,
            "raw_score": max(1.0, score)
        })

    total_score = sum(x["raw_score"] for x in scored) or 1.0
    for item in scored:
        item["prob"] = max(2, int(round((item["raw_score"] / total_score) * 100)))

    scored.sort(key=lambda x: x["prob"], reverse=True)

    low_5x = [x for x in scored if x["mult"] == 5]
    mid_hedge = [x for x in scored if x["mult"] in (10, 15)]
    high_hedge = [x for x in scored if x["mult"] >= 25]

    rec_count = radar["recommended_slots"]
    if rec_count == 3:
        smart_slots = low_5x[:3]
    elif rec_count == 4:
        smart_slots = low_5x[:3] + mid_hedge[:1]
    else:
        second_h = high_hedge[:1] if (high_hedge and high_hedge[0]["gap"] >= 18) else mid_hedge[1:2]
        smart_slots = low_5x[:3] + mid_hedge[:1] + second_h

    for cand in scored:
        if len(smart_slots) >= rec_count:
            break
        if not any(s["id"] == cand["id"] for s in smart_slots):
            smart_slots.append(cand)

    state["last_pred_ids"] = [s["id"] for s in smart_slots[:3]]

    return {
        "top_pick": scored[0]["en"],
        "confidence": scored[0]["prob"],
        "backup_pick": scored[1]["en"],
        "backup_conf": scored[1]["prob"],
        "smart_slots": [s["en"] for s in smart_slots],
        "recommended_slot_count": rec_count,
        "scores": {x["en"]: x["prob"] for x in scored},
        "gaps": {x["en"]: x["gap"] for x in scored},
        "actual_rates": {x["en"]: x["actual_rate"] for x in scored},
        "radar": radar
    }


def sync_dashboard(status="ONLINE", err_code=None, err_msg=None, ping=None):
    ui_history = [
        {
            "id": item["round_id"],
            "fruit": FRUITS[item["fruit_id"]]["en"],
            "mult": item["mult"],
            "time": item.get("time") or datetime.now().strftime("%H:%M:%S")
        }
        for item in rolling_memory[-MAX_MEMORY_ROUNDS:]
        if item.get("fruit_id") in FRUITS
    ]
    last = ui_history[-1] if ui_history else {"id": state["round_id"], "fruit": "Orange", "mult": 5, "time": datetime.now().strftime("%H:%M:%S")}
    analysis = analyze_100_rounds()

    payload = {
        "status": status,
        "error_code": err_code,
        "error_msg": err_msg,
        "memory_size": len(ui_history),
        "current_round": {
            "id": state["round_id"] or (last["id"] + 1),
            "second": state["start_second_num"],
            "is_draw": state["is_open_draw"],
            "last_winner": last["fruit"],
            "last_mult": last["mult"],
            "time": last["time"]
        },
        "prediction": {
            "top_pick": analysis["top_pick"],
            "confidence": analysis["confidence"],
            "backup_pick": analysis["backup_pick"],
            "backup_conf": analysis["backup_conf"],
            "smart_slots": analysis["smart_slots"],
            "recommended_slot_count": analysis["recommended_slot_count"],
            "scores": analysis["scores"],
            "gaps": analysis["gaps"],
            "actual_rates": analysis["actual_rates"]
        },
        "ai_radar": analysis["radar"],
        "stats": state["stats"],
        "ping_ms": ping if ping is not None else last_ping_ms,
        "updated_at": datetime.now().strftime("%H:%M:%S"),
        "history": ui_history[-MAX_MEMORY_ROUNDS:],
        "logs": logs[-15:]
    }
    try:
        std_requests.patch(FIREBASE_URL, json=payload, timeout=5)
    except Exception as e:
        print("[-] Firebase Sync Error:", e, flush=True)


def get_api(endpoint, params):
    global last_ping_ms
    url = f"{BASE_URL}/{endpoint}"
    kwargs = {"headers": build_headers(), "params": params, "timeout": 8}
    if USING_CURL_CFFI:
        kwargs["impersonate"] = "chrome124"
    t0 = time.time()
    resp = req_lib.get(url, **kwargs)
    last_ping_ms = int((time.time() - t0) * 1000)
    return resp.json()


def run_forever():
    last_checked_ident = 0
    last_logged_round = 0

    while True:
        try:
            res = get_api("GameUserPersonal", {"userid": USER_ID, "token": TOKEN})
            code = str(res.get("code", ""))
            data = res.get("data")

            if code != "1000" or not isinstance(data, dict):
                msg = res.get("message") or str(res)[:100]
                add_log("ERR", f"API {code}: {msg}")
                sync_dashboard("BLOCKED", f"API_{code}", f"السيرفر رفض الطلب ({msg}) — تحقق من مطابقة IP أو التوكن.", last_ping_ms)
                time.sleep(8)
                continue

            current_no = int(data.get("currentNo", 0))
            bureau_ident = int(data.get("bureauNoIdent", current_no))
            sec = int(data.get("startSecondNum", 0))
            is_draw = bool(data.get("isopenDraw", False))

            raw_items = data.get("FruitItem") or []
            parsed_history = []
            for item in raw_items:
                fid = int(item.get("fruitId", 0))
                b_no = int(item.get("bureauNo", 0))
                if fid in FRUITS:
                    parsed_history.append({
                        "round_id": b_no,
                        "fruit_id": fid,
                        "name": FRUITS[fid]["name"],
                        "icon": FRUITS[fid]["icon"],
                        "mult": FRUITS[fid]["mult"],
                        "time": datetime.now().strftime("%H:%M:%S")
                    })

            if parsed_history:
                merge_into_rolling_memory(parsed_history)
                latest_done = rolling_memory[-1]
                if latest_done["round_id"] != last_logged_round:
                    last_logged_round = latest_done["round_id"]
                    fid = latest_done["fruit_id"]
                    add_log("WIN", f"#{latest_done['round_id']} -> {FRUITS[fid]['en']} ({latest_done['mult']}x) [Mem:{len(rolling_memory)}/100]")

            if state["bureau_ident"] != 0 and bureau_ident != state["bureau_ident"] and last_checked_ident != state["bureau_ident"]:
                prev_no = state["round_id"]
                prev_ident = state["bureau_ident"]
                last_checked_ident = prev_ident
                try:
                    bet_res = get_api("GameUserBetResult", {
                        "bureauno": prev_no,
                        "bureaunoident": prev_ident,
                        "userid": USER_ID,
                        "token": TOKEN
                    })
                    b_data = bet_res.get("data") or {}
                    win_fid = int(b_data.get("betFruitId", 0))
                    if win_fid in FRUITS:
                        merge_into_rolling_memory([{
                            "round_id": prev_no,
                            "fruit_id": win_fid,
                            "name": FRUITS[win_fid]["name"],
                            "icon": FRUITS[win_fid]["icon"],
                            "mult": FRUITS[win_fid]["mult"],
                            "time": datetime.now().strftime("%H:%M:%S")
                        }])
                        if state["last_pred_ids"]:
                            state["stats"]["total_tracked"] += 1
                            if win_fid in state["last_pred_ids"]:
                                state["stats"]["hits"] += 1
                            state["stats"]["accuracy"] = round((state["stats"]["hits"] / state["stats"]["total_tracked"]) * 100, 1)
                except Exception:
                    pass

            if bureau_ident != state["bureau_ident"]:
                state["round_id"] = current_no
                state["bureau_ident"] = bureau_ident

            state["start_second_num"] = sec
            state["is_open_draw"] = is_draw
            sync_dashboard("ONLINE", ping=last_ping_ms)

        except Exception as e:
            add_log("ERR", f"Net Glitch: {str(e)[:45]}")

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    print("✅ fawakihAI 100-Round Isolated Lab Starting...", flush=True)
    load_existing_memory()
    sync_dashboard("ONLINE", ping=45)
    run_forever()
