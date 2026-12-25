"""КИНО-КРОКОДИЛ — игра для группы: фильмы, сериалы, мультфильмы.

Студенты: /        Организатор: /admin
"""
import io, os, re, time, random, secrets, socket, string, threading
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, Response
from flask_socketio import SocketIO, emit, join_room, leave_room
from werkzeug.middleware.proxy_fix import ProxyFix
import qrcode
from words import WORDS

# ---------------- Настройки ----------------
THEME = "newyear"                   # новогодний дизайн; после праздников поставь ""
START_SCORE = 200                   # стартовые очки, чтобы было что ставить
GUESS_POINTS = [300, 200, 100]      # 1-й, 2-й, 3-й угадавший
EXPLAINER_POINTS = 100              # ведущему за каждого угадавшего
SPY_POINTS = 200                    # шпион: +200 если не поймали, −200 если поймали
DETECTIVE_POINTS = 100              # за верно названного шпиона
SPY_CHANCE = 0.4
DOUBLE_CHANCE = 0.2
CHOOSE_TIME = 15                    # секунд на выбор слова
BET_TIME = 8                        # минимум секунд на ставки
SPY_VOTE_TIME = 15
REVEAL_TIME = 6
FINAL_VOTE_TIME = 25
MAX_PLAYERS = 60

CATS = ["Фильм", "Сериал", "Мультфильм"]
MODES = {
    "talk":  ("🗣", "Объясняй словами", "Говори что угодно, кроме слов из названия"),
    "role":  ("🎭", "Карточка роли", "Объясняй словами, но в образе"),
    "mime":  ("🤐", "Только жесты", "Молчи и показывай руками, лицом, всем телом"),
    "sound": ("🔊", "Только звуки", "Никаких слов: шуми, рычи, напевай мотив"),
    "three": ("3️⃣", "Только 3 слова", "Ровно три слова на весь раунд, выбирай с умом"),
    "draw":  ("🎨", "Рисование", "Молчи и рисуй пальцем. Буквы и цифры нельзя"),
    "emoji": ("😀", "Только эмодзи", "Молчи и отправляй смайлики"),
}
ROLES = ["🤖 робот", "👵 ворчливая бабушка", "😈 главный злодей", "🎙 спортивный комментатор",
         "🧙 старый волшебник", "👶 трёхлетний ребёнок", "🏴‍☠️ пират", "📺 ведущий новостей",
         "🧛 вампир", "👨‍🏫 строгий учитель", "🕵️ сыщик", "🎬 режиссёр на съёмках",
         "👽 инопланетянин", "🛒 продавец на рынке", "🎤 рэпер", "😱 человек, который всего боится"]
EMOJI = ("😀 😂 😍 😎 😢 😡 😱 😴 🤔 🤫 😈 👻 💀 👽 🤖 🤡 👶 👦 👧 👨 👩 👴 👵 👸 🤴 🧙 🧛 🧟 🧜 🧚 🦸 🦹 👮 🕵️ 👨‍🍳 👨‍🚀 "
         "👫 👨‍👩‍👧 💪 👊 👋 👀 👃 👂 🦷 🧠 ❤️ 💔 💍 👑 🎩 👓 🧣 👗 👠 👟 🎒 🐶 🐱 🐭 🐰 🦊 🐻 🐼 🐯 🦁 🐮 🐷 🐸 🐵 🐔 🐧 🦉 🦇 🐺 "
         "🐴 🦄 🐝 🦋 🐜 🕷 🐢 🐍 🦎 🦖 🐉 🐙 🦀 🐠 🐬 🦈 🐘 🦒 🦓 🦛 🐿 🦔 🌲 🌴 🌹 🍄 🌍 🌙 ⭐ ☀️ ☁️ ⚡ ❄️ ☃️ 🔥 🌊 🌪 🌈 "
         "🍎 🍌 🍉 🥕 🍔 🍕 🍝 🧀 🍫 🍭 🎂 🍯 ☕ 🍷 ⚽ 🏀 🏆 🎮 🎲 🎯 🎸 🎹 🎤 🎬 🎨 🎪 🎈 🎁 🎄 🎃 🚗 🏎 🚌 🚓 🚑 🚂 ✈️ 🚀 🛸 🚁 🚢 ⛵ 🚲 "
         "🏠 🏰 🏫 🏥 🏦 🗽 🗼 🏝 🏔 🌋 🏜 📱 💻 📷 📺 ⏰ 💡 🔦 🕯 💰 💎 🔨 🔧 🔫 💣 🔪 🗡 🛡 ⚰️ 🧪 💊 💉 🚪 🛏 🚽 🧹 🔑 📖 ✉️ 🔍 "
         "🔴 🟢 🔵 ⬛ ⬜ ➕ ➖ ➡️ ⬅️ ⬆️ ⬇️ 🔄 ❌ ✅ ❓ ❗ 💤 💥 💨 👣 1️⃣ 2️⃣ 3️⃣ 5️⃣ 🔟").split(" ")
