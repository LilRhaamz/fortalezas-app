"""
Taller de Fortalezas Personales - Flask + Socket.IO

Aplicación en tiempo real para un taller de psicología donde 15-25
participantes se dividen en grupos, seleccionan fortalezas y votan qué
fortaleza aplicar ante distintos escenarios.
"""
import os
import random
import string
from collections import Counter
from threading import Lock

from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_socketio import SocketIO, emit, join_room

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "fortalezas-secret-key-change-me")
FACILITATOR_PASSWORD = os.environ.get("FACILITATOR_PASSWORD", "admin")

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="eventlet",
    ping_timeout=60,
    ping_interval=25,
)

# ---------------------------------------------------------------------------
# Datos predefinidos
# ---------------------------------------------------------------------------
STRENGTHS = [
    {"id": "creatividad", "name": "Creatividad", "emoji": "🎨"},
    {"id": "perseverancia", "name": "Perseverancia", "emoji": "🏃"},
    {"id": "empatia", "name": "Empatía", "emoji": "💞"},
    {"id": "liderazgo", "name": "Liderazgo", "emoji": "👑"},
    {"id": "responsabilidad", "name": "Responsabilidad", "emoji": "✅"},
    {"id": "curiosidad", "name": "Curiosidad", "emoji": "🔍"},
    {"id": "optimismo", "name": "Optimismo", "emoji": "☀️"},
    {"id": "trabajo_en_equipo", "name": "Trabajo en equipo", "emoji": "🤝"},
    {"id": "honestidad", "name": "Honestidad", "emoji": "💎"},
    {"id": "adaptabilidad", "name": "Adaptabilidad", "emoji": "🌱"},
    {"id": "paciencia", "name": "Paciencia", "emoji": "⏳"},
    {"id": "valentia", "name": "Valentía", "emoji": "🦁"},
    {"id": "generosidad", "name": "Generosidad", "emoji": "🎁"},
    {"id": "humildad", "name": "Humildad", "emoji": "🌾"},
    {"id": "comunicacion", "name": "Comunicación", "emoji": "💬"},
    {"id": "resolucion_problemas", "name": "Resolución de problemas", "emoji": "🧩"},
    {"id": "organizacion", "name": "Organización", "emoji": "🗂️"},
    {"id": "iniciativa", "name": "Iniciativa", "emoji": "🚀"},
    {"id": "respeto", "name": "Respeto", "emoji": "🙏"},
    {"id": "autocontrol", "name": "Autocontrol", "emoji": "🧘"},
]
STRENGTHS_BY_ID = {s["id"]: s for s in STRENGTHS}

SCENARIOS = [
    "Un compañero está atravesando un momento difícil y no quiere hablar con nadie. ¿Qué fortaleza aplicarían para acercarse a él?",
    "El equipo debe entregar un proyecto urgente y hay desacuerdos sobre cómo dividir las tareas. ¿Qué fortaleza ayudaría a avanzar?",
    "Surge un problema inesperado que cambia por completo el plan original de la semana. ¿Qué fortaleza usarían para adaptarse?",
    "Alguien comete un error importante que afecta al grupo y tiene miedo de reconocerlo. ¿Qué fortaleza aplicarían?",
    "El grupo está desmotivado tras varios intentos fallidos. ¿Qué fortaleza los ayudaría a seguir adelante?",
    "Deben presentar una idea innovadora ante un jurado exigente con poco tiempo de preparación. ¿Qué fortaleza priorizarían?",
    "Un nuevo integrante llega al grupo y se siente fuera de lugar. ¿Qué fortaleza usarían para integrarlo?",
    "Descubren que otro equipo se está atribuyendo su trabajo. ¿Qué fortaleza aplicarían para resolverlo?",
    "Tienen que tomar una decisión rápida sin tener toda la información disponible. ¿Qué fortaleza los guiaría?",
    "Reciben una crítica dura sobre un trabajo en el que pusieron mucho esfuerzo. ¿Qué fortaleza les ayudaría a procesarla?",
]

