"""PYTHON BATTLE 2 — тест-баттл по Python с ударами и щитами.

Каждый игрок идёт по вопросам в своём темпе: ответил — сразу следующий.
За очки копятся заряды ⚡, которыми можно ударить соперника или поставить щит.
"""
import os, io, csv, time, random, secrets, string, socket, threading
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, Response
from flask_socketio import SocketIO, emit, join_room
from werkzeug.middleware.proxy_fix import ProxyFix
import qrcode
from questions import QUESTIONS

# ---------------- Настройки баттла ----------------
POINTS = {1: 100, 2: 200, 3: 300}   # очки за правильный ответ по уровню
SPEED_BONUS = 0.5                   # до +50% за скорость
STREAK_BONUS = 50                   # +50 за каждый ответ в серии начиная с 3-го
STREAK_CAP = 250
CHARGE_EVERY = 400                  # каждые 400 заработанных очков = 1 заряд ⚡
MAX_CHARGES = 3
ATTACK_COST = 1
ATTACK_DAMAGE = 200                 # удар отнимает 200 очков
SHIELD_COST = 1
SHIELD_TIME = 40                    # щит действует 40 с или до первого удара
IMMUNE_TIME = 12                    # после удара игрока нельзя бить 12 с
FEEDBACK_DELAY = 1.3                # пауза на показ «верно/неверно»
MAX_PLAYERS = 60
LEVEL_NAME = {1: "ЛЁГКИЙ", 2: "СРЕДНИЙ", 3: "СЛОЖНЫЙ"}

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["SECRET_KEY"] = os.environ.get("PB_SECRET_KEY", secrets.token_hex(32))
ADMIN_PASSWORD = os.environ.get("PB_ADMIN_PASSWORD", "change-this-password")
PORT = int(os.environ.get("PORT", 5000))
PUBLIC_URL = os.environ.get("PB_PUBLIC_URL", "").rstrip("/")
socketio = SocketIO(app, cors_allowed_origins=[], async_mode="threading",
                    ping_interval=15, ping_timeout=30)

lock = threading.RLock()
rooms = {}          # pin -> room
sid_map = {}        # sid -> (pin, token)
admin_sids = {}     # sid -> pin
loop_started = False


# ---------------- Вспомогательное ----------------
def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def base_url():
    if PUBLIC_URL:
        return PUBLIC_URL
    host = request.host.split(":")[0]
    if host in ("127.0.0.1", "localhost"):
        return f"http://{local_ip()}:{PORT}"
    return request.host_url.rstrip("/")


def admin_required(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*a, **kw)
    return wrapped


def now():
    return time.time()


def new_pin():
    while True:
        pin = "".join(secrets.choice(string.digits) for _ in range(5))
        if pin not in rooms:
            return pin


def ranking(room):
    return sorted(room["players"].values(),
                  key=lambda p: (-p["score"], -p["correct"], p["finished_at"] or 1e18))


def public_board(room):
    t = now()
    out = []
    for i, p in enumerate(ranking(room), 1):
        out.append({"id": p["id"], "name": p["name"], "score": p["score"], "place": i,
                    "done": p["done"], "online": p["online"],
                    "progress": p["idx"], "total": len(p["qlist"]) or room["count"],
                    "shield": p["shield_until"] > t, "immune": p["immune_until"] > t,
                    "streak": p["streak"]})
    return out


def me_state(p):
    t = now()
    return {"score": p["score"], "charges": p["charges"], "streak": p["streak"],
            "shield": max(0, round(p["shield_until"] - t)),
            "immune": max(0, round(p["immune_until"] - t))}


def push_me(p):
    if p["online"] and p["sid"]:
        socketio.emit("me", me_state(p), to=p["sid"])


def add_feed(room, text, kind="hit"):
    item = {"t": now(), "text": text, "kind": kind}
    room["feed"].append(item)
    room["feed"] = room["feed"][-40:]
    socketio.emit("feed", item, to=room["pin"])
    socketio.emit("feed", item, to="admin_" + room["pin"])
    room["dirty"] = True


