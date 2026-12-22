import logging, os, time, json, sqlite3, re
from typing import Optional
import requests
import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("russia-mobile")

VK_TOKEN = os.getenv("vk1.a.Zv8oSUpycb84gGrGMSpWOQgnBnJfCNRWV28snNzUIuJ-y0yfvucxnGLfftEIEwy314IztCaCZx5OgiPqvhJXMR2L2zG5rExrky9ivSgRIdgiA9bgaLY_8V2HTuPhK9ca1k6OBBeSp2fk7t3P5MWYO9nrUJHJaza1TkYdv5ov99cJoAxmjsWxBQnZoyxtgBwtd7Rsnhs_-G-9TlvzLurDmA", "").strip()
VK_API = "https://api.vk.com/method/"
VK_VERSION = os.getenv("VK_API_VERSION", "5.199")
OWNER_ID = int(os.getenv("OWNER_VK_ID", "897082738"))
POLL_WAIT = int(os.getenv("POLL_WAIT", "25"))
DB_FILE = os.getenv("ACCESS_DB", "access.sqlite3")

    SERVERS = {
    "moscow": {
        "title": "Москва",
        "host": "178.130.53.37",
        "port": 3306,
        "user": "gs364792",
        "password": "eIw17lU41Rdr",
        "database": "gs364792"
    },

    "kursk": {
        "title": "Курск",
        "host": "80.242.59.112",
        "port": 3306,
        "user": "gs361264",
        "password": "tPOaIewUeknk",
        "database": "gs361264"
    }
}
IDENT = re.compile(r"^[A-Za-z0-9_]+$")

def api(method, **params):
    params.update(access_token=VK_TOKEN, v=VK_VERSION)
    r = requests.get(VK_API + method, params=params, timeout=35)
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise RuntimeError(f"VK API {data['error'].get('error_code')}: {data['error'].get('error_msg')}")
    return data["response"]

def send(peer_id, message):
    # random_id is required by VK to prevent duplicate sends
    api("messages.send", peer_id=peer_id, random_id=int(time.time_ns() % 2_000_000_000), message=message[:4000])

