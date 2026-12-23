"""КИНО-КРОКОДИЛ: один объясняет название фильма/сериала/мультфильма, остальные угадывают."""
import io, re, time, random, secrets, string, threading
from flask import render_template, request, session, redirect, url_for, Response
from flask_socketio import emit, join_room
import qrcode
from croc_words import WORDS

NS = "/croc"
GUESS_POINTS = [300, 200, 100]      # 1-й, 2-й, 3-й угадавший
EXPLAINER_POINTS = 100              # объясняющему за каждого угадавшего
WINNERS_PER_ROUND = 3
REVEAL_PAUSE = 5                    # секунд показываем ответ перед следующим раундом
SKIPS_PER_ROUND = 2
MAX_PLAYERS = 60

lock = threading.RLock()
rooms = {}
sid_map = {}
_loop = {"on": False}
_sio = {"s": None}


def now():
    return time.time()


# ---------- сравнение ответов ----------
def norm(s):
    s = s.lower().replace("ё", "е").replace("э", "е").replace("й", "и")
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"\s+\d+$", "", " ".join(s.split()))      # «Брат 2» засчитываем как «Брат»
    return s


def lev(a, b, limit):
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


def is_match(guess, word):
    g = norm(guess)
    if len(g) < 2:
        return False
    for variant in [word[0]] + list(word[2]):
        v = norm(variant)
        if g == v or g.replace(" ", "") == v.replace(" ", ""):
            return True
        limit = 0 if len(v) < 5 else 1 if len(v) < 10 else 2
        if limit and lev(g, v, limit) <= limit:
            return True
    return False


def mask(title):
    """Подсказка: количество букв в словах — «▢▢▢▢ ▢ ▢▢▢▢▢▢»."""
    return " ".join("".join("▢" if ch.isalnum() else ch for ch in w) for w in title.split())


# ---------- состояние ----------
def new_pin():
    while True:
        pin = "".join(secrets.choice(string.digits) for _ in range(4))
        if pin not in rooms:
            return pin


def board(room):
    ps = sorted(room["players"].values(), key=lambda p: (-p["score"], p["joined"]))
    rd = room.get("round")
    return [{"id": p["id"], "name": p["name"], "score": p["score"], "place": i + 1,
             "online": p["online"], "guessed": bool(rd and p["id"] in rd["winners"]),
             "explainer": bool(rd and rd["explainer"] == p["id"])}
            for i, p in enumerate(ps)]


def by_id(room, pid):
    return next((p for p in room["players"].values() if p["id"] == pid), None)


def sio():
    return _sio["s"]


def to_room(room, event, data):
    sio().emit(event, data, to=room["pin"], namespace=NS)
    sio().emit(event, data, to="admin_" + room["pin"], namespace=NS)


def push_board(room):
    to_room(room, "board", {"players": board(room), "status": room["status"],
                            "round_no": room["round_no"], "rounds": room["rounds"]})


def round_public(room):
    rd = room["round"]
    if not rd:
        return None
    ex = by_id(room, rd["explainer"])
    left = max(0, rd["ends"] - now())
    return {"no": room["round_no"], "rounds": room["rounds"], "explainer": ex["name"] if ex else "?",
            "explainer_id": rd["explainer"], "cat": rd["word"][1], "left": round(left, 1),
            "time": room["time"], "phase": rd["phase"],
            "hint": mask(rd["word"][0]) if rd["hint"] else None,
            "winners": [by_id(room, w)["name"] for w in rd["winners"] if by_id(room, w)],
            "answer": rd["word"][0] if rd["phase"] == "reveal" else None}


def send_round(room, p=None):
    """Разослать состояние раунда (или одному игроку)."""
    rd = room["round"]
    info = round_public(room)
    targets = [p] if p else list(room["players"].values())
    for x in targets:
        if not (x["online"] and x["sid"]):
            continue
        data = dict(info)
        if rd and x["id"] == rd["explainer"] and rd["phase"] == "play":
            data["word"] = rd["word"][0]
            data["skips"] = SKIPS_PER_ROUND - rd["skips"]
        data["you_guessed"] = bool(rd and x["id"] in rd["winners"])
        sio().emit("round", data, to=x["sid"], namespace=NS)
    if not p:
        sio().emit("round", info, to="admin_" + room["pin"], namespace=NS)


