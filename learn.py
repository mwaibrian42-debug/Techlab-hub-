"""Learning area: languages, lessons, tracked progress, project ideas, tools, saved projects and an AI-powered IDE.
Code runs in the learner's own browser (Web Worker / sandboxed preview), never on the server."""
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request

from markupsafe import Markup, escape

import learn_content as content

AI_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")   # cheaper; set ANTHROPIC_MODEL=claude-sonnet-5-5 for stronger answers
AI_LIMIT_PER_HOUR = 40
AI_MODELS = {"claude-haiku-5-5": "Claude Haiku 5.5 (fastest, cheapest)", "claude-sonnet-5-5": "Claude Sonnet 5.5 (stronger answers, costs more)"}

def api_key():
    """The key pasted in Admin > Learning wins; the ANTHROPIC_API_KEY environment variable is the fallback."""
    return (get_setting("ai_key", "") or os.environ.get("ANTHROPIC_API_KEY", "")).strip()

def ai_model():
    return get_setting("ai_model", "") or AI_MODEL

def ai_limit():
    try:
        return max(1, int(get_setting("ai_limit", "") or AI_LIMIT_PER_HOUR))
    except ValueError:
        return AI_LIMIT_PER_HOUR

def mask(key):
    return (key[:7] + "\u2026" + key[-4:]) if len(key) > 14 else ""
SYSTEM = ("You are the friendly coding tutor inside Techlab Hub's learning area. The learner is a beginner, working in {lang}. "
          "Teach, do not just solve: explain simply in short paragraphs with small code snippets in code fences. "
          "When asked for a hint, nudge them and do not give the full answer. Keep every reply under 200 words and be encouraging. "
          "You cannot run code, so never claim to have run it.")