TEAMS = [("🔴", "Красные"), ("🔵", "Синие"), ("🟢", "Зелёные"), ("🟡", "Жёлтые")]

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["SECRET_KEY"] = os.environ.get("KK_SECRET_KEY", secrets.token_hex(32))
ADMIN_PASSWORD = os.environ.get("KK_ADMIN_PASSWORD", "change-this-password")
PORT = int(os.environ.get("PORT", 5000))
sio = SocketIO(app, cors_allowed_origins=[], async_mode="threading", ping_interval=15, ping_timeout=30)

lock = threading.RLock()
rooms, sid_map = {}, {}
loop_on = False
now = time.time


# ---------------- Страницы ----------------
@app.context_processor
def theme():
    return {"theme": THEME}


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80)); return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def base_url():
    if request.host.split(":")[0] in ("127.0.0.1", "localhost"):
        return f"http://{local_ip()}:{PORT}"
    return request.host_url.rstrip("/")


def admin_required(fn):
    @wraps(fn)
    def inner(*a, **k):
        return fn(*a, **k) if session.get("admin") else redirect(url_for("admin_login"))
    return inner


@app.route("/")
def play_page():
    return render_template("play.html", pin=request.args.get("pin", ""), emoji=EMOJI)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        given = request.form.get("password", "").strip().encode()
        if secrets.compare_digest(given, ADMIN_PASSWORD.strip().encode()):
            session["admin"] = True
            return redirect(url_for("admin_page"))
        flash("Неверный пароль.")
    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("play_page"))


@app.route("/admin")
@admin_required
def admin_page():
    return render_template("admin.html", total=len(WORDS), modes=MODES)


@app.route("/qr/<pin>")
@admin_required
def qr(pin):
    buf = io.BytesIO()
    qrcode.make(f"{base_url()}/?pin={pin}", box_size=10, border=2).save(buf, format="PNG")
    return Response(buf.getvalue(), mimetype="image/png")


@app.route("/health")
def health():
    return "ok"


# ---------------- Сравнение ответов ----------------
def norm(s):
    s = s.lower().replace("ё", "е").replace("э", "е").replace("й", "и")
    s = " ".join(re.sub(r"[^\w\s]", " ", s).split())
    return re.sub(r"\s+\d+$", "", s)            # «Брат 2» засчитываем как «Брат»


def lev(a, b, limit):
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def variants(word):
    return [norm(v) for v in [word[0]] + list(word[2])]


def is_match(guess, word):
    g = norm(guess)
    if len(g) < 2:
        return False
    for v in variants(word):
        if g.replace(" ", "") == v.replace(" ", ""):
            return True
        limit = 0 if len(v) < 5 else 1 if len(v) < 10 else 2
        if limit and lev(g, v, limit) <= limit:
            return True
    return False


def contains_answer(guess, word):
    """Ответ спрятан внутри длинной фразы: такое нельзя показывать всем."""
    g = f" {norm(guess)} "
    return any(f" {v} " in g for v in variants(word))


def mask(title, hint):
    """Клетки по буквам. С подсказкой открыта первая буква каждого слова."""
    out = []
    for w in title.split():
        cells, first = [], True
        for ch in w:
            if ch.isalnum():
                cells.append(ch.upper() if hint and first else "")
                first = False
            else:
                cells.append(ch)
        out.append(cells)
    return out


def letters(title):
    return [n for n in (sum(c.isalnum() for c in w) for w in title.split()) if n]


# ---------------- Состояние ----------------
def by_id(room, pid):
    return next((p for p in room["players"].values() if p["id"] == pid), None)


def online(room):
    return [p for p in room["players"].values() if p["online"]]


def add(p, d):
    p["score"] = max(0, p["score"] + d)


def to_room(room, event, data):
    sio.emit(event, data, to=room["pin"])


def feed(room, text, kind="info"):
    to_room(room, "feed", {"text": text, "kind": kind})


def fresh_stats():
    return {"score": START_SCORE, "turns": 0, "guessed": 0, "ex_total": 0, "draw_total": 0,
            "best_time": None, "spy_wins": 0, "detective": 0, "bet_profit": 0}


def captain(room, team):
    """Капитан: тот, кто раньше всех вошёл в команду и сейчас онлайн."""
    return min((p for p in online(room) if p["team"] == team), key=lambda p: p["team_at"], default=None)


def rename_team(room, i, raw):
    name = " ".join(str(raw or "").split())[:16]
    taken = any(n.casefold() == name.casefold() for k, n in enumerate(room["names"][:room["teams"]]) if k != i)
    if len(name) < 2 or taken:
        emit("notice", {"text": "Такое название уже занято." if taken else "Название: минимум 2 символа."})
        return
    room["names"][i] = name
    room["dirty"] = True
    emit("notice", {"text": f"{TEAMS[i][0]} Теперь команда называется «{name}»"})