def pick_word(room):
    pool = [w for w in WORDS if w[0] not in room["used"] and w[1] in room["cats"]]
    if not pool:
        room["used"].clear()
        pool = [w for w in WORDS if w[1] in room["cats"]]
    w = random.choice(pool)
    room["used"].add(w[0])
    return w


def next_explainer(room):
    online = [p for p in room["players"].values() if p["online"]]
    if len(online) < 2:
        return None
    online.sort(key=lambda p: (p["turns"], p["joined"]))
    return online[0]


def start_round(room):
    if room["round_no"] >= room["rounds"]:
        return end_game(room)
    ex = next_explainer(room)
    if not ex:
        room["round"] = None
        room["waiting"] = True
        to_room(room, "notice", {"text": "Нужно минимум 2 игрока онлайн — ждём…"})
        return
    room["waiting"] = False
    room["round_no"] += 1
    ex["turns"] += 1
    t = now()
    room["round"] = {"explainer": ex["id"], "word": pick_word(room), "start": t,
                     "ends": t + room["time"], "winners": [], "phase": "play",
                     "skips": 0, "hint": False, "reveal_until": 0, "last_guess": {}}
    send_round(room)
    push_board(room)
    to_room(room, "feed", {"text": f"🎬 Раунд {room['round_no']}: объясняет {ex['name']}", "kind": "info"})


def finish_round(room, reason):
    rd = room["round"]
    if not rd or rd["phase"] != "play":
        return
    rd["phase"] = "reveal"
    rd["reveal_until"] = now() + REVEAL_PAUSE
    ex = by_id(room, rd["explainer"])
    if not rd["winners"]:
        text = f"⌛ Никто не угадал. Это было: «{rd['word'][0]}»"
    else:
        text = f"✅ Ответ: «{rd['word'][0]}»"
    room["history"].append({"no": room["round_no"], "word": rd["word"][0], "cat": rd["word"][1],
                            "explainer": ex["name"] if ex else "?",
                            "winners": [by_id(room, w)["name"] for w in rd["winners"] if by_id(room, w)]})
    to_room(room, "feed", {"text": text, "kind": "done"})
    send_round(room)
    push_board(room)


def end_game(room):
    room["status"] = "finished"
    room["round"] = None
    res = board(room)
    to_room(room, "game_over", {"results": res, "history": room["history"]})


def loop():
    while True:
        sio().sleep(0.25)
        try:
            with lock:
                t = now()
                for room in list(rooms.values()):
                    if room["status"] != "playing":
                        if t - room["created"] > 6 * 3600:
                            rooms.pop(room["pin"], None)
                        continue
                    rd = room["round"]
                    if room.get("waiting"):
                        if next_explainer(room):
                            start_round(room)
                        continue
                    if not rd or room.get("paused"):
                        continue
                    if rd["phase"] == "play":
                        ex = by_id(room, rd["explainer"])
                        if not rd["hint"] and t > rd["start"] + room["time"] / 2:
                            rd["hint"] = True
                            send_round(room)
                        if t >= rd["ends"]:
                            finish_round(room, "time")
                        elif ex is None or (not ex["online"] and t - ex["offline_at"] > 8):
                            to_room(room, "feed", {"text": "📵 Объясняющий отключился — новый раунд", "kind": "info"})
                            finish_round(room, "explainer_left")
                    elif rd["phase"] == "reveal" and t >= rd["reveal_until"]:
                        start_round(room)
        except Exception as e:
            print("croc loop error:", e)


def ensure_loop():
    if not _loop["on"]:
        _loop["on"] = True
        sio().start_background_task(loop)


