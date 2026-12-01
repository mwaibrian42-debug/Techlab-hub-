"""Growth and admin tools: analytics dashboard, CSV export, blog and case studies, SEO, Swahili, PWA, saved products, free downloads."""
import csv
import io
import re
import time
from markupsafe import Markup, escape

# ----- Swahili: public pages and the main buttons. English is used for anything not listed.
SW = {
    "Projects": "Miradi", "Events": "Matukio", "Groups": "Vikundi", "My orders": "Oda zangu", "Reviews": "Maoni",
    "Join us": "Jiunge nasi", "Contact": "Wasiliana", "Chat": "Mazungumzo", "Blog": "Blogu", "Admin": "Msimamizi",
    "Log in": "Ingia", "Log out": "Toka", "Create account": "Fungua akaunti", "Saved": "Vilivyohifadhiwa",
    "Terms and conditions": "Masharti na vigezo", "Install app": "Weka programu",
    "We build the software your business runs on.": "Tunajenga programu ambazo biashara yako inategemea.",
    "See our projects": "Tazama miradi yetu", "Chat with us": "Ongea nasi", "Browse projects": "Vinjari miradi",
    "What we build": "Tunachojenga", "How a project runs": "Jinsi mradi unavyoendeshwa", "From the blog": "Kutoka kwenye blogu",
    "Upcoming developer events": "Matukio yajayo ya wasanidi", "All events": "Matukio yote", "Read more": "Soma zaidi",
    "Brief": "Maelezo", "Build": "Ujenzi", "Ship": "Uzinduzi", "Automate": "Otomatiki",
    "You tell us the problem. We scope it.": "Unatuambia tatizo. Sisi tunalipima.",
    "We design and code it with you in the loop.": "Tunabuni na kuandika msimbo ukiwa nasi kila hatua.",
    "We deploy it and hand over the keys.": "Tunauzindua na kukukabidhi funguo.",
    "We remove the manual work that is left.": "Tunaondoa kazi za mikono zilizobaki.",
    "Complete": "Zilizokamilika", "Incomplete": "Zinazoendelea", "Free": "Bure", "Sold": "Zilizouzwa",
    "Search projects": "Tafuta miradi", "Search": "Tafuta", "All": "Zote", "Newest": "Mpya zaidi",
    "Buy": "Nunua", "Get quote": "Omba bei", "Get it free": "Pata bure", "Join this project": "Jiunge na mradi huu",
    "View project": "Tazama mradi", "Read reviews": "Soma maoni", "Price on request": "Bei kwa ombi",
    "Custom orders open": "Oda maalum zimefunguliwa", "Place a custom order": "Weka oda maalum", "Send order": "Tuma oda",
    "Pay with M-Pesa": "Lipa kwa M-Pesa", "Download": "Pakua", "Follow": "Fuatilia", "Following": "Unafuatilia",
    "Notify me": "Nijulishe", "What is new": "Kipya ni nini", "Versions": "Matoleo",
    "Username": "Jina la mtumiaji", "Email": "Barua pepe", "Password": "Nenosiri", "Forgot password?": "Umesahau nenosiri?",
    "Create your account": "Fungua akaunti yako", "Welcome back": "Karibu tena", "Developer": "Msanidi", "Client": "Mteja", "Visitor": "Mgeni",
    "Work with us": "Fanya kazi nasi", "Send a request": "Tuma ombi", "What people say": "Wateja wanasemaje",
}