def award(p, gained):
    p["score"] += gained
    p["earned"] += gained
    should = p["earned"] // CHARGE_EVERY
    while p["charges_awarded"] < should:
        p["charges_awarded"] += 1
        if p["charges"] < MAX_CHARGES:
            p["charges"] += 1


# ---------------- Вопросы игрока ----------------
def send_question(room, p, delay=0.0):
    """Подготовить и отправить игроку его текущий вопрос."""
    if p["idx"] >= len(p["qlist"]):
        finish_player(room, p)
        return
    q = QUESTIONS[p["qlist"][p["idx"]]]
    opts = q["opts"][:]
    random.shuffle(opts)                     # правильный ответ — в случайном месте
    p["cur_opts"] = opts
    p["cur_answer"] = opts.index(q["opts"][0])
    p["q_start"] = now() + delay
    p["deadline"] = p["q_start"] + room["time"]
    p["answered"] = False
    if p["online"] and p["sid"]:
        socketio.emit("question", {
            "n": p["idx"] + 1, "total": len(p["qlist"]),
            "level": LEVEL_NAME[q["level"]], "points": POINTS[q["level"]],
            "cat": q["cat"], "q": q["q"], "code": q["code"], "opts": opts,
            "time": room["time"], "left": round(p["deadline"] - now(), 2), "delay": delay,
        }, to=p["sid"])


def resend_question(room, p):
    """После переподключения: тот же вопрос, таймер заново."""
    q = QUESTIONS[p["qlist"][p["idx"]]]
    p["q_start"] = now()
    p["deadline"] = p["q_start"] + room["time"]
    socketio.emit("question", {
        "n": p["idx"] + 1, "total": len(p["qlist"]),
        "level": LEVEL_NAME[q["level"]], "points": POINTS[q["level"]],
        "cat": q["cat"], "q": q["q"], "code": q["code"], "opts": p["cur_opts"],
        "time": room["time"], "left": room["time"], "delay": 0,
    }, to=p["sid"])


def grade(room, p, choice):
    """choice — индекс варианта или None (время вышло)."""
    q = QUESTIONS[p["qlist"][p["idx"]]]
    p["answered"] = True
    t = now()
    elapsed = max(0.0, t - p["q_start"])
    correct = choice is not None and choice == p["cur_answer"]
    gained = 0
    if correct:
        base = POINTS[q["level"]]
        speed = int(base * SPEED_BONUS * max(0.0, 1 - elapsed / room["time"]))
        p["streak"] += 1
        p["best_streak"] = max(p["best_streak"], p["streak"])
        streak = min(STREAK_CAP, max(0, p["streak"] - 2) * STREAK_BONUS)
        gained = base + speed + streak
        award(p, gained)
        p["correct"] += 1
        p["times"].append(elapsed)
    else:
        p["streak"] = 0
        p["wrong"] += 1
    socketio.emit("result", {
        "correct": correct, "timeout": choice is None,
        "right": p["cur_opts"][p["cur_answer"]], "picked": choice,
        "right_index": p["cur_answer"], "gained": gained,
        **me_state(p)}, to=p["sid"])
    if correct and p["streak"] in (3, 5, 8, 12):
        add_feed(room, f"🔥 {p['name']} — серия {p['streak']} правильных подряд!", "streak")
    p["idx"] += 1
    room["dirty"] = True
    if p["idx"] >= len(p["qlist"]):
        finish_player(room, p, delay=FEEDBACK_DELAY)
    else:
        send_question(room, p, delay=FEEDBACK_DELAY)


def finish_player(room, p, delay=0.0):
    if p["done"]:
        return
    p["done"] = True
    p["finished_at"] = now()
    room["dirty"] = True
    if p["online"] and p["sid"]:
        socketio.emit("done", {"delay": delay, **me_state(p)}, to=p["sid"])
    add_feed(room, f"🏁 {p['name']} прошёл все вопросы ({p['score']} очков)", "done")
    if room["status"] == "playing" and all(x["done"] for x in room["players"].values()):
        end_game(room)