# ---------- подключение к приложению ----------
def register(app, socketio, base_url, admin_required):
    _sio["s"] = socketio

    @app.route("/k")
    def croc_play():
        return render_template("croc_play.html", pin=request.args.get("pin", ""))

    @app.route("/admin/croc")
    @admin_required
    def croc_admin():
        return render_template("croc_admin.html", base=base_url(), total=len(WORDS))

    @app.route("/qr-croc/<pin>")
    @admin_required
    def croc_qr(pin):
        img = qrcode.make(f"{base_url()}/k?pin={pin}", box_size=10, border=2)
        buf = io.BytesIO(); img.save(buf, format="PNG")
        return Response(buf.getvalue(), mimetype="image/png")

    def info(room):
        return {"pin": room["pin"], "url": f"{base_url()}/k?pin={room['pin']}",
                "qr": f"/qr-croc/{room['pin']}", "status": room["status"],
                "rounds": room["rounds"], "time": room["time"], "cats": sorted(room["cats"])}

    def admin_room(data):
        if not session.get("admin"):
            emit("toast", {"text": "Нужно войти как организатор."}); return None
        return rooms.get(str((data or {}).get("pin", "")))

    @socketio.on("admin_create", namespace=NS)
    def a_create(data):
        if not session.get("admin"):
            return
        data = data or {}
        try:
            rounds = max(3, min(60, int(data.get("rounds", 15))))
            rtime = max(30, min(180, int(data.get("time", 60))))
        except (TypeError, ValueError):
            rounds, rtime = 15, 60
        cats = {c for c in data.get("cats", []) if c in ("Фильм", "Сериал", "Мультфильм")} or \
               {"Фильм", "Сериал", "Мультфильм"}
        ensure_loop()
        with lock:
            pin = new_pin()
            room = {"pin": pin, "status": "lobby", "players": {}, "rounds": rounds, "time": rtime,
                    "cats": cats, "round_no": 0, "round": None, "used": set(), "history": [],
                    "created": now(), "waiting": False, "paused": False}
            rooms[pin] = room
            join_room("admin_" + pin)
            emit("room", info(room))
            push_board(room)

    @socketio.on("admin_hello", namespace=NS)
    def a_hello(data):
        if not session.get("admin"):
            return
        with lock:
            room = rooms.get(str((data or {}).get("pin", "")))
            if not room:
                emit("no_room"); return
            join_room("admin_" + room["pin"])
            emit("room", info(room))
            emit("board", {"players": board(room), "status": room["status"],
                           "round_no": room["round_no"], "rounds": room["rounds"]})
            if room["round"]:
                emit("round", round_public(room))
            if room["status"] == "finished":
                emit("game_over", {"results": board(room), "history": room["history"]})

    @socketio.on("admin_start", namespace=NS)
    def a_start(data):
        with lock:
            room = admin_room(data)
            if not room or room["status"] != "lobby":
                return
            if len([p for p in room["players"].values() if p["online"]]) < 2:
                emit("toast", {"text": "Нужно минимум 2 игрока."}); return
            room["status"] = "playing"
            to_room(room, "start", {})
            start_round(room)
            emit("room", info(room))

    @socketio.on("admin_skip", namespace=NS)
    def a_skip(data):
        with lock:
            room = admin_room(data)
            if room and room["status"] == "playing" and room["round"]:
                if room["round"]["phase"] == "play":
                    finish_round(room, "admin")
                else:
                    start_round(room)

    @socketio.on("admin_reveal", namespace=NS)
    def a_reveal(data):
        with lock:
            room = admin_room(data)
            if room and room["round"]:
                emit("secret", {"word": room["round"]["word"][0]})

    @socketio.on("admin_finish", namespace=NS)
    def a_finish(data):
        with lock:
            room = admin_room(data)
            if room and room["status"] == "playing":
                if room["round"] and room["round"]["phase"] == "play":
                    finish_round(room, "admin")
                end_game(room)
                emit("room", info(room))

    @socketio.on("admin_close", namespace=NS)
    def a_close(data):
        with lock:
            room = admin_room(data)
            if room:
                socketio.emit("room_closed", {}, to=room["pin"], namespace=NS)
                rooms.pop(room["pin"], None)
                emit("no_room")

    @socketio.on("admin_kick", namespace=NS)
    def a_kick(data):
        with lock:
            room = admin_room(data)
            if not room:
                return
            for token, p in list(room["players"].items()):
                if p["id"] == str(data.get("id")):
                    if p["sid"]:
                        socketio.emit("kicked", {}, to=p["sid"], namespace=NS)
                        sid_map.pop(p["sid"], None)
                    del room["players"][token]
                    if room["round"] and room["round"]["explainer"] == p["id"] and room["round"]["phase"] == "play":
                        finish_round(room, "kicked")
                    push_board(room)
                    return

    # ----- игроки -----
    @socketio.on("join", namespace=NS)
    def p_join(data):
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
            if not p:
                if len(name) < 2:
                    emit("join_error", {"text": "Имя — минимум 2 символа."}); return
                if room["status"] == "finished":
                    emit("join_error", {"text": "Игра уже закончилась."}); return
                if any(x["name"].casefold() == name.casefold() for x in room["players"].values()):
                    emit("join_error", {"text": "Такое имя уже занято."}); return
                if len(room["players"]) >= MAX_PLAYERS:
                    emit("join_error", {"text": "Комната заполнена."}); return
                token = secrets.token_urlsafe(18)
                p = {"token": token, "id": secrets.token_hex(4), "name": name, "sid": None,
                     "online": True, "score": 0, "turns": 0, "guessed": 0, "joined": now(),
                     "offline_at": 0}
                room["players"][token] = p
                # новичок объясняет после тех, кто уже объяснял
                if room["round_no"]:
                    p["turns"] = min((x["turns"] for x in room["players"].values() if x is not p), default=0)
            if p["sid"] and p["sid"] != request.sid:
                sid_map.pop(p["sid"], None)
            p["sid"] = request.sid
            p["online"] = True
            sid_map[request.sid] = (pin, token)
            join_room(pin)
            emit("joined", {"token": token, "pin": pin, "name": p["name"], "id": p["id"],
                            "status": room["status"]})
            push_board(room)
            if room["status"] == "playing" and room["round"]:
                send_round(room, p)
            elif room["status"] == "finished":
                emit("game_over", {"results": board(room), "history": room["history"]})

    def current():
        link = sid_map.get(request.sid)
        if not link or link[0] not in rooms:
            return None, None
        room = rooms[link[0]]
        return room, room["players"].get(link[1])

    @socketio.on("guess", namespace=NS)
    def p_guess(data):
        with lock:
            room, p = current()
            if not p or room["status"] != "playing" or not room["round"]:
                return
            rd = room["round"]
            if rd["phase"] != "play" or p["id"] == rd["explainer"] or p["id"] in rd["winners"]:
                return
            t = now()
            if t - rd["last_guess"].get(p["id"], 0) < 0.6:
                return
            rd["last_guess"][p["id"]] = t
            text = " ".join(str((data or {}).get("text", "")).split())[:60]
            if not text:
                return
            ex = by_id(room, rd["explainer"])
            if is_match(text, rd["word"]):
                place = len(rd["winners"])
                pts = GUESS_POINTS[place]
                rd["winners"].append(p["id"])
                p["score"] += pts
                p["guessed"] += 1
                if ex:
                    ex["score"] += EXPLAINER_POINTS
                emit("guess_result", {"ok": True, "points": pts, "place": place + 1, "answer": rd["word"][0]})
                to_room(room, "feed", {"text": f"✅ {p['name']} угадал{'' if place else ' первым'}! +{pts}", "kind": "ok"})
                if ex and ex["online"] and ex["sid"]:
                    socketio.emit("explainer_ping", {"name": p["name"], "ok": True}, to=ex["sid"], namespace=NS)
                guessers = [x for x in room["players"].values() if x["online"] and x["id"] != rd["explainer"]]
                if len(rd["winners"]) >= WINNERS_PER_ROUND or all(x["id"] in rd["winners"] for x in guessers):
                    finish_round(room, "guessed")
                else:
                    send_round(room)
                    push_board(room)
            else:
                emit("guess_result", {"ok": False, "text": text})
                # Объясняющий и организатор видят неправильные версии — так веселее и понятнее, куда вести
                if ex and ex["online"] and ex["sid"]:
                    socketio.emit("explainer_ping", {"name": p["name"], "ok": False, "text": text}, to=ex["sid"], namespace=NS)
                socketio.emit("wrong", {"name": p["name"], "text": text}, to="admin_" + room["pin"], namespace=NS)

    @socketio.on("skip_word", namespace=NS)
    def p_skip():
        with lock:
            room, p = current()
            if not p or not room["round"]:
                return
            rd = room["round"]
            if rd["phase"] != "play" or rd["explainer"] != p["id"]:
                return
            if rd["winners"]:
                emit("toast", {"text": "Слово уже угадали — менять нельзя."}); return
            if rd["skips"] >= SKIPS_PER_ROUND:
                emit("toast", {"text": "Пропуски закончились."}); return
            rd["skips"] += 1
            rd["word"] = pick_word(room)
            rd["hint"] = False
            to_room(room, "feed", {"text": f"🔄 {p['name']} сменил слово", "kind": "info"})
            send_round(room)

    @socketio.on("disconnect", namespace=NS)
    def p_disc(*a):
        with lock:
            link = sid_map.pop(request.sid, None)
            if not link or link[0] not in rooms:
                return
            room = rooms[link[0]]
            p = room["players"].get(link[1])
            if p and p["sid"] == request.sid:
                p["online"] = False
                p["offline_at"] = now()
                push_board(room)