def team_table(room):
    return [{"i": i, "icon": TEAMS[i][0], "name": room["names"][i],
             "score": sum(p["score"] for p in room["players"].values() if p["team"] == i),
             "count": sum(p["team"] == i for p in room["players"].values())}
            for i in range(room["teams"])]


def board(room):
    rd = room["round"]
    ps = sorted(room["players"].values(), key=lambda p: (-p["score"], p["joined"]))
    caps = {c["id"] for c in (captain(room, i) for i in range(room["teams"])) if c}
    return {"status": room["status"], "teams": team_table(room), "players": [
        {"id": p["id"], "name": p["name"], "score": p["score"], "place": i, "online": p["online"],
         "team": p["team"], "cap": p["id"] in caps, "ex": bool(rd and rd["explainer"] == p["id"]),
         "ok": bool(rd and p["id"] in rd["winners"])} for i, p in enumerate(ps, 1)]}


def left(rd):
    return round(max(0, rd["ends"] - now()), 1)


def public(room):
    """То, что можно видеть всем. Слова здесь нет до конца раунда."""
    rd = room["round"]
    ex = by_id(room, rd["explainer"])
    m = MODES[rd["mode"]]
    d = {"no": room["round_no"], "rounds": room["rounds"], "phase": rd["phase"], "left": left(rd),
         "dur": rd["dur"], "explainer": ex["name"] if ex else "?", "explainer_id": rd["explainer"],
         "team": ex["team"] if ex else None, "double": rd["double"], "bets_on": room["opt"]["bets"],
         "mode": {"id": rd["mode"], "icon": m[0], "name": m[1], "rule": m[2]}, "role": rd["role"],
         "winners": [by_id(room, w)["name"] for w in rd["winners"] if by_id(room, w)],
         "spy": bool(rd["spy"])}
    if rd["phase"] != "choose":
        d.update(cat=rd["word"][1], mask=mask(rd["word"][0], rd["hint"]), letters=letters(rd["word"][0]))
    if rd["phase"] in ("spyvote", "reveal"):
        d["answer"] = rd["word"][0]
    if rd["phase"] == "reveal":
        d["spy_result"] = rd["spy_result"]
    return d


def personal(room, p, base):
    rd = room["round"]
    d = dict(base)
    me = p["id"]
    d["you"] = "explainer" if me == rd["explainer"] else \
               "spy" if me == rd["spy"] and rd["phase"] != "choose" else "guesser"
    d["score"] = p["score"]
    d["bet"] = rd["bets"].get(me)
    d["guessed"] = me in rd["winners"]
    d["notes"] = rd["notes"].get(me, []) if rd["phase"] == "reveal" else []
    if d["you"] == "explainer" and rd["phase"] == "choose":
        d["options"] = [{"t": w[0], "cat": w[1]} for w in rd["options"]]
        d["pick"] = rd["pick"]
    if d["you"] in ("explainer", "spy") and rd["phase"] == "play":
        d["word"] = rd["word"][0]
    if rd["phase"] == "spyvote":
        d["voted"] = rd["votes"].get(me)
        d["cands"] = [{"id": x["id"], "name": x["name"]} for x in suspects(room) if x["id"] != me]
    return d


def suspects(room):
    rd = room["round"]
    return sorted((p for p in room["players"].values() if p["id"] == rd["spy"] or
                   (p["online"] and p["id"] != rd["explainer"] and p["id"] not in rd["winners"])),
                  key=lambda p: p["name"].casefold())


def send_round(room, only=None):
    base = public(room)
    for p in ([only] if only else list(room["players"].values())):
        if p["online"] and p["sid"]:
            sio.emit("round", personal(room, p, base), to=p["sid"])
    if not only:
        sio.emit("round", base, to="adm" + room["pin"])
        room["dirty"] = True


# ---------------- Ход игры ----------------
def pick_options(room):
    pool = [w for w in WORDS if w[1] in room["cats"] and w[0] not in room["used"]]
    if len(pool) < 3:
        room["used"].clear()
        pool = [w for w in WORDS if w[1] in room["cats"]]
    return random.sample(pool, 3)


def next_explainer(room):
    ps = online(room)
    if len(ps) < 2:
        return None
    if room["teams"]:
        alive = {p["team"] for p in ps}
        team = min(alive, key=lambda t: (room["team_turns"][t], t))
        ps = [p for p in ps if p["team"] == team]
    return min(ps, key=lambda p: (p["turns"], p["joined"]))