def final_results(room):
    rows = []
    for i, p in enumerate(ranking(room), 1):
        total = p["correct"] + p["wrong"]
        rows.append({"place": i, "id": p["id"], "name": p["name"], "score": p["score"],
                     "correct": p["correct"], "wrong": p["wrong"],
                     "accuracy": round(p["correct"] / total * 100) if total else 0,
                     "best_streak": p["best_streak"], "hits_given": p["hits_given"],
                     "hits_taken": len(p["hit_by"]), "blocked": p["blocked"],
                     "avg_time": round(sum(p["times"]) / len(p["times"]), 1) if p["times"] else 0})
    return rows


def end_game(room):
    if room["status"] == "finished":
        return
    room["status"] = "finished"
    room["ended"] = now()
    res = final_results(room)
    for p in room["players"].values():
        if p["online"] and p["sid"]:
            socketio.emit("game_over", {"results": res, "my_id": p["id"],
                                        "hit_by": p["hit_by"][-10:]}, to=p["sid"])
    socketio.emit("game_over", {"results": res}, to="admin_" + room["pin"])


# ---------------- Фоновый цикл: таймеры и таблица ----------------
def game_loop():
    while True:
        socketio.sleep(0.25)
        try:
            with lock:
                t = now()
                for room in list(rooms.values()):
                    if room["status"] == "playing":
                        for p in list(room["players"].values()):
                            if (not p["done"] and p["online"] and not p["answered"]
                                    and p["qlist"] and t > p["deadline"] + 0.3):
                                grade(room, p, None)           # время вышло
                    if room.get("dirty") and t - room.get("last_board", 0) > 0.7:
                        room["dirty"] = False
                        room["last_board"] = t
                        board = public_board(room)
                        socketio.emit("board", {"players": board, "status": room["status"]},
                                      to=room["pin"])
                        socketio.emit("board", {"players": board, "status": room["status"]},
                                      to="admin_" + room["pin"])
                    # Чистим старые комнаты (старше 6 часов)
                    if t - room["created"] > 6 * 3600:
                        rooms.pop(room["pin"], None)
        except Exception as e:                                 # цикл не должен падать
            print("game_loop error:", e)


def ensure_loop():
    global loop_started
    if not loop_started:
        loop_started = True
        socketio.start_background_task(game_loop)


# ---------------- Страницы ----------------
@app.route("/")
def index():
    return render_template("play.html", pin=request.args.get("pin", ""))


@app.route("/join")
def join_alias():
    return redirect(url_for("index", pin=request.args.get("pin", "")))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        given = request.form.get("password", "").strip().encode("utf-8")
        if secrets.compare_digest(given, ADMIN_PASSWORD.strip().encode("utf-8")):
            session["admin"] = True
            return redirect(url_for("admin_page"))
        flash("Неверный пароль.")
    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/admin")
@admin_required
def admin_page():
    return render_template("admin.html", base=base_url(), total_q=len(QUESTIONS))


@app.route("/qr/<pin>")
@admin_required
def qr_image(pin):
    img = qrcode.make(f"{base_url()}/?pin={pin}", box_size=10, border=2)
    buf = io.BytesIO(); img.save(buf, format="PNG")
    return Response(buf.getvalue(), mimetype="image/png")


@app.route("/export/<pin>")
@admin_required
def export_csv(pin):
    room = rooms.get(pin)
    if not room:
        return "Комната не найдена", 404
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Место", "Имя", "Очки", "Верно", "Неверно", "Точность %", "Лучшая серия",
                "Нанёс ударов", "Получил ударов", "Отбил щитом", "Среднее время, с"])
    for r in final_results(room):
        w.writerow([r["place"], r["name"], r["score"], r["correct"], r["wrong"], r["accuracy"],
                    r["best_streak"], r["hits_given"], r["hits_taken"], r["blocked"], r["avg_time"]])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=python_battle_{pin}.csv"})


import crocodile
crocodile.register(app, socketio, base_url, admin_required)


@app.route("/health")
def health():
    return "ok"