def init_access():
    with sqlite3.connect(DB_FILE) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS access (
            vk_id INTEGER PRIMARY KEY, moscow INTEGER NOT NULL DEFAULT 0,
            kursk INTEGER NOT NULL DEFAULT 0, granted_by INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")

def is_owner(uid): return int(uid) == OWNER_ID

def rights(uid):
    if is_owner(uid): return {"moscow": True, "kursk": True}
    with sqlite3.connect(DB_FILE) as c:
        row = c.execute("SELECT moscow,kursk FROM access WHERE vk_id=?", (int(uid),)).fetchone()
    return {"moscow": bool(row[0]), "kursk": bool(row[1])} if row else {"moscow": False, "kursk": False}

def grant(uid, server, enabled):
    with sqlite3.connect(DB_FILE) as c:
        c.execute("""INSERT INTO access(vk_id,moscow,kursk,granted_by) VALUES(?,?,?,?)
          ON CONFLICT(vk_id) DO UPDATE SET moscow=excluded.moscow,kursk=excluded.kursk,granted_by=excluded.granted_by""",
          (int(uid), int(enabled if server=="moscow" else rights(uid)["moscow"]),
           int(enabled if server=="kursk" else rights(uid)["kursk"]), OWNER_ID))

def revoke_all(uid):
    with sqlite3.connect(DB_FILE) as c: c.execute("DELETE FROM access WHERE vk_id=?", (int(uid),))

def db_connect(server):
    cfg = SERVERS[server]
    missing = [k for k in ("host","user","password","database") if not cfg[k]]
    if missing: raise RuntimeError(f"Не заполнены настройки БД {cfg['title']}: {', '.join(missing)}")
    return pymysql.connect(host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"],
                           database=cfg["database"], charset="utf8mb4", cursorclass=DictCursor,
                           connect_timeout=8, read_timeout=15, write_timeout=15)

def table_columns(cur, table):
    if not IDENT.match(table): return []
    cur.execute(f"SHOW COLUMNS FROM `{table}`")
    return [x["Field"] for x in cur.fetchall()]

def find_table(cur, candidates):
    cur.execute("SHOW TABLES")
    tables = [list(x.values())[0] for x in cur.fetchall()]
    low = {t.lower(): t for t in tables}
    for c in candidates:
        if c.lower() in low: return low[c.lower()]
    return None

def search_account(server, query):
    conn = db_connect(server)
    try:
        with conn.cursor() as cur:
            table = find_table(cur, ["accounts", "account", "users", "user"])
            if not table: return "Таблица аккаунтов не найдена. Ожидалась accounts (или users/account)."
            cols = table_columns(cur, table)
            id_cols = [c for c in cols if c.lower() in ("id","account_id","uid","user_id")]
            name_cols = [c for c in cols if c.lower() in ("name","nickname","nick","username","login")]
            candidates = id_cols + name_cols
            if not candidates: return f"В таблице `{table}` не найдены подходящие поля ID/ника. Поля: {', '.join(cols[:50])}"
            conditions, args = [], []
            for col in candidates:
                conditions.append(f"`{col}` = %s" if col in id_cols and query.isdigit() else f"`{col}` LIKE %s")
                args.append(query if col in id_cols and query.isdigit() else f"%{query}%")
            cur.execute(f"SELECT * FROM `{table}` WHERE " + " OR ".join(conditions) + " LIMIT 5", args)
            rows = cur.fetchall()
            if not rows: return "Аккаунты не найдены."
            out = [f"Найдено: {len(rows)} (таблица {table})"]
            for i, row in enumerate(rows, 1):
                out.append(f"\n#{i}")
                for k, v in list(row.items())[:25]:
                    val = str(v)
                    if len(val) > 180: val = val[:177] + "..."
                    out.append(f"{k}: {val}")
            return "\n".join(out)[:3900]
    finally: conn.close()

def recent_logs(server, query):
    conn = db_connect(server)
    try:
        with conn.cursor() as cur:
            table = find_table(cur, ["logs", "log", "admin_logs", "money_logs", "actions"])
            if not table:
                cur.execute("SHOW TABLES")
                names = [list(x.values())[0] for x in cur.fetchall()]
                return "Таблица логов автоматически не найдена.\nТаблицы БД: " + ", ".join(names[:60])
            cols = table_columns(cur, table)
            search_cols = [c for c in cols if c.lower() in ("player_id","user_id","account_id","id","name","nickname","nick","username")]
            if not search_cols: search_cols = cols[:3]
            cond, args = [], []
            for col in search_cols:
                cond.append(f"`{col}` LIKE %s")
                args.append(f"%{query}%")
            cur.execute(f"SELECT * FROM `{table}` WHERE " + " OR ".join(cond) + " ORDER BY 1 DESC LIMIT 10", args)
            rows = cur.fetchall()
            if not rows: return f"Логи в `{table}` по запросу не найдены."
            lines = [f"Последние записи из `{table}`: {len(rows)}"]
            for i,row in enumerate(rows,1):
                lines.append(f"\n#{i}: " + " | ".join(f"{k}={str(v)[:120]}" for k,v in list(row.items())[:12]))
            return "\n".join(lines)[:3900]
    finally: conn.close()

HELP = """RUSSIA MOBILE | LOGS

Команды:
меню — главное меню
москва — выбрать Москву
курск — выбрать Курск
аккаунт ID_или_ник — поиск аккаунта
логи ID_или_ник — поиск логов

Владелец:
выдать VK_ID москва
выдать VK_ID курск
выдать VK_ID оба
забрать VK_ID
доступы

Доступ выдаётся по числовому VK ID."""
def handle(uid, text):
    raw = (text or "").strip()
    low = raw.lower()
    if not raw: return
    if low in ("начать","start","/start","помощь","help","меню","/help"):
        return HELP
    if low in ("москва","курск"):
        key = "moscow" if low=="москва" else "kursk"
        if not rights(uid)[key]: return "Нет доступа к этому серверу. Обратитесь к владельцу."
        return f"Выбран сервер: {SERVERS[key]['title']}\nТеперь используйте: аккаунт ID или логи ID"
    if low.startswith("выдать ") or low.startswith("забрать ") or low == "доступы":
        if not is_owner(uid): return "Эта команда доступна только владельцу."
        if low == "доступы":
            with sqlite3.connect(DB_FILE) as c: rows=c.execute("SELECT vk_id,moscow,kursk FROM access ORDER BY vk_id").fetchall()
            return "Права пользователей:\n" + ("\n".join(f"{r[0]} — Москва:{'да' if r[1] else 'нет'}, Курск:{'да' if r[2] else 'нет'}" for r in rows) or "Список пуст.")
        p=raw.split()
        if len(p)<2 or not p[1].isdigit(): return "Формат: выдать VK_ID москва|курск|оба или забрать VK_ID"
        target=int(p[1])
        if low.startswith("забрать "):
            revoke_all(target); return f"Все доступы у {target} отозваны."
        if len(p)!=3 or p[2].lower() not in ("москва","курск","оба"): return "Формат: выдать VK_ID москва|курск|оба"
        scope=p[2].lower()
        if scope in ("москва","оба"): grant(target,"moscow",True)
        if scope in ("курск","оба"): grant(target,"kursk",True)
        return f"Доступ выдан пользователю {target}: {scope}."
    match=re.match(r"^(аккаунт|акк|логи)\s+(.+)$", raw, re.I)
    if match:
        kind, query=match.group(1).lower(),match.group(2).strip()
        if not query: return "Укажите ID или ник."
        allowed=rights(uid)
        # One request is run against each server the user can access, so scopes stay explicit.
        results=[]
        for key in ("moscow","kursk"):
            if allowed[key]:
                try:
                    result = search_account(key,query) if kind in ("аккаунт","акк") else recent_logs(key,query)
                except Exception as e:
                    log.exception("DB query failed")
                    result=f"Ошибка БД {SERVERS[key]['title']}: {str(e)[:250]}"
                results.append(f"===== {SERVERS[key]['title']} =====\n{result}")
        return "\n\n".join(results) if results else "У вас нет доступа ни к одному серверу."
    return "Не понял команду. Напишите «меню»."

def main():
    if not VK_TOKEN: raise SystemExit("Укажите VK_TOKEN в переменных окружения.")
    init_access()
    lp = api("groups.getLongPollServer", group_id=int(os.getenv("VK_GROUP_ID","0"))) if os.getenv("VK_GROUP_ID") else None
    if not lp:
        raise SystemExit("Укажите VK_GROUP_ID (ID сообщества VK, только цифры).")
    server,key,ts=lp["server"],lp["key"],lp["ts"]
    log.info("RUSSIA MOBILE bot started")
    while True:
        try:
            r=requests.get(server,params={"act":"a_check","key":key,"ts":ts,"wait":POLL_WAIT},timeout=POLL_WAIT+10).json()
            if "failed" in r:
                if r["failed"] in (1,): ts=r["ts"]
                else:
                    lp=api("groups.getLongPollServer",group_id=int(os.getenv("VK_GROUP_ID")))
                    server,key,ts=lp["server"],lp["key"],lp["ts"]
                continue
            ts=r["ts"]
            for update in r.get("updates",[]):
                if update[0]!="message_new": continue
                obj = update[3] if len(update) > 3 and isinstance(update[3], dict) else (update[1] if len(update) > 1 and isinstance(update[1], dict) else {})
                message = obj.get("message", obj)
                uid = int(message.get("from_id", 0))
                peer = int(message.get("peer_id", uid))
                body = message.get("text", "")
                if not uid: continue
                try:
                    answer = handle(uid, body)
                    if answer: send(peer, answer)
                except Exception:
                    log.exception("Message handling failed")
                    send(peer, "Внутренняя ошибка. Проверьте настройки и логи приложения.")
        except KeyboardInterrupt: break
        except Exception:
            log.exception("LongPoll error; retry in 5s")
            time.sleep(5)

if __name__=="__main__":
    main()