def ask_claude(system, user, detail=False):
    """Returns (text, error). detail=True (admin test only) shows the real reason an API call failed."""
    key = api_key()
    if not key:
        return None, "The AI helper is not set up yet. The site owner needs to add the API key in Admin > Learning."
    body = json.dumps({"model": ai_model(), "max_tokens": 700 if not detail else 40, "system": system,
                       "messages": [{"role": "user", "content": user}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            data = json.load(r)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
        return (text or None), (None if text else "The AI helper sent an empty answer. Try again.")
    except urllib.error.HTTPError as e:
        why = ""
        try:
            why = json.load(e).get("error", {}).get("message", "")
        except Exception:
            pass
        if detail:
            return None, "Claude answered with error %s. %s" % (e.code, why or "Check the key and your credit balance in the Claude Console.")
        if e.code == 401:
            return None, "The AI helper is not working right now. The site owner has been asked to check its key."
        return None, "The AI helper is busy right now. Try again in a moment." if e.code in (429, 529, 503) else "The AI helper could not answer (error %s)." % e.code
    except Exception:
        return None, "Could not reach the AI helper. Check the internet connection."

LEARN_SCHEMA = """
CREATE TABLE IF NOT EXISTS learn_progress(id INTEGER PRIMARY KEY, user_id INTEGER, lesson TEXT, code TEXT, done_at REAL, UNIQUE(user_id, lesson));
CREATE TABLE IF NOT EXISTS learn_projects(id INTEGER PRIMARY KEY, user_id INTEGER, lang TEXT, title TEXT, code TEXT, updated REAL);
CREATE TABLE IF NOT EXISTS learn_materials(id INTEGER PRIMARY KEY, lang TEXT, title TEXT, url TEXT, note TEXT, created REAL);
CREATE TABLE IF NOT EXISTS learn_ai(id INTEGER PRIMARY KEY, user_id INTEGER, ts REAL);
"""

def register(h):
    globals().update(h)
    con = sqlite3.connect(DB); con.executescript(LEARN_SCHEMA); con.commit(); con.close()
    LANGS = content.LANGS

    def lesson_of(lang, n):
        L = LANGS.get(lang) or abort(404)
        if not 1 <= n <= len(L["lessons"]):
            abort(404)
        return L, L["lessons"][n - 1]

    def learn_gate(f):
        """Learners, developers and the admin may learn. Anyone else gets a friendly redirect."""
        from functools import wraps
        @wraps(f)
        @login_required
        def w(*a, **k):
            if g.role not in ("learner", "developer", "admin"):
                flash("The learning area is for learner and developer accounts. Create a learner account to start.")
                return redirect(url_for("home"))
            return f(*a, **k)
        return w

    def progress(uid):
        done = {r["lesson"] for r in q("SELECT lesson FROM learn_progress WHERE user_id=?", (uid,))}
        out, total, got = {}, 0, 0
        for k, L in LANGS.items():
            ids = [l["id"] for l in L["lessons"]]
            n = sum(1 for i in ids if i in done)
            nxt = next((i + 1 for i, l in enumerate(L["lessons"]) if l["id"] not in done), None)
            out[k] = dict(done=n, total=len(ids), pct=round(100 * n / len(ids)), next=nxt)
            total += len(ids); got += n
        return done, out, round(100 * got / total)

    def open_to(uid, lang):
        """Highest lesson number a learner may open: the first one not completed yet (all open once everything is done)."""
        done = {r["lesson"] for r in q("SELECT lesson FROM learn_progress WHERE user_id=?", (uid,))}
        lessons = LANGS[lang]["lessons"]
        return next((i for i, l in enumerate(lessons, 1) if l["id"] not in done), len(lessons))

    def rich(text):
        """Lesson text: escape, then turn `code` into <code>."""
        return Markup(re.sub(r"`([^`]+)`", lambda m: "<code>%s</code>" % m.group(1), str(escape(text))))
    app.jinja_env.filters["rich"] = rich

    def materials(lang=None):
        base = [dict(lang=l, title=t, url=u, note=n, mine=False) for l, t, u, n in content.TOOLS]
        extra = [dict(lang=r["lang"], title=r["title"], url=r["url"], note=r["note"], mine=True, id=r["id"])
                 for r in q("SELECT * FROM learn_materials ORDER BY id")]
        rows = base + extra
        return [m for m in rows if lang is None or m["lang"] in (lang, "all")]

    # ---------- pages ----------
    @app.route("/learn")
    @learn_gate
    def learn():
        done, per, overall = progress(g.user["id"])
        mine = q("SELECT id, lang, title, updated FROM learn_projects WHERE user_id=? ORDER BY updated DESC LIMIT 12", (g.user["id"],))
        return render_template("learn.html", langs=LANGS, per=per, overall=overall, mine=mine, ai_ready=bool(api_key()))

    @app.route("/learn/ideas")
    @learn_gate
    def learn_ideas():
        return render_template("learn_ideas.html", langs=LANGS)

    @app.route("/learn/tools")
    @learn_gate
    def learn_tools():
        return render_template("learn_tools.html", langs=LANGS, tools=materials())

    @app.route("/learn/<lang>")
    @learn_gate
    def learn_lang(lang):
        L = LANGS.get(lang) or abort(404)
        done, per, _ = progress(g.user["id"])
        return render_template("learn_lang.html", lang=lang, L=L, done=done, p=per[lang], tools=materials(lang),
                               open_to=open_to(g.user["id"], lang) if g.role == "learner" else len(L["lessons"]),
                               locking=g.role == "learner")

    def ide_page(lang, **kw):
        L = LANGS[lang]
        cfg = dict(lang=lang, runs=L["runs"], csrf=session.get("csrf", ""), name=L["name"], **kw)
        return render_template("ide.html", L=L, lang=lang, cfg=cfg, **{k: v for k, v in kw.items() if k in ("lesson", "n", "title")})

    @app.route("/learn/<lang>/<int:n>")
    @learn_gate
    def learn_lesson(lang, n):
        L, les = lesson_of(lang, n)
        if g.role == "learner":      # learners work through the lessons in order
            ok_to = open_to(g.user["id"], lang)
            if n > ok_to:
                flash("Complete lesson %d first. Lessons unlock one at a time." % ok_to)
                return redirect(url_for("learn_lesson", lang=lang, n=ok_to))
        saved = q("SELECT code FROM learn_progress WHERE user_id=? AND lesson=?", (g.user["id"], les["id"]), one=True)
        return ide_page(lang, mode="lesson", lesson=les, n=n, total=len(L["lessons"]), id=les["id"],
                        starter=(saved["code"] if saved and saved["code"] else les["starter"]), reset=les["starter"],
                        expect=les["expect"], has=les["has"], task=les["task"], done=bool(saved))

    @app.route("/learn/ide/<lang>")
    @learn_gate
    def learn_ide(lang):
        if lang not in LANGS:
            abort(404)
        starter, title, pid = "", "My project", None
        if request.args.get("project", type=int):
            r = q("SELECT * FROM learn_projects WHERE id=? AND user_id=?", (request.args.get("project", type=int), g.user["id"]), one=True) or abort(404)
            starter, title, pid = r["code"], r["title"], r["id"]
        elif request.args.get("idea", type=int) is not None:
            ideas = LANGS[lang]["ideas"]
            i = request.args.get("idea", type=int)
            if not 0 <= i < len(ideas):
                abort(404)
            starter, title = ideas[i]["code"], ideas[i]["title"]
        else:
            starter = {"py": "print('Hello from my own project!')\n", "js": "console.log('Hello from my own project!');\n",
                       "web": "<h1>My page</h1>\n<p>Start building here.</p>\n"}[LANGS[lang]["runs"]]
        return ide_page(lang, mode="free", title=title, project_id=pid, starter=starter, reset=starter)

    # ---------- progress, saving, AI ----------
    @app.route("/api/learn/progress", methods=["POST"])
    @learn_gate
    def api_progress():
        d = request.get_json(silent=True) or {}
        lang, _, n = str(d.get("lesson", "")).partition("-")
        if lang not in LANGS or not n.isdigit():
            abort(400)
        L, les = lesson_of(lang, int(n))
        if g.role == "learner" and int(n) > open_to(g.user["id"], lang):   # cannot skip ahead by calling the API directly
            return jsonify(ok=False, locked=True), 403
        code, output = str(d.get("code", ""))[:20000], str(d.get("output", "")).strip()
        if les["expect"] is not None:        # programs: the output must match (reported by the browser that ran it)
            ok = output == les["expect"]
        else:                                # web pages: checked here against the submitted code
            ok = all(re.search(p, code, re.I | re.S) for p in les["has"])
        if not ok:
            return jsonify(ok=False)
        run("INSERT INTO learn_progress(user_id,lesson,code,done_at) VALUES(?,?,?,?) ON CONFLICT(user_id,lesson) DO UPDATE SET code=excluded.code, done_at=excluded.done_at",
            (g.user["id"], les["id"], code, time.time()))
        _, per, overall = progress(g.user["id"])
        return jsonify(ok=True, lang=per[lang], overall=overall)

    @app.route("/api/learn/save", methods=["POST"])
    @learn_gate
    def api_save():
        d = request.get_json(silent=True) or {}
        lang = d.get("lang")
        if lang not in LANGS:
            abort(400)
        title, code, pid = (str(d.get("title") or "My project").strip()[:60] or "My project"), str(d.get("code", ""))[:50000], d.get("id")
        if pid and q("SELECT 1 FROM learn_projects WHERE id=? AND user_id=?", (pid, g.user["id"]), one=True):
            run("UPDATE learn_projects SET title=?, code=?, updated=? WHERE id=?", (title, code, time.time(), pid))
        else:
            if count("SELECT COUNT(*) FROM learn_projects WHERE user_id=%d" % g.user["id"]) >= 50:
                return jsonify(ok=False, error="You have 50 saved projects. Delete one first."), 400
            cur = db().execute("INSERT INTO learn_projects(user_id,lang,title,code,updated) VALUES(?,?,?,?,?)", (g.user["id"], lang, title, code, time.time()))
            db().commit(); pid = cur.lastrowid
        return jsonify(ok=True, id=pid)

    @app.route("/learn/project/<int:pid>/delete", methods=["POST"])
    @learn_gate
    def learn_project_delete(pid):
        run("DELETE FROM learn_projects WHERE id=? AND user_id=?", (pid, g.user["id"]))
        flash("Project deleted.")
        return redirect(url_for("learn"))

    @app.route("/api/learn/ai", methods=["POST"])
    @learn_gate
    def api_ai():
        d = request.get_json(silent=True) or {}
        lang = d.get("lang") if d.get("lang") in LANGS else "python"
        name = LANGS[lang]["name"]
        act, code, out = d.get("action", "chat"), str(d.get("code", ""))[:6000], str(d.get("output", ""))[:2000]
        task, ask = str(d.get("task", ""))[:500], str(d.get("question", "")).strip()[:500]
        block = "Here is my %s code:\n```\n%s\n```" % (name, code)
        prompts = {
            "explain": "Explain this code step by step for a beginner.\n\n" + block,
            "fix": "My code is not working. Find the problem, explain it simply and show the fix.\n\n%s\n\nWhat it printed or the error:\n```\n%s\n```" % (block, out or "(nothing yet)"),
            "hint": "My task: %s\nGive me a hint, not the full solution.\n\n%s" % (task or "(free project)", block),
            "next": "What is a good next small step or challenge to improve this?\n\n" + block,
            "idea": "Suggest ONE beginner-friendly %s project idea I can build in about 20 minutes. Give a title, what it does and 3 short steps." % name,
            "chat": "%s\n\n%s" % (ask, block),
        }
        if act not in prompts or (act == "chat" and not ask):
            return jsonify(ok=False, error="Type a question first."), 400
        if not g.user["is_admin"] and count("SELECT COUNT(*) FROM learn_ai WHERE user_id=%d AND ts>%f" % (g.user["id"], time.time() - 3600)) >= ai_limit():
            return jsonify(ok=False, error="You have used your AI help for this hour. Keep coding and ask again soon."), 429
        run("INSERT INTO learn_ai(user_id,ts) VALUES(?,?)", (g.user["id"], time.time()))
        text, err = ask_claude(SYSTEM.format(lang=name), prompts[act])
        return jsonify(ok=bool(text), text=text, error=err), (200 if text else 503)

    # ---------- admin: Learning tab ----------
    def admin_learning(f, act):
        if act == "add":
            lang = f.get("lang") if f.get("lang") in list(LANGS) + ["all"] else "all"
            url = clean_url(f.get("url"))
            if f.get("title", "").strip() and url:
                run("INSERT INTO learn_materials(lang,title,url,note,created) VALUES(?,?,?,?,?)", (lang, f["title"].strip()[:80], url, f.get("note", "").strip()[:200], time.time()))
                flash("Material added.")
            else:
                flash("Add a title and a valid web address.")
        elif act == "delete":
            run("DELETE FROM learn_materials WHERE id=?", (f.get("id"),)); flash("Material removed.")
        elif act == "ai_save":
            key = f.get("ai_key", "").strip()
            if key:
                if not re.fullmatch(r"sk-ant-[A-Za-z0-9_\-]{20,}", key):
                    flash("That does not look like a Claude API key. It starts with sk-ant- and has no spaces. Copy it again from the Console.")
                    return True
                set_setting("ai_key", key)
            if f.get("ai_model") in AI_MODELS:
                set_setting("ai_model", f["ai_model"])
            try:
                set_setting("ai_limit", str(min(500, max(1, int(f.get("ai_limit") or AI_LIMIT_PER_HOUR)))))
            except ValueError:
                pass
            flash("AI settings saved. " + ("The AI tutor is on now." if api_key() else "Paste a key to switch the tutor on."))
        elif act == "ai_test":
            text, err = ask_claude("Reply with the single word OK.", "Say OK.", detail=True)
            flash("Connected. Claude answered: %s" % text[:40] if text else "Not connected. %s" % err)
        elif act == "ai_remove":
            run("DELETE FROM settings WHERE key='ai_key'")
            flash("Saved key removed." + (" The environment variable key is still being used." if os.environ.get("ANTHROPIC_API_KEY") else " The AI tutor is off."))
        else:
            return False
        return True
    ADMIN_POST.setdefault("learning", []).append(admin_learning)

    def learning_data():
        stats = []
        for k, L in LANGS.items():
            ids = [l["id"] for l in L["lessons"]]
            stats.append(dict(name=L["name"], lessons=len(ids), done=count("SELECT COUNT(*) FROM learn_progress WHERE lesson IN (%s)" % ",".join("'%s'" % i for i in ids))))
        return dict(lstats=stats, ai_ready=bool(api_key()), ai_model=ai_model(), ai_limit=ai_limit(), ai_models=AI_MODELS,
                    ai_mask=mask(api_key()), ai_saved=bool(get_setting("ai_key", "")), ai_env=bool(os.environ.get("ANTHROPIC_API_KEY")),
                    learners=count("SELECT COUNT(*) FROM users WHERE role='learner'"), mats=q("SELECT * FROM learn_materials ORDER BY id DESC"),
                    saved=count("SELECT COUNT(*) FROM learn_projects"), ai_calls=count("SELECT COUNT(*) FROM learn_ai WHERE ts>%f" % (time.time() - 86400)),
                    lang_names={**{k: v["name"] for k, v in LANGS.items()}, "all": "All languages"})
    ADMIN_DATA["learning"] = learning_data