# ---------------- Организатор ----------------
def admin_room(data):
    if not session.get("admin"):
        emit("toast", {"text": "Нужно войти как организатор.", "kind": "bad"})
        return None
    return rooms.get(str((data or {}).get("pin", "")))


@socketio.on("admin_hello")
def admin_hello(data):
    if not session.get("admin"):
        return
    pin = str((data or {}).get("pin", ""))
    with lock:
        room = rooms.get(pin)
        if room:
            join_room("admin_" + pin)
            admin_sids[request.sid] = pin
            emit("room", room_info(room))
            emit("board", {"players": public_board(room), "status": room["status"]})
            for item in room["feed"][-15:]:
                emit("feed", item)
            if room["status"] == "finished":
                emit("game_over", {"results": final_results(room)})
        else:
            emit("no_room")


def room_info(room):
    return {"pin": room["pin"], "url": f"{base_url()}/?pin={room['pin']}",
            "qr": f"/qr/{room['pin']}", "status": room["status"],
            "count": room["count"], "time": room["time"]}


@socketio.on("admin_create")
def admin_create(data):
    if not session.get("admin"):
        emit("toast", {"text": "Нужно войти как организатор.", "kind": "bad"}); return
    try:
        count = max(5, min(len(QUESTIONS), int(data.get("count", 20))))
        qtime = max(8, min(60, int(data.get("time", 20))))
    except (TypeError, ValueError):
        count, qtime = 20, 20
    ensure_loop()
    with lock:
        pin = new_pin()
        room = {"pin": pin, "status": "lobby", "players": {}, "count": count, "time": qtime,
                "feed": [], "created": now(), "dirty": True, "last_board": 0, "ended": None}
        rooms[pin] = room
        join_room("admin_" + pin)
        admin_sids[request.sid] = pin
        emit("room", room_info(room))
        emit("board", {"players": [], "status": "lobby"})


def make_qlist(count):
    """Случайный набор вопросов: от лёгких к сложным, у каждого игрока свой."""
    by = {1: [], 2: [], 3: []}
    for i, q in enumerate(QUESTIONS):
        by[q["level"]].append(i)
    for v in by.values():
        random.shuffle(v)
    n1 = round(count * 0.35); n3 = round(count * 0.3); n2 = count - n1 - n3
    picked = by[1][:n1] + by[2][:n2] + by[3][:n3]
    rest = [i for i in by[1][n1:] + by[2][n2:] + by[3][n3:]]
    random.shuffle(rest)
    picked += rest[:count - len(picked)]
    picked.sort(key=lambda i: QUESTIONS[i]["level"] + random.random() * 0.9)
    return picked


def start_player(room, p):
    p["qlist"] = make_qlist(room["count"])
    p["idx"] = 0
    p["done"] = False
    send_question(room, p, delay=0.4)


@socketio.on("admin_start")
def admin_start(data):
    with lock:
        room = admin_room(data)
        if not room:
            return
        if room["status"] != "lobby":
            emit("toast", {"text": "Игра уже идёт.", "kind": "bad"}); return
        if not room["players"]:
            emit("toast", {"text": "Пока нет ни одного игрока.", "kind": "bad"}); return
        room["status"] = "playing"
        room["started"] = now()
        socketio.emit("start", {}, to=room["pin"])
        for p in room["players"].values():
            start_player(room, p)
        add_feed(room, "🚀 Баттл начался! Отвечай быстро, копи ⚡ и бей соперников.", "info")
        emit("room", room_info(room))


@socketio.on("admin_finish")
def admin_finish(data):
    with lock:
        room = admin_room(data)
        if room and room["status"] != "finished":
            if room["status"] == "lobby":
                emit("toast", {"text": "Игра ещё не началась.", "kind": "bad"}); return
            end_game(room)
            emit("room", room_info(room))


@socketio.on("admin_close")
def admin_close(data):
    with lock:
        room = admin_room(data)
        if room:
            socketio.emit("room_closed", {}, to=room["pin"])
            rooms.pop(room["pin"], None)
            emit("no_room")


