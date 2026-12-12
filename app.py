"""Planning multi-projets (Gantt) - Flask. Lancer : python app.py -> http://127.0.0.1:5000"""
import json, os, uuid
from datetime import date, timedelta
from flask import Flask, jsonify, request, send_file, send_from_directory

from pdf_export import build_pdf

app = Flask(__name__, static_folder="static")
DB = os.environ.get("DATA_FILE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
nid = lambda: uuid.uuid4().hex[:8]
num = lambda v: max(0, int(v or 0))


def mk(name, color, start, items):
    ids, ts = {}, []
    for k, n, d, deps in items:
        ids[k] = nid()
        ts.append(dict(id=ids[k], name=n, note="", duration=d, deps=[ids[x] for x in deps], done=False, progress=0))
    return dict(id=nid(), name=name, color=color, start=start.isoformat(), tasks=ts)


def demo():
    t = date.today()
    a = mk("Site web", "#2563eb", t, [("c", "Cadrage", 3, []), ("d", "Design", 5, ["c"]), ("v", "Développement", 8, ["c"]),
                                      ("i", "Intégration", 3, ["d", "v"]), ("m", "Mise en ligne", 0, ["i"])])
    a["tasks"][0]["note"] = "Réunion de lancement avec le client, validation du périmètre."
    a["tasks"][0].update(done=True, progress=100)
    a["tasks"][2]["progress"] = 40
    b = mk("Événement", "#f59e0b", t + timedelta(days=7), [("l", "Choix du lieu", 4, []), ("t", "Traiteur", 3, ["l"]),
                                                          ("c", "Communication", 6, ["l"]), ("j", "Jour J", 1, ["t", "c"])])
    return dict(workdays=True, projects=[a, b])


def load():
    if os.path.exists(DB):
        with open(DB, encoding="utf-8") as f:
            d = json.load(f)
        if "projects" in d:
            return d
    d = demo()
    save(d)
    return d


def save(d):
    with open(DB, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def nxt(d):
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d


def schedule(p, wd):
    ts = {t["id"]: t for t in p["tasks"]}
    base = date.fromisoformat(p["start"])
    base = nxt(base) if wd else base
    mon = base - timedelta(days=base.weekday())

    def u2d(u):
        if not wd:
            return base + timedelta(days=u)
        w, r = divmod(u + base.weekday(), 5)
        return mon + timedelta(weeks=w, days=r)

    memo, busy = {}, set()

    def start(i):
        if i in memo:
            return memo[i]
        if i in busy:
            raise ValueError("Dépendance circulaire.")
        busy.add(i)
        deps = ts[i]["deps"]
        for d in deps:
            if d not in ts:
                raise ValueError("Dépendance inconnue.")
        memo[i] = max((start(d) + ts[d]["duration"] for d in deps), default=0)
        busy.discard(i)
        return memo[i]

    out = []
    for t in p["tasks"]:
        s = start(t["id"])
        out.append({"done": False, "progress": 0, **t, "start": u2d(s).isoformat(), "end": u2d(max(s + t["duration"] - 1, s)).isoformat()})
    return out


def status(t, b):
    """Case « terminé » et avancement en % : 100 % <=> terminé."""
    if "progress" in b:
        t["progress"] = min(100, num(b["progress"]))
        t["done"] = t["progress"] >= 100
    if "done" in b:
        t["done"] = bool(b["done"])
        if t["done"]:
            t["progress"] = 100
        elif t.get("progress", 0) >= 100:
            t["progress"] = 0


def view(d):
    return jsonify(workdays=d["workdays"], projects=[{**p, "tasks": schedule(p, d["workdays"])} for p in d["projects"]])


def commit(d):
    try:
        for p in d["projects"]:
            schedule(p, d["workdays"])
    except ValueError as e:
        return jsonify(error=str(e)), 400
    save(d)
    return view(d)


def proj(d, pid):
    return next(p for p in d["projects"] if p["id"] == pid)


def find(d, tid):
    for p in d["projects"]:
        for t in p["tasks"]:
            if t["id"] == tid:
                return p, t


@app.get("/api/export.pdf")
def export_pdf():
    """Export PDF d'un ou plusieurs projets : /api/export.pdf?ids=id1,id2 (tous si ids absent)."""
    d = load()
    ids = {i for i in request.args.get("ids", "").split(",") if i} or {p["id"] for p in d["projects"]}
    data = [{**p, "tasks": schedule(p, d["workdays"])} for p in d["projects"] if p["id"] in ids]
    if not data:
        return jsonify(error="Aucun projet à exporter."), 400
    return send_file(build_pdf(data), mimetype="application/pdf", as_attachment=True, download_name="planning.pdf")


@app.get("/")
def index():
    return send_from_directory("static", "index.html")


@app.get("/api/data")
def get_data():
    return view(load())


@app.put("/api/config")
def config():
    d = load()
    d["workdays"] = bool(request.json.get("workdays"))
    return commit(d)


@app.post("/api/projects")
def add_project():
    d, b = load(), request.json
    d["projects"].append(dict(id=nid(), name=b.get("name") or "Nouveau projet", color=b.get("color") or "#10b981",
                              start=b.get("start") or date.today().isoformat(), tasks=[]))
    return commit(d)


@app.patch("/api/projects/<pid>")
def edit_project(pid):
    d, b = load(), request.json
    p = proj(d, pid)
    for k in ("name", "color", "start"):
        if b.get(k):
            p[k] = b[k]
    return commit(d)


@app.delete("/api/projects/<pid>")
def del_project(pid):
    d = load()
    d["projects"] = [p for p in d["projects"] if p["id"] != pid]
    return commit(d)


@app.post("/api/projects/<pid>/tasks")
def add_task(pid):
    """mode : after (insérer entre ref et ses suivants) | before | branch (suite parallèle) | parallel (même départ)."""
    d, b = load(), request.json
    p = proj(d, pid)
    t = dict(id=nid(), name=b.get("name") or "Nouveau bloc", note=b.get("note", ""),
             duration=num(b.get("duration", 3)), deps=list(b.get("deps", [])), done=False, progress=0)
    status(t, b)
    L, ref, mode = p["tasks"], b.get("ref"), b.get("mode")
    if ref:
        i = next(k for k, x in enumerate(L) if x["id"] == ref)
        r = L[i]
        if mode == "after":
            t["deps"] = [ref]
            for x in L:
                x["deps"] = [t["id"] if y == ref else y for y in x["deps"]]
        elif mode == "before":
            t["deps"], r["deps"] = list(r["deps"]), [t["id"]]
        elif mode == "parallel":
            t["deps"] = list(r["deps"])
        else:  # branch
            t["deps"] = [ref]
        L.insert(i if mode == "before" else i + 1, t)
    else:
        L.append(t)
    return commit(d)


@app.patch("/api/tasks/<tid>")
def edit_task(tid):
    d, b = load(), request.json
    _, t = find(d, tid)
    t["name"] = b.get("name") or t["name"]
    t["note"] = b.get("note", t["note"])
    t["duration"] = num(b.get("duration", t["duration"]))
    t["deps"] = list(dict.fromkeys(b.get("deps", t["deps"])))
    status(t, b)
    return commit(d)


@app.delete("/api/tasks/<tid>")
def del_task(tid):
    d = load()
    p, t = find(d, tid)
    p["tasks"] = [x for x in p["tasks"] if x["id"] != tid]
    for x in p["tasks"]:  # les suivants se rattachent aux précédents
        if tid in x["deps"]:
            x["deps"] = list(dict.fromkeys([y for y in x["deps"] if y != tid] + t["deps"]))
    return commit(d)


@app.post("/api/reset")
def reset():
    d = demo()
    save(d)
    return view(d)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