def start_round(room):
    if room["round_no"] >= room["rounds"]:
        return end_game(room)
    ex = next_explainer(room)
    if not ex:
        room["round"] = None
        if not room["waiting"]:
            room["waiting"] = True
            to_room(room, "notice", {"text": "Нужно минимум 2 игрока онлайн, ждём…"})
        return
    room["waiting"] = False
    room["round_no"] += 1
    ex["turns"] += 1
    if room["teams"]:
        room["team_turns"][ex["team"]] += 1
    choices = [m for m in room["modes"] if m != room["last_mode"]] or room["modes"]
    mode = random.choice(choices)
    room["last_mode"] = mode
    t = now()
    room["round"] = {
        "explainer": ex["id"], "options": pick_options(room), "pick": None, "word": None,
        "phase": "choose", "start": t, "ends": t + CHOOSE_TIME, "dur": CHOOSE_TIME,
        "mode": mode, "role": random.choice(ROLES) if mode == "role" else None,
        "double": room["opt"]["double"] and random.random() < DOUBLE_CHANCE,
        "winners": [], "hint": False, "bets": {}, "notes": {}, "last": {}, "draw": [], "emoji": [],
        "spy": None, "votes": {}, "spy_result": None}
    send_round(room)
    feed(room, f"{MODES[mode][0]} Раунд {room['round_no']}: ведёт {ex['name']}"
               + (" · ОЧКИ ×2" if room["round"]["double"] else ""))


def begin_play(room):
    rd = room["round"]
    rd["word"] = rd["options"][rd["pick"] if rd["pick"] is not None else random.randrange(3)]
    room["used"].add(rd["word"][0])
    others = [p for p in online(room) if p["id"] != rd["explainer"]]
    if room["opt"]["spy"] and len(others) >= 3 and not room["last_spy"] and random.random() < SPY_CHANCE:
        fewest = min(p["spied"] for p in others)
        spy = random.choice([p for p in others if p["spied"] == fewest])
        spy["spied"] += 1
        rd["spy"] = spy["id"]
    room["last_spy"] = bool(rd["spy"])
    rd.update(phase="play", start=now(), ends=now() + room["time"], dur=room["time"])
    send_round(room)
    if rd["spy"]:
        feed(room, "🕵️ Среди угадывающих есть шпион. Он знает слово и будет сбивать!", "hit")


def cancel_round(room, text):
    feed(room, text)
    room["round_no"] -= 1
    start_round(room)


def note(rd, pid, text):
    rd["notes"].setdefault(pid, []).append(text)


def finish_round(room, void=False):
    rd = room["round"]
    if not rd or rd["phase"] != "play":
        return
    flush(room)
    ok = bool(rd["winners"])
    ex = by_id(room, rd["explainer"])
    if not void:
        for pid, b in rd["bets"].items():
            p = by_id(room, pid)
            if not p:
                continue
            if b["yes"] == ok:
                gain = b["amount"] // 2 if b["yes"] else b["amount"] * 2
                add(p, gain); p["bet_profit"] += gain
                note(rd, pid, f"🎰 Ставка сыграла: +{gain}")
            else:
                add(p, -b["amount"]); p["bet_profit"] -= b["amount"]
                note(rd, pid, f"🎰 Ставка сгорела: −{b['amount']}")
    room["history"].append({
        "no": room["round_no"], "word": rd["word"][0], "cat": rd["word"][1], "icon": MODES[rd["mode"]][0],
        "explainer": ex["name"] if ex else "?", "draw": rd["draw"],
        "winners": [by_id(room, w)["name"] for w in rd["winners"] if by_id(room, w)]})
    feed(room, ("✅ Ответ: " if ok else "⌛ Никто не угадал. Это было: ") + f"«{rd['word'][0]}»", "done")
    if rd["spy"] and by_id(room, rd["spy"]) and not void:
        rd.update(phase="spyvote", ends=now() + SPY_VOTE_TIME, dur=SPY_VOTE_TIME)
    else:
        rd["spy"] = None
        rd.update(phase="reveal", ends=now() + REVEAL_TIME, dur=REVEAL_TIME)
    send_round(room)


def finish_spyvote(room):
    rd = room["round"]
    spy = by_id(room, rd["spy"])
    count = {}
    for target in rd["votes"].values():
        count[target] = count.get(target, 0) + 1
    mine = count.pop(rd["spy"], 0)
    caught = mine > max(count.values(), default=0)
    for voter, target in rd["votes"].items():
        p = by_id(room, voter)
        if p and target == rd["spy"]:
            add(p, DETECTIVE_POINTS); p["detective"] += 1
            note(rd, voter, f"🔍 Ты вычислил шпиона: +{DETECTIVE_POINTS}")
    if spy:
        add(spy, -SPY_POINTS if caught else SPY_POINTS)
        spy["spy_wins"] += not caught
        note(rd, spy["id"], f"🕵️ Тебя поймали: −{SPY_POINTS}" if caught else f"🕵️ Тебя не раскрыли: +{SPY_POINTS}")
        name = spy["name"]
        rd["spy_result"] = {"name": name, "caught": caught, "votes": mine}
        feed(room, f"🕵️ Шпионом был {name}: " + ("попался!" if caught else "ушёл незамеченным"), "hit")
    rd.update(phase="reveal", ends=now() + REVEAL_TIME, dur=REVEAL_TIME)
    send_round(room)