def register(h):
    globals().update(h)

    # ================= language =================
    @app.before_request
    def pick_language():
        g.lang = session.get("lang", "en")

    def tr(s):
        return SW.get(s, s) if g.get("lang") == "sw" else s

    @app.context_processor
    def lang_ctx():
        return dict(_=tr, lang=g.get("lang", "en"))

    @app.route("/lang/<code>")
    def set_lang(code):
        if code in ("en", "sw"):
            session["lang"] = code
        ref = request.referrer or ""
        return redirect(ref if ref.startswith(request.host_url) else url_for("home"))

    # ================= analytics =================
    BOT = re.compile(r"bot|spider|crawl|slurp|preview|monitor|curl|python-requests", re.I)

    @app.after_request
    def track(resp):
        try:
            if (request.method == "GET" and resp.status_code == 200 and resp.mimetype == "text/html"
                    and not request.path.startswith(("/admin", "/api", "/stream", "/static", "/offline"))
                    and not (g.get("user") and g.user["is_admin"]) and not BOT.search(request.headers.get("User-Agent", ""))):
                day = time.strftime("%Y-%m-%d")
                fresh = session.get("seen") != day
                session["seen"] = day
                run("INSERT INTO visits_daily(day,views,uniq) VALUES(?,1,?) ON CONFLICT(day) DO UPDATE SET views=views+1, uniq=uniq+?",
                    (day, 1 if fresh else 0, 1 if fresh else 0))
                if request.endpoint == "project" and request.view_args:
                    run("INSERT INTO product_views(day,project_id,n) VALUES(?,?,1) ON CONFLICT(day,project_id) DO UPDATE SET n=n+1", (day, request.view_args["pid"]))
        except Exception as e:
            print("track error:", e)
        return resp

    def dashboard():
        now = time.time()
        days = [time.strftime("%Y-%m-%d", time.localtime(now - i * 86400)) for i in range(29, -1, -1)]
        got = {r["day"]: r for r in q("SELECT * FROM visits_daily WHERE day>=?", (days[0],))}
        daily = [(d[5:], got[d]["views"] if d in got else 0) for d in days]
        top = max([v for _, v in daily] + [1])
        since = now - 30 * 86400

        def monthly(sql):
            return {r["m"]: r["n"] for r in q(sql)}
        months = [time.strftime("%Y-%m", time.localtime(now - i * 30.4 * 86400)) for i in range(5, -1, -1)]
        months = list(dict.fromkeys(months))
        ord_m = monthly("SELECT strftime('%Y-%m', created, 'unixepoch', 'localtime') m, COUNT(*) n FROM orders GROUP BY m")
        rev_m = monthly("SELECT strftime('%Y-%m', paid_at, 'unixepoch', 'localtime') m, SUM(amount) n FROM payments WHERE status='paid' GROUP BY m")
        omax, rmax = max([ord_m.get(m, 0) for m in months] + [1]), max([rev_m.get(m, 0) for m in months] + [1])
        tops = q("""SELECT p.id, p.title, p.version,
                    (SELECT COALESCE(SUM(n),0) FROM product_views v WHERE v.project_id=p.id) views,
                    (SELECT COUNT(*) FROM demo_requests d WHERE d.project_id=p.id) demos,
                    (SELECT COUNT(*) FROM orders o WHERE o.project_id=p.id) orders,
                    (SELECT COUNT(*) FROM follows f WHERE f.project_id=p.id) follows,
                    (SELECT COALESCE(SUM(amount),0) FROM payments y WHERE y.project_id=p.id AND y.status='paid') paid
                    FROM projects p ORDER BY views DESC, orders DESC LIMIT 8""")
        s30 = q("SELECT COALESCE(SUM(views),0) v, COALESCE(SUM(uniq),0) u FROM visits_daily WHERE day>=?", (days[0],), one=True)
        return dict(
            views=s30["v"], uniq=s30["u"],
            orders30=count(f"SELECT COUNT(*) FROM orders WHERE created>{since}"),
            revenue30=count(f"SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid' AND paid_at>{since}"),
            revenue=count("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid'"),
            daily=[(d, v, round(v * 100 / top)) for d, v in daily],
            months=[(m, ord_m.get(m, 0), round(ord_m.get(m, 0) * 100 / omax), rev_m.get(m, 0), round(rev_m.get(m, 0) * 100 / rmax)) for m in months],
            tops=tops)
    HOOKS["dashboard"] = dashboard

    # ================= CSV export =================
    EXPORTS = {
        "orders": """SELECT o.id, u.username, u.email, p.title AS product, p.version, o.kind, o.title, o.details, o.budget, o.deadline,
                     o.phone, o.status, o.quote, datetime(o.created,'unixepoch') AS created FROM orders o
                     JOIN users u ON u.id=o.user_id JOIN projects p ON p.id=o.project_id ORDER BY o.id DESC""",
        "users": "SELECT id, username, email, role, is_mod, email_verified, bio, skills, github, website, datetime(terms_at,'unixepoch') AS accepted_terms FROM users WHERE is_admin=0",
        "payments": """SELECT y.id, u.username, y.kind, p.title AS product, y.order_id, y.milestone_id, y.amount, y.phone, y.method, y.status,
                       y.receipt, datetime(y.created,'unixepoch') AS created, datetime(y.paid_at,'unixepoch') AS paid FROM payments y
                       LEFT JOIN users u ON u.id=y.user_id LEFT JOIN projects p ON p.id=y.project_id ORDER BY y.id DESC""",
        "join": "SELECT * FROM applications ORDER BY id DESC",
        "demos": "SELECT d.*, u.username, p.title AS product FROM demo_requests d LEFT JOIN users u ON u.id=d.user_id LEFT JOIN projects p ON p.id=d.project_id ORDER BY d.id DESC",
        "participation": "SELECT x.*, u.username, p.title AS product FROM participants x LEFT JOIN users u ON u.id=x.user_id LEFT JOIN projects p ON p.id=x.project_id ORDER BY x.id DESC",
        "events": """SELECT e.id, e.title, e.kind, e.location, datetime(e.starts,'unixepoch','localtime') AS starts, e.capacity,
                     (SELECT COUNT(*) FROM event_rsvps r WHERE r.event_id=e.id) AS going FROM events e ORDER BY e.starts DESC""",
        "reviews": "SELECT r.*, u.username FROM reviews r LEFT JOIN users u ON u.id=r.user_id ORDER BY r.id DESC",
    }

    def csv_safe(v):
        v = "" if v is None else str(v)
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v     # stops spreadsheet formula injection

    @app.route("/admin/export/<name>.csv")
    @admin_required
    def export_csv(name):
        sql = EXPORTS.get(name) or abort(404)
        cur = db().execute(sql)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([c[0] for c in cur.description])
        for row in cur.fetchall():
            w.writerow([csv_safe(v) for v in row])
        return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=techlab-{name}-{time.strftime('%Y%m%d')}.csv"})

    def tools_data():
        return dict(exports=list(EXPORTS))
    ADMIN_DATA["tools"] = tools_data

    # ================= blog and case studies =================
    def slugify(t):
        s = re.sub(r"[^a-z0-9]+", "-", (t or "").lower()).strip("-")[:60]
        return s or "post"

    def render_body(text):
        def inline(s):
            s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
            return re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r'<a href="\2" target="_blank" rel="nofollow noopener">\1</a>', s)
        out = []
        for block in re.split(r"\n\s*\n", str(escape((text or "").replace("\r", ""))).strip()):
            lines = [l for l in block.split("\n") if l.strip()]
            if not lines:
                continue
            if lines[0].startswith("## "):
                out.append(f"<h2>{inline(lines[0][3:])}</h2>")
                lines = lines[1:]
            if lines and all(l.lstrip().startswith("- ") for l in lines):
                out.append("<ul>" + "".join(f"<li>{inline(l.lstrip()[2:])}</li>" for l in lines) + "</ul>")
            elif lines:
                out.append("<p>" + "<br>".join(inline(l) for l in lines) + "</p>")
        return Markup("".join(out))
    app.jinja_env.filters["body"] = render_body
    app.jinja_env.filters["day"] = lambda t: time.strftime("%d %b %Y", time.localtime(t or 0))

    @app.route("/blog")
    def blog():
        kind = request.args.get("kind") if request.args.get("kind") in ("blog", "case") else ""
        rows = q("SELECT * FROM articles WHERE published=1" + (" AND kind=?" if kind else "") + " ORDER BY created DESC", (kind,) if kind else ())
        return render_template("blog.html", rows=rows, kind=kind)

    @app.route("/blog/<slug>")
    def article(slug):
        a = q("SELECT * FROM articles WHERE slug=?", (slug,), one=True) or abort(404)
        if not a["published"] and not (g.user and g.user["is_admin"]):
            abort(404)
        more = q("SELECT slug,title,kind FROM articles WHERE published=1 AND id!=? ORDER BY created DESC LIMIT 3", (a["id"],))
        return render_template("article.html", a=a, more=more)

    def admin_blog(f, act):
        if act == "save":
            title = f.get("title", "").strip()[:140]
            if not title or not f.get("body", "").strip():
                flash("An article needs a title and some text.")
                return True
            kind = f.get("kind") if f.get("kind") in ("blog", "case") else "blog"
            pub = 1 if f.get("published") else 0
            aid = f.get("id")
            if aid:
                run("UPDATE articles SET title=?,kind=?,summary=?,body=?,published=? WHERE id=?", (title, kind, f.get("summary", "").strip()[:300], f["body"][:20000], pub, aid))
            else:
                slug, n = slugify(title), 2
                while q("SELECT 1 FROM articles WHERE slug=?", (slug,), one=True):
                    slug, n = f"{slugify(title)}-{n}", n + 1
                cur = db().execute("INSERT INTO articles(slug,title,kind,summary,body,published,created) VALUES(?,?,?,?,?,?,?)",
                                   (slug, title, kind, f.get("summary", "").strip()[:300], f["body"][:20000], pub, time.time()))
                db().commit(); aid = cur.lastrowid
            up = request.files.get("cover")
            if up and up.filename:
                name = save_image(up)
                if name:
                    old = q("SELECT cover FROM articles WHERE id=?", (aid,), one=True)
                    if old and old["cover"]:
                        remove_file(old["cover"])
                    run("UPDATE articles SET cover=? WHERE id=?", (name, aid))
                else:
                    flash("Cover not saved: use a JPG, PNG, GIF or WebP image.")
            flash("Article saved.")
        elif act == "delete":
            a = q("SELECT cover FROM articles WHERE id=?", (f.get("id"),), one=True)
            if a and a["cover"]:
                remove_file(a["cover"])
            run("DELETE FROM articles WHERE id=?", (f.get("id"),)); flash("Article deleted.")
        else:
            return False
        return True
    ADMIN_POST.setdefault("blog", []).append(admin_blog)

    def blog_data():
        return dict(articles=q("SELECT * FROM articles ORDER BY created DESC"),
                    art=q("SELECT * FROM articles WHERE id=?", (request.args.get("edit", 0),), one=True))
    ADMIN_DATA["blog"] = blog_data

    # ================= saved products (follow / notify me), free downloads =================
    @app.route("/projects/<int:pid>/follow", methods=["POST"])
    @login_required
    def follow(pid):
        q("SELECT 1 FROM projects WHERE id=?", (pid,), one=True) or abort(404)
        if g.user["is_admin"]:
            abort(403)
        if q("SELECT 1 FROM follows WHERE user_id=? AND project_id=?", (g.user["id"], pid), one=True):
            run("DELETE FROM follows WHERE user_id=? AND project_id=?", (g.user["id"], pid)); flash("Removed from your saved list.")
        else:
            run("INSERT OR IGNORE INTO follows(user_id,project_id,created) VALUES(?,?,?)", (g.user["id"], pid, time.time()))
            flash("Saved. We will tell you when it is available or when there is a new version.")
        return redirect(url_for("project", pid=pid))

    @app.route("/saved")
    @login_required
    def saved():
        rows = q(PROJ + " WHERE p.id IN (SELECT project_id FROM follows WHERE user_id=?) ORDER BY p.created DESC", (g.user["id"],))
        return render_template("saved.html", projects=rows)

    @app.route("/projects/<int:pid>/download")
    @login_required
    def download(pid):
        p = q("SELECT * FROM projects WHERE id=? AND status='free' AND download_file IS NOT NULL", (pid,), one=True) or abort(404)
        run("UPDATE projects SET downloads=COALESCE(downloads,0)+1 WHERE id=?", (pid,))
        return send_from_directory(DOWNLOADS, p["download_file"], as_attachment=True, download_name=p["download_name"] or p["download_file"])

    # ================= SEO =================
    @app.route("/sitemap.xml")
    def sitemap():
        urls = ["/", "/projects", "/ongoing", "/free", "/sold", "/reviews", "/join", "/contact", "/blog", "/terms"]
        urls += [f"/projects/{r['id']}" for r in q("SELECT id FROM projects")]
        urls += [f"/blog/{r['slug']}" for r in q("SELECT slug FROM articles WHERE published=1")]
        xml = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{SITE_URL}{u}</loc></url>" for u in urls) + "</urlset>"
        return Response(xml, mimetype="application/xml")

    @app.route("/robots.txt")
    def robots():
        return Response(f"User-agent: *\nDisallow: /admin\nDisallow: /api\nDisallow: /chat\nDisallow: /stream\nDisallow: /orders\nDisallow: /payments\nDisallow: /invoice\nSitemap: {SITE_URL}/sitemap.xml\n", mimetype="text/plain")

    # ================= installable app (PWA) =================
    @app.route("/manifest.webmanifest")
    def manifest():
        icons = [{"src": url_for("static", filename="icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
                 {"src": url_for("static", filename="icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
                 {"src": url_for("static", filename="icons/maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]
        return Response(json.dumps({"name": "Techlab Hub", "short_name": "Techlab", "description": "Apps, websites, software and AI built to order.",
                                    "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#000000",
                                    "theme_color": "#000000", "icons": icons}), mimetype="application/manifest+json")

    SW_JS = """const V='tlh-v1';
self.addEventListener('install',e=>{e.waitUntil(caches.open(V).then(c=>c.addAll(['/offline','/static/style.css'])).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{const r=e.request,u=new URL(r.url);
 if(r.method!=='GET'||u.origin!==location.origin)return;
 if(/^\\/(admin|api|stream|chat|payments|orders|invoice|login|logout|register|reset|forgot|profile)/.test(u.pathname))return;
 if(u.pathname.startsWith('/static/')){e.respondWith(caches.open(V).then(c=>c.match(r).then(m=>{const n=fetch(r).then(x=>{if(x.ok)c.put(r,x.clone());return x}).catch(()=>m);return m||n})));return}
 if(r.mode==='navigate'){e.respondWith(fetch(r).catch(()=>caches.match('/offline')))}});
"""

    @app.route("/sw.js")
    def service_worker():
        return Response(SW_JS, mimetype="application/javascript", headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

    @app.route("/offline")
    def offline():
        return render_template("error.html", code="Offline", title="You are offline",
                               text="Check your internet connection. Pages you opened before may still work. Try again when you are back online.")