# ---------------------------------------------------------------------------
# Estado en memoria
# ---------------------------------------------------------------------------
state_lock = Lock()

def initial_state():
    return {
        "phase": "lobby",  # lobby -> strength_selection -> scenarios -> results
        "mode": None,  # "corto" | "largo"
        "num_strengths": 0,
        "num_scenarios": 0,
        "scenarios": [],
        "current_scenario": -1,  # indice del escenario actual
        "participants": {},  # sid -> {name, group, token}
        "tokens": {},  # token -> sid (para reconexiones)
        "groups": {},  # group_id -> {"members": [sid,...], "selected": [strength_id,...], "used": [strength_id,...], "score": int}
        "strength_votes": {},  # group_id -> {sid -> [strength_id,...]}
        "scenario_votes": {},  # group_id -> {sid -> strength_id}
        "scenario_results": [],  # lista de dicts: {scenario, picks: {group_id: {strength, points, repeated}}}
    }

STATE = initial_state()

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def calc_num_groups(n_participants: int) -> int:
    """Máximo 4 grupos, mínimo 1."""
    if n_participants <= 0:
        return 0
    if n_participants <= 3:
        return 1
    if n_participants <= 7:
        return 2
    if n_participants <= 11:
        return 3
    return 4


def assign_groups(participant_sids):
    """Divide de forma balanceada: si sobran, los primeros grupos reciben 1 extra."""
    n = len(participant_sids)
    g = calc_num_groups(n)
    if g == 0:
        return {}
    random.shuffle(participant_sids)
    base = n // g
    extra = n % g
    groups = {}
    idx = 0
    for gid in range(1, g + 1):
        size = base + (1 if gid <= extra else 0)
        members = participant_sids[idx: idx + size]
        idx += size
        groups[gid] = {
            "members": members,
            "selected": [],
            "used": [],
            "score": 0,
        }
    return groups


def random_token(n=8):
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


def public_state_snapshot():
    """Versión del estado compartible con el frontend (sin sids crudos)."""
    groups_public = {}
    for gid, g in STATE["groups"].items():
        members_names = [
            STATE["participants"][sid]["name"]
            for sid in g["members"]
            if sid in STATE["participants"]
        ]
        groups_public[gid] = {
            "id": gid,
            "members": members_names,
            "size": len(g["members"]),
            "selected": g["selected"],
            "used": g["used"],
            "score": g["score"],
        }

    current_scenario_text = None
    if 0 <= STATE["current_scenario"] < len(STATE["scenarios"]):
        current_scenario_text = STATE["scenarios"][STATE["current_scenario"]]

    lobby_names = [p["name"] for p in STATE["participants"].values()]

    return {
        "phase": STATE["phase"],
        "mode": STATE["mode"],
        "num_strengths": STATE["num_strengths"],
        "num_scenarios": STATE["num_scenarios"],
        "current_scenario": STATE["current_scenario"],
        "current_scenario_text": current_scenario_text,
        "total_participants": len(STATE["participants"]),
        "lobby_names": lobby_names,
        "groups": groups_public,
        "scenario_results": STATE["scenario_results"],
    }


def group_strength_tally(group_id):
    """Tally de votos de fortalezas en un grupo (fase de selección)."""
    votes = STATE["strength_votes"].get(group_id, {})
    counter = Counter()
    for sid, picks in votes.items():
        for pid in picks:
            counter[pid] += 1
    return counter


def group_scenario_tally(group_id):
    """Tally de votos del escenario actual para un grupo."""
    votes = STATE["scenario_votes"].get(group_id, {})
    counter = Counter()
    for sid, pick in votes.items():
        counter[pick] += 1
    return counter