def end_game(room):
    room["round"] = None
    acted = {h["explainer"] for h in room["history"]}
    room["cands"] = [{"id": p["id"], "name": p["name"]} for p in room["players"].values() if p["name"] in acted]
    if room["opt"]["vote"] and len(room["cands"]) >= 2:
        room["status"] = "voting"
        room["vote_ends"] = now() + FINAL_VOTE_TIME
        room["final_votes"] = {}
        for p in online(room):
            send_final_vote(room, p)
        sio.emit("final_vote", vote_info(room), to="adm" + room["pin"])
        room["dirty"] = True
    else:
        finalize(room)


def vote_info(room):
    return {"left": round(max(0, room["vote_ends"] - now()), 1), "dur": FINAL_VOTE_TIME, "cands": room["cands"]}


def send_final_vote(room, p):
    d = vote_info(room)
    d["cands"] = [c for c in d["cands"] if c["id"] != p["id"]]
    d["voted"] = room["final_votes"].get(p["id"])
    sio.emit("final_vote", d, to=p["sid"])


def titles(room):
    ps = list(room["players"].values())
    out = []

    def give(icon, title, key, text, low=False):
        good = [p for p in ps if key(p)]
        if good:
            p = (min if low else max)(good, key=key)
            out.append({"icon": icon, "title": title, "name": p["name"], "text": text(p)})
    votes = {}
    for t in room["final_votes"].values():
        votes[t] = votes.get(t, 0) + 1
    give("👏", "Приз зрителей", lambda p: votes.get(p["id"], 0), lambda p: f"голосов: {votes[p['id']]}")
    give("🎭", "Лучший актёр", lambda p: p["ex_total"] / p["turns"] if p["turns"] else 0,
         lambda p: f"угадавших: {p['ex_total']}")
    give("⚡", "Самый быстрый", lambda p: p["best_time"], lambda p: f"угадал за {p['best_time']} с", True)
    give("🎬", "Киноман", lambda p: p["guessed"], lambda p: f"угадано: {p['guessed']}")
    give("🎨", "Художник", lambda p: p["draw_total"], lambda p: f"угадавших рисунок: {p['draw_total']}")
    give("🕵️", "Мастер шпионажа", lambda p: p["spy_wins"], lambda p: f"не раскрыт, раундов: {p['spy_wins']}")
    give("🔍", "Детектив", lambda p: p["detective"], lambda p: f"поймал шпионов: {p['detective']}")
    give("🎰", "Везунчик", lambda p: max(0, p["bet_profit"]), lambda p: f"на ставках +{p['bet_profit']}")
    return out


def finalize(room):
    room["status"] = "finished"
    hist = [{k: v for k, v in h.items() if k != "draw"} for h in room["history"]]
    b = board(room)
    room["final"] = {"players": b["players"], "teams": sorted(b["teams"], key=lambda t: -t["score"]),
                     "titles": titles(room), "history": hist}
    to_room(room, "game_over", room["final"])
    sio.emit("gallery", gallery(room), to="adm" + room["pin"])
    room["dirty"] = True


def gallery(room):
    return [{"word": h["word"], "by": h["explainer"], "draw": h["draw"]} for h in room["history"] if h["draw"]]


def flush(room):
    """Версии игроков и штрихи уходят пачками: так сервер держит большую группу."""
    if room["chat"]:
        to_room(room, "chat", room["chat"][-20:]); room["chat"] = []
    if room["strokes"]:
        to_room(room, "draw", room["strokes"]); room["strokes"] = []


def tick(room, t):
    flush(room)
    if room["dirty"] and t - room["board_at"] > 0.7:
        room["dirty"], room["board_at"] = False, t
        to_room(room, "board", board(room))
    if room["status"] == "voting":
        if t > room["vote_ends"] or all(p["id"] in room["final_votes"] for p in online(room)):
            finalize(room)
        return
    if room["status"] != "playing":
        return
    rd = room["round"]
    if not rd:
        return start_round(room)
    ex = by_id(room, rd["explainer"])
    gone = ex is None or (not ex["online"] and t - ex["offline_at"] > 10)
    if rd["phase"] == "choose":
        ready = rd["pick"] is not None and (not room["opt"]["bets"] or t >= rd["start"] + BET_TIME)
        if gone:
            cancel_round(room, "📵 Ведущий пропал, выходит другой")
        elif ready or t >= rd["ends"]:
            begin_play(room)
    elif rd["phase"] == "play":
        if gone:
            feed(room, "📵 Ведущий отключился")
            finish_round(room, void=True)
        elif t >= rd["ends"]:
            finish_round(room)
        elif not rd["hint"] and t > rd["start"] + rd["dur"] / 2:
            rd["hint"] = True
            send_round(room)
    elif rd["phase"] == "spyvote":
        voters = [p for p in online(room) if p["id"] != rd["spy"]]
        if t >= rd["ends"] or all(p["id"] in rd["votes"] for p in voters):
            finish_spyvote(room)
    elif t >= rd["ends"]:
        start_round(room)


