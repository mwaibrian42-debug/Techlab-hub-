"""Developer community: profiles, task boards, reactions and comments, live updates (SSE), event extras and reminders."""
import sqlite3
import threading
import time
from collections import Counter
from urllib.parse import quote

EMOJIS = ["\U0001F44D", "\U0001F525", "\U0001F4A1"]   # thumbs up, fire, light bulb


def register(h):
    globals().update(h)

    # ================= profiles =================
    def clean_skills(raw):
        out = []
        for part in re.split(r"[,\n;]", raw or ""):
            part = part.strip()[:30]
            if part and part.lower() not in [o.lower() for o in out]:
                out.append(part)
        return ", ".join(out[:12])

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if g.user["is_admin"]:
            return redirect(url_for("admin", tab="account"))
        f = request.form
        if request.method == "POST":
            if f.get("action") == "password":
                if not check_password_hash(g.user["password_hash"], f.get("current", "")):
                    flash("Current password is wrong.")
                elif len(f.get("password", "")) < 6:
                    flash("New password must be at least 6 characters.")
                elif f.get("password") != f.get("again"):
                    flash("The two new passwords do not match.")
                else:
                    run("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(f["password"]), g.user["id"]))
                    flash("Password changed.")
            else:
                run("UPDATE users SET bio=?, skills=?, github=?, website=? WHERE id=?",
                    (f.get("bio", "").strip()[:600], clean_skills(f.get("skills")), clean_url(f.get("github")), clean_url(f.get("website")), g.user["id"]))
                flash("Profile saved.")
            return redirect(url_for("profile"))
        return render_template("profile_edit.html")

    def joined_projects(uid):
        return q("SELECT p.id, p.title, x.role FROM participants x JOIN projects p ON p.id=x.project_id WHERE x.user_id=? AND x.status='approved' ORDER BY x.id DESC", (uid,))

    @app.route("/u/<username>")
    @login_required
    def user_profile(username):
        u = q("SELECT * FROM users WHERE lower(username)=lower(?) AND is_admin=0", (username,), one=True) or abort(404)
        if u["role"] not in ("developer", "learner") and u["id"] != g.user["id"] and not g.user["is_admin"]:
            abort(404)
        stats = dict(posts=count(f"SELECT COUNT(*) FROM group_posts WHERE user_id={int(u['id'])}"),
                     events=count(f"SELECT COUNT(*) FROM event_rsvps WHERE user_id={int(u['id'])}"))
        return render_template("profile.html", u=u, projects=joined_projects(u["id"]), stats=stats,
                               skills=[s.strip() for s in (u["skills"] or "").split(",") if s.strip()])

    @app.route("/developers")
    @role_required("developer")
    def developers():
        rows = q("SELECT id, username, bio, skills FROM users WHERE is_admin=0 AND role='developer' ORDER BY lower(username)")
        want = request.args.get("skill", "").strip().lower()
        allsk = Counter(s.strip() for r in rows for s in (r["skills"] or "").split(",") if s.strip())
        if want:
            rows = [r for r in rows if want in [s.strip().lower() for s in (r["skills"] or "").split(",")]]
        projects = {r["id"]: count(f"SELECT COUNT(*) FROM participants WHERE user_id={int(r['id'])} AND status='approved'") for r in rows}
        return render_template("developers.html", devs=rows, skills=allsk.most_common(20), want=want, projects=projects)

    # ================= task board =================
    def board_access(pid):
        p = q("SELECT * FROM projects WHERE id=?", (pid,), one=True) or abort(404)
        if g.role == "admin":
            return p
        if g.role in ("developer", "learner") and q("SELECT 1 FROM participants WHERE project_id=? AND user_id=? AND status='approved'", (pid, g.user["id"]), one=True):
            return p
        abort(403)

    @app.route("/projects/<int:pid>/board", methods=["GET", "POST"])
    @role_required("developer", "learner")
    def board(pid):
        p = board_access(pid)
        adm = bool(g.user["is_admin"])
        if request.method == "POST":
            f, act = request.form, request.form.get("action")
            t = q("SELECT * FROM tasks WHERE id=? AND project_id=?", (f.get("task_id"), pid), one=True) if f.get("task_id") else None
            if act == "add" and f.get("title", "").strip():
                assignee = f.get("assignee", type=int) if adm else None
                if assignee and not q("SELECT 1 FROM participants WHERE project_id=? AND user_id=? AND status='approved'", (pid, assignee), one=True):
                    assignee = None
                run("INSERT INTO tasks(project_id,title,description,assignee_id,created_by,due,created) VALUES(?,?,?,?,?,?,?)",
                    (pid, f["title"].strip()[:120], f.get("description", "").strip()[:600], assignee, g.user["id"], f.get("due", "").strip()[:30], time.time()))
                if assignee:
                    notify(assignee, f"New task on \"{p['title']}\": {f['title'].strip()[:120]}", "A task was assigned to you", f"/projects/{pid}/board")
                flash("Task added.")
            elif t and act == "move" and f.get("status") in TASK_STATUSES:
                run("UPDATE tasks SET status=? WHERE id=?", (f["status"], t["id"]))
            elif t and act == "take":
                run("UPDATE tasks SET assignee_id=? WHERE id=?", (g.user["id"], t["id"]))
            elif t and act == "release":
                run("UPDATE tasks SET assignee_id=NULL WHERE id=?", (t["id"],))
            elif t and act == "delete" and (adm or t["created_by"] == g.user["id"]):
                run("DELETE FROM tasks WHERE id=?", (t["id"],)); flash("Task deleted.")
            elif act == "sync" and adm:
                total = count(f"SELECT COUNT(*) FROM tasks WHERE project_id={int(pid)}")
                done = count(f"SELECT COUNT(*) FROM tasks WHERE project_id={int(pid)} AND status='done'")
                if total and p["status"] == "ongoing":
                    run("UPDATE projects SET progress=? WHERE id=?", (round(done * 100 / total), pid))
                    flash(f"Project progress set to {round(done * 100 / total)}% from the board.")
                else:
                    flash("Progress can be synced for incomplete projects that have tasks.")
            return redirect(url_for("board", pid=pid))
        tasks = q("""SELECT t.*, u.username assignee, c.username creator FROM tasks t LEFT JOIN users u ON u.id=t.assignee_id
                     LEFT JOIN users c ON c.id=t.created_by WHERE t.project_id=? ORDER BY t.id""", (pid,))
        cols = {s: [t for t in tasks if t["status"] == s] for s in TASK_STATUSES}
        members = q("SELECT u.id, u.username FROM participants x JOIN users u ON u.id=x.user_id WHERE x.project_id=? AND x.status='approved' ORDER BY u.username", (pid,))
        done = len(cols["done"])
        return render_template("board.html", p=p, cols=cols, members=members, total=len(tasks), done=done,
                               pct=round(done * 100 / len(tasks)) if tasks else 0, adm=adm)

    # ================= reactions and comments =================
    def post_access(pid):
        r = q("SELECT * FROM group_posts WHERE id=?", (pid,), one=True) or abort(404)
        if not is_member(r["group_id"]):
            abort(403)
        return r

    @app.route("/api/groups/<int:gid>/summary")
    @dev_or_mod
    def api_summary(gid):
        if not is_member(gid):
            abort(403)
        out = {}
        for r in q("""SELECT r.post_id, r.emoji, COUNT(*) n, MAX(r.user_id=?) mine FROM post_reactions r
                      JOIN group_posts p ON p.id=r.post_id WHERE p.group_id=? GROUP BY r.post_id, r.emoji""", (g.user["id"], gid)):
            d = out.setdefault(r["post_id"], {"r": {}, "mine": [], "c": 0})
            d["r"][r["emoji"]] = r["n"]
            if r["mine"]:
                d["mine"].append(r["emoji"])
        for r in q("SELECT c.post_id, COUNT(*) n FROM post_comments c JOIN group_posts p ON p.id=c.post_id WHERE p.group_id=? GROUP BY c.post_id", (gid,)):
            out.setdefault(r["post_id"], {"r": {}, "mine": [], "c": 0})["c"] = r["n"]
        return jsonify(out)

    @app.route("/api/posts/<int:pid>/react", methods=["POST"])
    @dev_or_mod
    def api_react(pid):
        post_access(pid)
        e = (request.get_json(silent=True) or {}).get("emoji")
        if e not in EMOJIS:
            abort(400)
        if q("SELECT 1 FROM post_reactions WHERE post_id=? AND user_id=? AND emoji=?", (pid, g.user["id"], e), one=True):
            run("DELETE FROM post_reactions WHERE post_id=? AND user_id=? AND emoji=?", (pid, g.user["id"], e))
        else:
            run("INSERT OR IGNORE INTO post_reactions(post_id,user_id,emoji) VALUES(?,?,?)", (pid, g.user["id"], e))
        return jsonify(ok=True)

    @app.route("/api/posts/<int:pid>/comments", methods=["GET", "POST"])
    @dev_or_mod
    def api_comments(pid):
        post = post_access(pid)
        if request.method == "POST":
            body = ((request.get_json(silent=True) or {}).get("body") or "").strip()[:800]
            if body:
                run("INSERT INTO post_comments(post_id,user_id,body,created) VALUES(?,?,?,?)", (pid, g.user["id"], body, time.time()))
                if post["user_id"] != g.user["id"]:
                    owner = q("SELECT role FROM users WHERE id=?", (post["user_id"],), one=True)
                    if owner:
                        msg_to(post["user_id"], f"{g.user['username'] if not g.user['is_admin'] else 'Techlab Hub'} replied to your post: {body[:120]}", True)
        rows = q("SELECT c.*, u.username, u.is_admin FROM post_comments c JOIN users u ON u.id=c.user_id WHERE c.post_id=? ORDER BY c.id", (pid,))
        return jsonify([dict(id=r["id"], body=r["body"], created=r["created"], name="Techlab Hub (admin)" if r["is_admin"] else r["username"],
                             can_del=bool(g.user["is_admin"] or g.user["is_mod"] or r["user_id"] == g.user["id"])) for r in rows])

    @app.route("/api/comments/<int:cid>/delete", methods=["POST"])
    @dev_or_mod
    def api_comment_delete(cid):
        c = q("SELECT * FROM post_comments WHERE id=?", (cid,), one=True) or abort(404)
        post_access(c["post_id"])
        if not g.user["is_admin"] and not g.user["is_mod"] and c["user_id"] != g.user["id"]:
            abort(403)
        run("DELETE FROM post_comments WHERE id=?", (cid,))
        return jsonify(ok=True)

    # ================= live updates (server-sent events) =================
    def scalar_tuple(sql_list, args_list):
        con = sqlite3.connect(DB)
        try:
            return tuple(con.execute(s, a).fetchone()[0] for s, a in zip(sql_list, args_list))
        finally:
            con.close()

    def sse(token_fn):
        def gen():
            yield "retry: 2000\n\n"
            last, beat, started = token_fn(), 0, time.time()
            while time.time() - started < 300:     # the browser reconnects by itself afterwards
                time.sleep(1)
                beat += 1
                tok = token_fn()
                if tok != last:
                    last = tok
                    yield "data: ping\n\n"
                elif beat % 15 == 0:
                    yield ": keep-alive\n\n"
        return Response(gen(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.route("/stream/chat/<int:uid>")
    @login_required
    def stream_chat(uid):
        if not g.user["is_admin"] and uid != g.user["id"]:
            abort(403)
        return sse(lambda: scalar_tuple(["SELECT COALESCE(MAX(id),0) FROM messages WHERE user_id=?"], [(uid,)]))

    @app.route("/stream/group/<int:gid>")
    @dev_or_mod
    def stream_group(gid):
        if not is_member(gid):
            abort(403)
        sqls = ["SELECT COALESCE(MAX(id),0) FROM group_posts WHERE group_id=?",
                "SELECT COUNT(*) FROM post_reactions r JOIN group_posts p ON p.id=r.post_id WHERE p.group_id=?",
                "SELECT COUNT(*) FROM post_comments c JOIN group_posts p ON p.id=c.post_id WHERE p.group_id=?",
                "SELECT COUNT(*) FROM group_posts WHERE group_id=?"]
        return sse(lambda: scalar_tuple(sqls, [(gid,)] * 4))

    # ================= event extras: calendar and reminders =================
    def utc(t):
        return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(t))

    def gcal(e):
        end = e["ends"] or e["starts"] + 7200
        return ("https://calendar.google.com/calendar/render?action=TEMPLATE&text=" + quote(e["title"]) + f"&dates={utc(e['starts'])}/{utc(end)}"
                + "&details=" + quote((e["description"] or "") + (f"\n{e['link']}" if e["link"] else "")) + "&location=" + quote(e["location"] or ""))
    app.jinja_env.filters["gcal"] = gcal

    @app.route("/events/<int:eid>.ics")
    @role_required("developer", "learner")
    def event_ics(eid):
        e = q("SELECT * FROM events WHERE id=?", (eid,), one=True) or abort(404)
        esc = lambda s: (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")
        body = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Techlab Hub//Events//EN", "BEGIN:VEVENT", f"UID:event-{e['id']}@techlabhub",
                            f"DTSTAMP:{utc(time.time())}", f"DTSTART:{utc(e['starts'])}", f"DTEND:{utc(e['ends'] or e['starts'] + 7200)}",
                            f"SUMMARY:{esc(e['title'])}", f"LOCATION:{esc(e['location'])}", f"DESCRIPTION:{esc(e['description'])}",
                            f"URL:{e['link'] or SITE_URL + '/events'}", "END:VEVENT", "END:VCALENDAR", ""])
        return Response(body, mimetype="text/calendar", headers={"Content-Disposition": f"attachment; filename=event-{eid}.ics"})

    def remind():
        now = time.time()
        for e in q("SELECT * FROM events WHERE starts>? AND starts<?", (now, now + 86400)):
            soon = e["starts"] - now <= 3600
            if soon and not e["rem1"]:
                cur = db().execute("UPDATE events SET rem1=1, rem24=1 WHERE id=? AND rem1=0", (e["id"],)); text = "starts in about an hour"
            elif not soon and not e["rem24"]:
                cur = db().execute("UPDATE events SET rem24=1 WHERE id=? AND rem24=0", (e["id"],)); text = "is happening within 24 hours"
            else:
                continue
            db().commit()
            if cur.rowcount:     # another worker may already have sent it
                for r in q("SELECT user_id FROM event_rsvps WHERE event_id=?", (e["id"],)):
                    notify(r["user_id"], f"Reminder: \"{e['title']}\" {text} ({time.strftime('%a %d %b, %H:%M', time.localtime(e['starts']))}).",
                           f"Reminder: {e['title']}", "/events")

    HOOKS["remind"] = remind
    _bg = {"on": False}
    _lock = threading.Lock()

    def loop():
        time.sleep(15)
        while True:
            try:
                with app.app_context():
                    remind()
            except Exception as ex:
                print("reminder error:", ex)
            time.sleep(60)

    @app.before_request
    def start_background():
        if _bg["on"] or os.environ.get("DISABLE_BG") == "1":
            return
        with _lock:
            if not _bg["on"]:
                _bg["on"] = True
                threading.Thread(target=loop, daemon=True).start()