def emit_full_update():
    """Envia el estado global a todos. Cada grupo también recibe su tally."""
    snapshot = public_state_snapshot()
    # Estado general para facilitador y todos los participantes
    socketio.emit("state_update", snapshot)

    # Tallies por grupo (para que cada grupo vea su votación en vivo)
    for gid in STATE["groups"].keys():
        if STATE["phase"] == "strength_selection":
            tally = group_strength_tally(gid)
        elif STATE["phase"] == "scenarios":
            tally = group_scenario_tally(gid)
        else:
            tally = Counter()
        socketio.emit(
            "group_tally",
            {"group_id": gid, "tally": dict(tally)},
            room=f"group_{gid}",
        )
        # También a facilitador (ve todos los grupos)
        socketio.emit(
            "group_tally",
            {"group_id": gid, "tally": dict(tally)},
            room="facilitator",
        )


def emit_personal(sid):
    """Envia info personal al participante (grupo asignado, sus votos)."""
    p = STATE["participants"].get(sid)
    if not p:
        return
    gid = p.get("group")
    personal = {
        "name": p["name"],
        "token": p["token"],
        "group_id": gid,
        "my_strength_votes": STATE["strength_votes"].get(gid, {}).get(sid, []) if gid else [],
        "my_scenario_vote": STATE["scenario_votes"].get(gid, {}).get(sid) if gid else None,
    }
    socketio.emit("personal_update", personal, room=sid)

# ---------------------------------------------------------------------------
# Rutas HTTP
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("home.html")


@app.route("/unirse", methods=["POST"])
def join():
    name = (request.form.get("name") or "").strip()
    if not name:
        return redirect(url_for("index"))
    # Guardar token/nombre en sesión
    token = session.get("token") or random_token()
    session["token"] = token
    session["name"] = name[:30]
    return redirect(url_for("participant_view"))


@app.route("/participante")
def participant_view():
    if not session.get("name"):
        return redirect(url_for("index"))
    return render_template(
        "participant.html",
        name=session["name"],
        token=session["token"],
        strengths=STRENGTHS,
    )