def loop():
    while True:
        time.sleep(0.25)
        with lock:
            t = now()
            for room in list(rooms.values()):
                try:
                    if t - room["created"] > 6 * 3600:
                        rooms.pop(room["pin"], None)
                    else:
                        tick(room, t)
                except Exception as e:
                    print("loop error:", repr(e), flush=True)


def ensure_loop():
    global loop_on
    if not loop_on:
        loop_on = True
        sio.start_background_task(loop)


# ---------------- Организатор ----------------
def info(room):
    return {"pin": room["pin"], "url": f"{base_url()}/?pin={room['pin']}", "qr": f"/qr/{room['pin']}",
            "status": room["status"], "rounds": room["rounds"], "time": room["time"], "teams": room["teams"]}


def admin_room(data):
    return rooms.get(str((data or {}).get("pin", ""))) if session.get("admin") else None


def number(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


@sio.on("admin_create")
def admin_create(data):
    if not session.get("admin"):
        return
    data = data or {}
    with lock:
        ensure_loop()
        pin = next(p for p in iter(lambda: "".join(secrets.choice(string.digits) for _ in range(4)), None)
                   if p not in rooms)
        teams = number(data.get("teams"), 0, 4, 0)
        room = {"pin": pin, "status": "lobby", "players": {}, "created": now(),
                "rounds": number(data.get("rounds"), 2, 60, 15), "time": number(data.get("time"), 20, 180, 60),
                "teams": teams if teams > 1 else 0, "team_turns": [0] * 4,
                "names": [t[1] for t in TEAMS],
                "cats": [c for c in CATS if c in (data.get("cats") or [])] or CATS,
                "modes": [m for m in MODES if m in (data.get("modes") or [])] or ["talk"],
                "opt": {k: bool(data.get(k)) for k in ("double", "spy", "bets", "vote")},
                "round_no": 0, "round": None, "used": set(), "history": [], "last_mode": None, "last_spy": False,
                "waiting": False, "dirty": True, "board_at": 0, "chat": [], "strokes": [],
                "final_votes": {}, "vote_ends": 0, "cands": [], "final": None}
        rooms[pin] = room
        join_room(pin); join_room("adm" + pin)
        emit("room", info(room))


@sio.on("admin_hello")
def admin_hello(data):
    with lock:
        room = admin_room(data)
        if not room:
            emit("no_room"); return
        join_room(room["pin"]); join_room("adm" + room["pin"])
        emit("room", info(room)); emit("board", board(room))
        if room["round"]:
            emit("round", public(room)); send_art(room)
        if room["status"] == "voting":
            emit("final_vote", vote_info(room))
        if room["status"] == "finished":
            emit("game_over", room["final"]); emit("gallery", gallery(room))


@sio.on("admin_start")
def admin_start(data):
    with lock:
        room = admin_room(data)
        if not room or room["status"] != "lobby":
            return
        if len(online(room)) < 2:
            emit("notice", {"text": "Нужно минимум 2 игрока."}); return
        room["status"] = "playing"
        emit("room", info(room))
        start_round(room)


@sio.on("admin_skip")
def admin_skip(data):
    with lock:
        room = admin_room(data)
        rd = room and room["round"]
        if not rd:
            return
        if rd["phase"] == "choose":
            cancel_round(room, "⏭ Организатор сменил ведущего")
        elif rd["phase"] == "play":
            finish_round(room)
        elif rd["phase"] == "spyvote":
            finish_spyvote(room)
        else:
            start_round(room)


@sio.on("admin_finish")
def admin_finish(data):
    with lock:
        room = admin_room(data)
        if not room:
            return
        if room["status"] == "playing":
            rd = room["round"]
            if rd and rd["phase"] == "play":
                finish_round(room, void=True)
            elif rd and rd["phase"] == "spyvote":
                finish_spyvote(room)
            end_game(room)
        elif room["status"] == "voting":
            finalize(room)


@sio.on("admin_again")
def admin_again(data):
    with lock:
        room = admin_room(data)
        if not room or room["status"] != "finished":
            return
        for token, p in list(room["players"].items()):
            if p["online"]:
                p.update(fresh_stats())
            else:
                del room["players"][token]
        room.update(status="lobby", round_no=0, round=None, history=[], final=None, final_votes={},
                    team_turns=[0] * 4, last_mode=None, last_spy=False, dirty=True)
        to_room(room, "lobby", {})
        emit("room", info(room))


@sio.on("admin_close")
def admin_close(data):
    with lock:
        room = admin_room(data)
        if room:
            to_room(room, "closed", {})
            rooms.pop(room["pin"])
            leave_room(room["pin"]); leave_room("adm" + room["pin"])
            emit("no_room")


@sio.on("admin_team")
def admin_team(data):
    with lock:
        room = admin_room(data)
        i = number((data or {}).get("i"), -1, 3, -1)
        if room and 0 <= i < room["teams"]:
            rename_team(room, i, data.get("name"))


@sio.on("admin_kick")
def admin_kick(data):
    with lock:
        room = admin_room(data)
        if not room:
            return
        for token, p in list(room["players"].items()):
            if p["id"] == str(data.get("id")):
                if p["sid"]:
                    sio.emit("kicked", {}, to=p["sid"])
                    leave_room(room["pin"], sid=p["sid"])
                    sid_map.pop(p["sid"], None)
                del room["players"][token]
                room["dirty"] = True


# ---------------- Игроки ----------------
def send_art(room):
    rd = room["round"]
    if rd["draw"]:
        emit("draw_all", rd["draw"])
    if rd["emoji"]:
        emit("emoji", rd["emoji"])


@sio.on("join")
def on_join(data):
    data = data or {}
    pin = str(data.get("pin", "")).strip()
    name = " ".join(str(data.get("name") or "").split())[:18]
    token = str(data.get("token") or "")
    with lock:
        room = rooms.get(pin)
        if not room:
            emit("join_error", {"text": "Комната с таким PIN не найдена."}); return
        p = room["players"].get(token)
        if not p:
            err = ("Имя: минимум 2 символа." if len(name) < 2 else
                   "Игра уже закончилась." if room["status"] in ("finished", "voting") else
                   "Такое имя уже занято." if any(x["name"].casefold() == name.casefold()
                                                  for x in room["players"].values()) else
                   "Комната заполнена." if len(room["players"]) >= MAX_PLAYERS else None)
            if err:
                emit("join_error", {"text": err}); return
            token = secrets.token_urlsafe(18)
            team = min(range(room["teams"]), key=lambda i: sum(x["team"] == i for x in room["players"].values())) \
                if room["teams"] else None
            p = {"id": secrets.token_hex(4), "name": name, "sid": None, "online": True, "offline_at": 0,
                 "joined": now(), "team": team, "team_at": now(), "spied": 0, **fresh_stats()}
            if room["round_no"]:                     # опоздавший встаёт в общую очередь
                p["turns"] = min((x["turns"] for x in room["players"].values()), default=0)
            room["players"][token] = p
        if p["sid"] and p["sid"] != request.sid:
            sid_map.pop(p["sid"], None)
        p["sid"], p["online"] = request.sid, True
        sid_map[request.sid] = (pin, token)
        join_room(pin)
        room["dirty"] = True
        emit("joined", {"token": token, "pin": pin, "name": p["name"], "id": p["id"], "status": room["status"]})
        emit("board", board(room))
        if room["round"]:
            send_round(room, p); send_art(room)
        elif room["status"] == "voting":
            send_final_vote(room, p)
        elif room["status"] == "finished":
            emit("game_over", room["final"])


def me():
    pin, token = sid_map.get(request.sid, (None, None))
    room = rooms.get(pin)
    return (room, room["players"].get(token)) if room else (None, None)


def in_phase(phase):
    """Игрок и текущий раунд, если сейчас нужная фаза."""
    room, p = me()
    rd = room and room["round"]
    return (room, p, rd) if p and rd and rd["phase"] == phase else (None, None, None)


@sio.on("team")
def on_team(data):
    with lock:
        room, p = me()
        if not p or room["status"] != "lobby" or not room["teams"]:
            return
        i = number((data or {}).get("i"), 0, room["teams"] - 1, p["team"])
        size = [t["count"] for t in team_table(room)]
        if i != p["team"]:
            if size[i] > size[p["team"]]:
                emit("notice", {"text": "В этой команде и так больше людей."}); return
            p["team"], p["team_at"] = i, now()
            room["dirty"] = True


@sio.on("team_name")
def on_team_name(data):
    with lock:
        room, p = me()
        if p and room["teams"] and room["status"] == "lobby" and captain(room, p["team"]) is p:
            rename_team(room, p["team"], (data or {}).get("name"))


@sio.on("choose")
def on_choose(data):
    with lock:
        room, p, rd = in_phase("choose")
        if p and p["id"] == rd["explainer"] and rd["pick"] is None:
            rd["pick"] = number((data or {}).get("i"), 0, 2, 0)
            send_round(room, p)


@sio.on("bet")
def on_bet(data):
    with lock:
        room, p, rd = in_phase("choose")
        if not p or not room["opt"]["bets"] or p["id"] == rd["explainer"]:
            return
        amount = number((data or {}).get("amount"), 0, 200, 0)
        if amount not in (50, 100, 200) or amount > p["score"]:
            emit("notice", {"text": "Не хватает очков на такую ставку."}); return
        rd["bets"][p["id"]] = {"yes": bool(data.get("yes")), "amount": amount}
        emit("bet_ok", rd["bets"][p["id"]])


@sio.on("guess")
def on_guess(data):
    with lock:
        room, p, rd = in_phase("play")
        if not p or p["id"] == rd["explainer"] or p["id"] in rd["winners"]:
            return
        t = now()
        if t - rd["last"].get(p["id"], 0) < 0.7:
            emit("guess_result", {"ok": False, "why": "Не так быстро"}); return
        rd["last"][p["id"]] = t
        text = " ".join(str((data or {}).get("text", "")).split())[:40]
        if not text:
            return
        hit, inside = is_match(text, rd["word"]), contains_answer(text, rd["word"])
        if p["id"] == rd["spy"]:
            if hit or inside:
                emit("guess_result", {"ok": False, "why": "Шпион не может писать настоящее слово"}); return
        elif hit:
            place = len(rd["winners"])
            k = 2 if rd["double"] else 1
            pts = GUESS_POINTS[place] * k
            rd["winners"].append(p["id"])
            add(p, pts)
            p["guessed"] += 1
            took = max(0.1, round(t - rd["start"], 1))
            p["best_time"] = min(p["best_time"] or 999, took)
            note(rd, p["id"], f"✅ Угадал {place + 1}-м: +{pts}")
            ex = by_id(room, rd["explainer"])
            if ex:
                add(ex, EXPLAINER_POINTS * k)
                ex["ex_total"] += 1
                ex["draw_total"] += rd["mode"] == "draw"
                note(rd, ex["id"], f"🎤 Тебя понял {p['name']}: +{EXPLAINER_POINTS * k}")
            emit("guess_result", {"ok": True, "points": pts, "place": place + 1})
            to_room(room, "ding", {"name": p["name"], "points": pts, "place": place + 1})
            rest = [x for x in online(room) if x["id"] not in (rd["explainer"], rd["spy"]) and x["id"] not in rd["winners"]]
            if len(rd["winners"]) >= len(GUESS_POINTS) or not rest:
                finish_round(room)
            else:
                send_round(room)
            return
        elif inside:
            emit("guess_result", {"ok": False, "why": "Почти! Напиши только название"}); return
        emit("guess_result", {"ok": False, "why": "Не то" if p["id"] != rd["spy"] else "Отправлено, пусть путаются"})
        room["chat"].append({"name": p["name"], "text": text})


@sio.on("draw")
def on_draw(data):
    with lock:
        room, p, rd = in_phase("play")
        if not p or rd["mode"] != "draw" or p["id"] != rd["explainer"] or len(rd["draw"]) > 3000:
            return
        try:
            pts = [max(0, min(1000, int(v))) for v in data["p"][:240]]
            s = {"c": number(data.get("c"), 0, 7, 0), "w": number(data.get("w"), 1, 3, 1), "p": pts[:len(pts) // 2 * 2]}
        except (TypeError, ValueError, KeyError):
            return
        if s["p"]:
            rd["draw"].append(s)
            room["strokes"].append(s)


@sio.on("draw_clear")
def on_draw_clear():
    with lock:
        room, p, rd = in_phase("play")
        if p and p["id"] == rd["explainer"]:
            rd["draw"] = []
            room["strokes"] = []
            to_room(room, "draw_all", [])


@sio.on("emoji")
def on_emoji(data):
    with lock:
        room, p, rd = in_phase("play")
        if not p or rd["mode"] != "emoji" or p["id"] != rd["explainer"]:
            return
        i = number((data or {}).get("i"), -1, len(EMOJI) - 1, -2)
        if i == -1:
            rd["emoji"] = rd["emoji"][:-1]
        elif i >= 0 and len(rd["emoji"]) < 30:
            rd["emoji"].append(EMOJI[i])
        to_room(room, "emoji", rd["emoji"])


@sio.on("spy_vote")
def on_spy_vote(data):
    with lock:
        room, p, rd = in_phase("spyvote")
        target = str((data or {}).get("id"))
        if p and p["id"] != rd["spy"] and target != p["id"] and target in {x["id"] for x in suspects(room)}:
            rd["votes"][p["id"]] = target
            emit("voted", {"id": target})


@sio.on("final_vote")
def on_final_vote(data):
    with lock:
        room, p = me()
        target = str((data or {}).get("id"))
        if p and room["status"] == "voting" and target != p["id"] and target in {c["id"] for c in room["cands"]}:
            room["final_votes"][p["id"]] = target
            emit("voted", {"id": target})


@sio.on("disconnect")
def on_disconnect(*_):
    with lock:
        room, p = me()
        sid_map.pop(request.sid, None)
        if p and p["sid"] == request.sid:
            p["online"], p["offline_at"] = False, now()
            room["dirty"] = True


if __name__ == "__main__":
    print(f"\n КИНО-КРОКОДИЛ\n Организатор: http://127.0.0.1:{PORT}/admin\n Студенты:    http://{local_ip()}:{PORT}\n")
    sio.run(app, host="0.0.0.0", port=PORT, allow_unsafe_werkzeug=True)