@socketio.on("admin_kick")
def admin_kick(data):
    with lock:
        room = admin_room(data)
        if not room:
            return
        pid = str(data.get("id", ""))
        for token, p in list(room["players"].items()):
            if p["id"] == pid:
                if p["sid"]:
                    socketio.emit("kicked", {}, to=p["sid"])
                    sid_map.pop(p["sid"], None)
                del room["players"][token]
                room["dirty"] = True
                emit("toast", {"text": f"{p['name']} исключён.", "kind": "ok"})
                if room["status"] == "playing" and room["players"] and \
                        all(x["done"] for x in room["players"].values()):
                    end_game(room)
                return


# ---------------- Игроки ----------------
@socketio.on("join")
def on_join(data):
    data = data or {}
    pin = str(data.get("pin", "")).strip()
    name = " ".join(str(data.get("name", "")).split())[:18]
    token = data.get("token")
    ensure_loop()
    with lock:
        room = rooms.get(pin)
        if not room:
            emit("join_error", {"text": "Комната с таким PIN не найдена."}); return
        p = room["players"].get(token) if token else None
        if p is None:
            if len(name) < 2:
                emit("join_error", {"text": "Имя — минимум 2 символа."}); return
            if room["status"] == "finished":
                emit("join_error", {"text": "Эта игра уже закончилась."}); return
            if any(x["name"].casefold() == name.casefold() for x in room["players"].values()):
                emit("join_error", {"text": "Такое имя уже занято — добавь букву фамилии."}); return
            if len(room["players"]) >= MAX_PLAYERS:
                emit("join_error", {"text": "Комната заполнена."}); return
            token = secrets.token_urlsafe(18)
            p = {"token": token, "id": secrets.token_hex(4), "name": name, "sid": None,
                 "online": True, "score": 0, "earned": 0, "charges": 0, "charges_awarded": 0,
                 "correct": 0, "wrong": 0, "streak": 0, "best_streak": 0, "times": [],
                 "qlist": [], "idx": 0, "cur_opts": [], "cur_answer": -1,
                 "q_start": 0, "deadline": 0, "answered": True, "done": False,
                 "finished_at": None, "shield_until": 0, "immune_until": 0,
                 "hit_by": [], "hits_given": 0, "blocked": 0}
            room["players"][token] = p
            if room["status"] != "lobby":
                add_feed(room, f"👋 {name} ворвался в игру", "info")
        if p["sid"] and p["sid"] != request.sid:
            sid_map.pop(p["sid"], None)
        p["sid"] = request.sid
        p["online"] = True
        sid_map[request.sid] = (pin, token)
        join_room(pin)
        room["dirty"] = True
        emit("joined", {"token": token, "pin": pin, "name": p["name"], "id": p["id"],
                        "status": room["status"], "rules": rules()})
        emit("board", {"players": public_board(room), "status": room["status"]})
        emit("me", me_state(p))
        for item in room["feed"][-8:]:
            emit("feed", item)
        if room["status"] == "playing":
            if not p["qlist"]:
                start_player(room, p)
            elif p["done"]:
                emit("done", {"delay": 0, **me_state(p)})
            else:
                resend_question(room, p)
        elif room["status"] == "finished":
            emit("game_over", {"results": final_results(room), "my_id": p["id"],
                               "hit_by": p["hit_by"][-10:]})


def rules():
    return {"charge_every": CHARGE_EVERY, "damage": ATTACK_DAMAGE, "shield": SHIELD_TIME,
            "immune": IMMUNE_TIME, "max": MAX_CHARGES}


def current(sid):
    link = sid_map.get(sid)
    if not link:
        return None, None
    room = rooms.get(link[0])
    if not room:
        return None, None
    return room, room["players"].get(link[1])


@socketio.on("answer")
def on_answer(data):
    with lock:
        room, p = current(request.sid)
        if not p or room["status"] != "playing" or p["done"] or p["answered"]:
            return
        if now() < p["q_start"] - 0.2:
            return
        try:
            choice = int((data or {}).get("i"))
        except (TypeError, ValueError):
            return
        if not 0 <= choice < len(p["cur_opts"]):
            return
        if now() > p["deadline"] + 0.5:
            grade(room, p, None)
        else:
            grade(room, p, choice)