@app.route("/facilitador", methods=["GET", "POST"])
def facilitator_view():
    if request.method == "POST":
        pwd = request.form.get("password", "")
        if pwd == FACILITATOR_PASSWORD:
            session["facilitator"] = True
            return redirect(url_for("facilitator_view"))
        return render_template("facilitator_login.html", error="Contraseña incorrecta")

    if not session.get("facilitator"):
        return render_template("facilitator_login.html", error=None)

    return render_template(
        "facilitator.html",
        strengths=STRENGTHS,
        scenarios=SCENARIOS,
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/healthz")
def health():
    return jsonify({"ok": True, "participants": len(STATE["participants"])})

# ---------------------------------------------------------------------------
# Socket.IO - Participantes
# ---------------------------------------------------------------------------
@socketio.on("connect")
def on_connect():
    # Al conectar mandamos estado inicial
    emit("state_update", public_state_snapshot())


@socketio.on("participant_hello")
def on_participant_hello(data):
    """El participante se registra tras cargar la página."""
    name = (data or {}).get("name", "").strip()[:30]
    token = (data or {}).get("token") or random_token()
    if not name:
        return
    with state_lock:
        sid = request.sid
        # Reconexión: si ya teníamos este token, migramos datos
        old_sid = STATE["tokens"].get(token)
        if old_sid and old_sid != sid and old_sid in STATE["participants"]:
            old = STATE["participants"].pop(old_sid)
            gid = old.get("group")
            if gid and gid in STATE["groups"]:
                members = STATE["groups"][gid]["members"]
                if old_sid in members:
                    members[members.index(old_sid)] = sid
            # migrar votos
            if gid:
                sv = STATE["strength_votes"].get(gid, {})
                if old_sid in sv:
                    sv[sid] = sv.pop(old_sid)
                scv = STATE["scenario_votes"].get(gid, {})
                if old_sid in scv:
                    scv[sid] = scv.pop(old_sid)
            STATE["participants"][sid] = {
                "name": name,
                "group": old.get("group"),
                "token": token,
            }
        else:
            STATE["participants"][sid] = {"name": name, "group": None, "token": token}
        STATE["tokens"][token] = sid

        gid = STATE["participants"][sid].get("group")
        if gid:
            join_room(f"group_{gid}")

    emit_personal(request.sid)
    emit_full_update()


@socketio.on("disconnect")
def on_disconnect():
    sid = request.sid
    with state_lock:
        p = STATE["participants"].get(sid)
        if not p:
            return
        # NO borramos el token inmediatamente por si reconecta.
        # Pero sí removemos al participante de la lista visible si está en lobby.
        if STATE["phase"] == "lobby":
            STATE["participants"].pop(sid, None)
            STATE["tokens"].pop(p.get("token"), None)
    emit_full_update()


@socketio.on("vote_strength")
def on_vote_strength(data):
    """Participante vota/toggle una fortaleza durante la fase de selección."""
    strength_id = (data or {}).get("strength_id")
    if strength_id not in STRENGTHS_BY_ID:
        return
    sid = request.sid
    with state_lock:
        if STATE["phase"] != "strength_selection":
            return
        p = STATE["participants"].get(sid)
        if not p or not p.get("group"):
            return
        gid = p["group"]
        votes_by_group = STATE["strength_votes"].setdefault(gid, {})
        my_votes = votes_by_group.setdefault(sid, [])
        max_votes = STATE["num_strengths"]
        if strength_id in my_votes:
            my_votes.remove(strength_id)
        else:
            if len(my_votes) >= max_votes:
                # Reemplaza el primero (FIFO) para respetar límite
                my_votes.pop(0)
            my_votes.append(strength_id)
    emit_personal(sid)
    emit_full_update()


@socketio.on("vote_scenario")
def on_vote_scenario(data):
    """Participante vota qué fortaleza aplicar en el escenario actual."""
    strength_id = (data or {}).get("strength_id")
    sid = request.sid
    with state_lock:
        if STATE["phase"] != "scenarios":
            return
        p = STATE["participants"].get(sid)
        if not p or not p.get("group"):
            return
        gid = p["group"]
        group = STATE["groups"].get(gid)
        if not group:
            return
        if strength_id not in group["selected"]:
            return
        STATE["scenario_votes"].setdefault(gid, {})[sid] = strength_id
    emit_personal(sid)
    emit_full_update()

# ---------------------------------------------------------------------------
# Socket.IO - Facilitador
# ---------------------------------------------------------------------------
def _require_facilitator():
    return bool(session.get("facilitator"))


@socketio.on("facilitator_hello")
def on_facilitator_hello():
    if not _require_facilitator():
        emit("facilitator_denied")
        return
    join_room("facilitator")
    emit("state_update", public_state_snapshot())
    emit_full_update()


@socketio.on("start_game")
def on_start_game(data):
    if not _require_facilitator():
        return
    mode = (data or {}).get("mode")
    if mode not in ("corto", "largo"):
        return
    with state_lock:
        if STATE["phase"] != "lobby":
            return
        if not STATE["participants"]:
            return
        # Configurar modo
        if mode == "corto":
            STATE["mode"] = "corto"
            STATE["num_strengths"] = 4
            STATE["num_scenarios"] = 5
        else:
            STATE["mode"] = "largo"
            STATE["num_strengths"] = 6
            STATE["num_scenarios"] = 10
        # Seleccionar escenarios al azar
        STATE["scenarios"] = random.sample(SCENARIOS, STATE["num_scenarios"])
        # Asignar grupos
        sids = list(STATE["participants"].keys())
        STATE["groups"] = assign_groups(sids)
        for gid, g in STATE["groups"].items():
            for sid in g["members"]:
                if sid in STATE["participants"]:
                    STATE["participants"][sid]["group"] = gid
        # Limpiar votos
        STATE["strength_votes"] = {gid: {} for gid in STATE["groups"].keys()}
        STATE["scenario_votes"] = {}
        STATE["scenario_results"] = []
        STATE["current_scenario"] = -1
        STATE["phase"] = "strength_selection"

    # Unir cada participante a su room de grupo
    for gid, g in STATE["groups"].items():
        for sid in g["members"]:
            socketio.server.enter_room(sid, f"group_{gid}")

    # Notificar personal a cada uno
    for sid in list(STATE["participants"].keys()):
        emit_personal(sid)
    emit_full_update()


@socketio.on("lock_strengths")
def on_lock_strengths():
    """Facilitador confirma las fortalezas seleccionadas por cada grupo (top N votadas)."""
    if not _require_facilitator():
        return
    with state_lock:
        if STATE["phase"] != "strength_selection":
            return
        n = STATE["num_strengths"]
        for gid, group in STATE["groups"].items():
            tally = group_strength_tally(gid)
            # Top-N; si empate o faltan votos, rellenamos aleatoriamente
            top = [pid for pid, _ in tally.most_common(n)]
            if len(top) < n:
                remaining = [s["id"] for s in STRENGTHS if s["id"] not in top]
                random.shuffle(remaining)
                top.extend(remaining[: n - len(top)])
            group["selected"] = top
            group["used"] = []
            group["score"] = 0
        STATE["scenario_votes"] = {}
        STATE["scenario_results"] = []
        STATE["current_scenario"] = 0
        STATE["phase"] = "scenarios"
    for sid in list(STATE["participants"].keys()):
        emit_personal(sid)
    emit_full_update()


@socketio.on("next_scenario")
def on_next_scenario():
    """Cierra la votación del escenario actual, calcula puntos y avanza."""
    if not _require_facilitator():
        return
    with state_lock:
        if STATE["phase"] != "scenarios":
            return
        idx = STATE["current_scenario"]
        if idx < 0 or idx >= len(STATE["scenarios"]):
            return
        scenario_text = STATE["scenarios"][idx]
        picks = {}
        for gid, group in STATE["groups"].items():
            tally = group_scenario_tally(gid)
            if tally:
                # elegir la más votada; desempate aleatorio entre las top
                top_count = tally.most_common(1)[0][1]
                top_strengths = [s for s, c in tally.items() if c == top_count]
                chosen = random.choice(top_strengths)
            else:
                # si nadie votó, elegir una de las seleccionadas no usadas o cualquiera
                unused = [s for s in group["selected"] if s not in group["used"]]
                chosen = random.choice(unused) if unused else (
                    random.choice(group["selected"]) if group["selected"] else None
                )
            repeated = chosen in group["used"] if chosen else False
            points = 1 if repeated else 3
            if chosen and not repeated:
                group["used"].append(chosen)
            if chosen:
                group["score"] += points
            picks[gid] = {
                "strength": chosen,
                "points": points if chosen else 0,
                "repeated": repeated,
                "tally": dict(tally),
            }
        STATE["scenario_results"].append({"scenario": scenario_text, "picks": picks})
        STATE["scenario_votes"] = {}
        STATE["current_scenario"] += 1
        if STATE["current_scenario"] >= len(STATE["scenarios"]):
            STATE["phase"] = "results"
    for sid in list(STATE["participants"].keys()):
        emit_personal(sid)
    emit_full_update()


@socketio.on("reset_game")
def on_reset_game():
    if not _require_facilitator():
        return
    with state_lock:
        keep_participants = {
            sid: {"name": p["name"], "group": None, "token": p["token"]}
            for sid, p in STATE["participants"].items()
        }
        keep_tokens = dict(STATE["tokens"])
        new_state = initial_state()
        new_state["participants"] = keep_participants
        new_state["tokens"] = keep_tokens
        STATE.clear()
        STATE.update(new_state)
    for sid in list(STATE["participants"].keys()):
        emit_personal(sid)
    emit_full_update()


@socketio.on("kick_all")
def on_kick_all():
    """Reset total incluyendo participantes."""
    if not _require_facilitator():
        return
    with state_lock:
        STATE.clear()
        STATE.update(initial_state())
    socketio.emit("state_update", public_state_snapshot())
    socketio.emit("force_reload")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 3000))
    socketio.run(app, host="0.0.0.0", port=port, debug=False, allow_unsafe_werkzeug=True)