@socketio.on("attack")
def on_attack(data):
    with lock:
        room, p = current(request.sid)
        if not p or room["status"] != "playing":
            return
        t = now()
        if p["done"]:
            emit("toast", {"text": "Ты уже финишировал — бить больше нельзя.", "kind": "bad"}); return
        if p["charges"] < ATTACK_COST:
            emit("toast", {"text": f"Нужен заряд ⚡ (каждые {CHARGE_EVERY} очков).", "kind": "bad"}); return
        target = next((x for x in room["players"].values() if x["id"] == str((data or {}).get("id"))), None)
        if not target or target is p:
            return
        if target["done"]:
            emit("toast", {"text": f"{target['name']} уже финишировал.", "kind": "bad"}); return
        if target["score"] <= 0 and target["shield_until"] <= t:
            emit("toast", {"text": f"У {target['name']} 0 очков — нечего отнимать.", "kind": "bad"}); return
        if target["immune_until"] > t:
            left = round(target["immune_until"] - t)
            emit("toast", {"text": f"{target['name']} только что получил удар. Жди {left} с.", "kind": "bad"}); return
        p["charges"] -= ATTACK_COST
        if target["shield_until"] > t:
            target["shield_until"] = 0
            target["blocked"] += 1
            emit("toast", {"text": f"🛡 {target['name']} отбил удар щитом!", "kind": "bad"})
            if target["online"] and target["sid"]:
                socketio.emit("hit", {"by": p["name"], "dmg": 0, "blocked": True}, to=target["sid"])
            add_feed(room, f"🛡 {target['name']} отбил удар {p['name']}", "block")
            push_me(target)
        else:
            dmg = min(ATTACK_DAMAGE, target["score"])
            target["score"] -= dmg
            target["immune_until"] = t + IMMUNE_TIME
            target["hit_by"].append({"by": p["name"], "dmg": dmg, "t": t})
            p["hits_given"] += 1
            emit("toast", {"text": f"💥 Ты ударил {target['name']} (−{dmg})!", "kind": "ok"})
            if target["online"] and target["sid"]:
                socketio.emit("hit", {"by": p["name"], "dmg": dmg, "blocked": False,
                                      "immune": IMMUNE_TIME}, to=target["sid"])
            add_feed(room, f"💥 {p['name']} ударил {target['name']} (−{dmg})", "hit")
            push_me(target)
        emit("me", me_state(p))
        room["dirty"] = True


@socketio.on("shield")
def on_shield(data=None):
    with lock:
        room, p = current(request.sid)
        if not p or room["status"] != "playing" or p["done"]:
            return
        t = now()
        if p["shield_until"] > t:
            emit("toast", {"text": "Щит уже стоит.", "kind": "bad"}); return
        if p["charges"] < SHIELD_COST:
            emit("toast", {"text": f"Нужен заряд ⚡ (каждые {CHARGE_EVERY} очков).", "kind": "bad"}); return
        p["charges"] -= SHIELD_COST
        p["shield_until"] = t + SHIELD_TIME
        emit("toast", {"text": f"🛡 Щит включён на {SHIELD_TIME} с", "kind": "ok"})
        emit("me", me_state(p))
        room["dirty"] = True


@socketio.on("disconnect")
def on_disconnect(*args):
    with lock:
        admin_sids.pop(request.sid, None)
        link = sid_map.pop(request.sid, None)
        if not link:
            return
        room = rooms.get(link[0])
        if room and link[1] in room["players"]:
            p = room["players"][link[1]]
            if p["sid"] == request.sid:
                p["online"] = False
                room["dirty"] = True


if __name__ == "__main__":
    ip = local_ip()
    print("\n" + "=" * 55)
    print(" PYTHON BATTLE 2")
    print(f" Панель организатора: http://127.0.0.1:{PORT}/admin")
    print(f" Адрес для студентов: http://{ip}:{PORT}")
    print("=" * 55 + "\n")
    socketio.run(app, host="0.0.0.0", port=PORT, debug=False, allow_unsafe_werkzeug=True)
