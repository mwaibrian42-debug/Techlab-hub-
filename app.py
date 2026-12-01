import csv, hashlib, hmac, io, json, os, re, secrets, smtplib, sqlite3, tempfile, threading, time, uuid, zipfile
from email.message import EmailMessage
from functools import wraps
from urllib.parse import quote
from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, jsonify, abort, send_from_directory, send_file, Response,
                   stream_with_context, after_this_request, make_response)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "techlab.db")
UPLOADS = os.path.join(BASE, "static", "uploads")
SOURCE = os.path.join(BASE, "private", "source")   # NOT public: only served through /projects/<id>/source
ORDERFILES = os.path.join(BASE, "private", "orders")      # client attachments, private
DOWNLOADS = os.path.join(BASE, "private", "downloads")    # free project downloads, served to logged-in users
for _d in (UPLOADS, SOURCE, ORDERFILES, DOWNLOADS):
    os.makedirs(_d, exist_ok=True)

app = Flask(__name__)
def load_secret():
    """SECRET_KEY from the environment, else a random key generated once and kept in private/secret.key."""
    k = os.environ.get("SECRET_KEY")
    if k:
        return k
    path = os.path.join(BASE, "private", "secret.key")
    if os.path.exists(path):
        return open(path).read().strip()
    k = secrets.token_hex(32)
    with open(path, "w") as fh:
        fh.write(k)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return k

app.secret_key = load_secret()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("HTTPS") == "1", PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30)
if os.environ.get("TRUST_PROXY") == "1":   # behind nginx / a hosting proxy: use the real client IP and https
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
SITE_URL = os.environ.get("SITE_URL", "http://127.0.0.1:5000").rstrip("/")
ADMIN_POST, ADMIN_DATA, HOOKS = {}, {}, {}   # extension points used by security.py, payments.py, community.py, growth.py
app.config["MAX_CONTENT_LENGTH"] = 120 * 1024 * 1024  # images + a source code archive

C = dict(whatsapp="254716178088", phone="0716178088", email="techlabhub@gmail.com", social="Techlab_hub",
         ig_dm="https://ig.me/m/Techlab_hub", tiktok="https://www.tiktok.com/@Techlab_hub")
USERNAME_RE = re.compile(r"^[A-Za-z0-9]{3,20}$")  # no special characters for normal users
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
IMG_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
SRC_EXT = {"zip", "tar", "gz", "tgz", "7z", "rar"}
MAX_IMGS = 10
ROLES = ["Developer", "Mobile developer", "Designer (UI/UX)", "AI / automation engineer", "Writer or content", "Other"]
APP_STATUSES = ("new", "reviewed", "accepted", "rejected")
DEMO_STATUSES = ("new", "scheduled", "done", "declined")

# Account types. Everybody who logs in must pick one of these three.
ROLE_CHOICES = [
    ("developer", "Developer", "Take part in projects, see who is on the team and view source code."),
    ("learner", "Learner", "Upcoming developer. Learn to code with lessons, an AI-powered code editor and project ideas, and take part in projects like a developer."),
    ("client", "Client", "Buy products, ask for demos, leave reviews and comments."),
    ("visitor", "Visitor", "Browse everything, leave reviews and comments."),
]
ROLE_LABEL = {k: l for k, l, _ in ROLE_CHOICES}

# Project types. "completed" = complete and for sale, "ongoing" = incomplete, open to join.
STATUS_LABEL = {"completed": "Complete, for sale", "free": "Free", "ongoing": "Incomplete, open to join", "sold": "Already sold"}
JOINABLE = ("ongoing", "free")      # developers can take part in these
DEMOABLE = ("completed", "free")    # clients can ask for a demo of these

SLOGANS = ["Limitless Innovations.", "Code today, automate tomorrow.", "From idea to launch, we build it all.",
           "Smart software for smarter business.", "Where AI meets everyday work.", "Build once. Automate forever."]

EVENT_KINDS = ["Meetup", "Workshop", "Hackathon", "Code review", "Webinar"]
GROUP_TOPICS = ["General", "Projects", "Ideas", "Help and questions"]
POST_KINDS = {"message": "Message", "project": "Project", "idea": "Idea"}
ORDER_KINDS = ["Website", "Mobile app", "Software", "AI / automation", "Other"]
ORDER_EXT = {"png", "jpg", "jpeg", "gif", "webp", "svg", "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "zip", "fig"}
VID_EXT = {"mp4", "webm", "ogg"}
DL_EXT = {"zip", "tar", "gz", "tgz", "7z", "rar", "apk", "pdf", "jar"}
TASK_STATUSES = ("todo", "doing", "done")
ORDER_STATUSES = ("new", "reviewing", "quoted", "accepted", "in-progress", "delivered", "declined")

TABS = [("projects", "Projects"), ("orders", "Orders"), ("participation", "Participation"), ("demos", "Demo requests"),
        ("events", "Events"), ("groups", "Chat groups"), ("learning", "Learning"), ("reviews", "Reviews"), ("join", "Join requests"),
        ("payments", "Payments"), ("blog", "Blog"), ("categories", "Categories"), ("users", "Users"), ("tools", "Tools"),
        ("partners", "Partners"), ("footer", "Footer & legal"), ("terms", "Terms"), ("account", "Account")]
EXTRA_TABS = ("payments", "blog", "tools", "learning", "partners", "footer")

DEFAULT_TERMS = """TERMS AND CONDITIONS

1. About these terms
By creating an account or using this website you agree to these terms. If you do not agree, please do not use the site.

2. Accounts and account types
You choose an account type when you register: Developer, Learner, Client or Visitor. Give true information and keep your password private. You are responsible for what happens under your account. We may change or suspend an account that is misused.

3. Products, quotations and payment
Prices shown are in Kenya shillings (KSh). A quotation or purchase is only confirmed once we agree the details and payment with you, normally on WhatsApp. Products marked as sold are no longer available.

4. Free projects
Free projects are provided as they are, without warranty. Any licence that comes with a free project must be followed.

5. Demos
Clients may ask for a demo of a product. A demo is for evaluation only and does not transfer any rights.

6. Developers, projects and source code
Developers may ask to join free and incomplete projects. Joining is approved by Techlab Hub. Source code shown to developers is confidential. You must not copy, publish, resell or share it outside the project without our written permission.

7. Reviews and comments
Be honest and respectful. Do not post abuse, hate, spam, advertising or other people's private information. We may remove any review or comment.

8. Intellectual property
Unless we agree otherwise in writing, Techlab Hub keeps the rights to everything it builds and publishes on this site.

9. Liability
We work hard to keep the site correct and available but cannot promise it will always be free of errors or interruptions.

10. Changes
We may update these terms. The date at the top of this page shows when they last changed. Continuing to use the site means you accept the current terms.

11. Contact
Questions about these terms: """ + C["email"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, email TEXT,
  password_hash TEXT, is_admin INTEGER DEFAULT 0, role TEXT DEFAULT 'visitor', terms_at REAL);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT UNIQUE, slug TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, title TEXT, summary TEXT, description TEXT,
  category_id INTEGER, image TEXT, link TEXT, created REAL, price INTEGER DEFAULT 0,
  status TEXT DEFAULT 'completed', progress INTEGER DEFAULT 100,
  source_file TEXT, source_name TEXT, repo TEXT, version TEXT DEFAULT '1.0', base_id INTEGER);
CREATE TABLE IF NOT EXISTS project_images(id INTEGER PRIMARY KEY, project_id INTEGER, filename TEXT, position INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, user_id INTEGER, from_admin INTEGER,
  body TEXT, created REAL, read INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS participants(id INTEGER PRIMARY KEY, project_id INTEGER, user_id INTEGER, role TEXT,
  message TEXT, status TEXT DEFAULT 'pending', created REAL, UNIQUE(project_id, user_id));
CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY, name TEXT, email TEXT, phone TEXT, role TEXT,
  skills TEXT, link TEXT, message TEXT, status TEXT DEFAULT 'new', created REAL);
CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, project_id INTEGER, user_id INTEGER,
  rating INTEGER DEFAULT 0, body TEXT, created REAL);
CREATE TABLE IF NOT EXISTS demo_requests(id INTEGER PRIMARY KEY, project_id INTEGER, user_id INTEGER,
  preferred TEXT, message TEXT, status TEXT DEFAULT 'new', created REAL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT, updated REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, kind TEXT DEFAULT 'Meetup', description TEXT,
  location TEXT, link TEXT, starts REAL, created REAL);
CREATE TABLE IF NOT EXISTS event_rsvps(id INTEGER PRIMARY KEY, event_id INTEGER, user_id INTEGER, created REAL, UNIQUE(event_id, user_id));
CREATE TABLE IF NOT EXISTS chat_groups(id INTEGER PRIMARY KEY, name TEXT, topic TEXT, description TEXT, created REAL);
CREATE TABLE IF NOT EXISTS group_members(id INTEGER PRIMARY KEY, group_id INTEGER, user_id INTEGER, created REAL, UNIQUE(group_id, user_id));
CREATE TABLE IF NOT EXISTS group_posts(id INTEGER PRIMARY KEY, group_id INTEGER, user_id INTEGER, kind TEXT DEFAULT 'message',
  body TEXT, link TEXT, created REAL);
CREATE TABLE IF NOT EXISTS rate_log(id INTEGER PRIMARY KEY, bucket TEXT, ident TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS rate_idx ON rate_log(bucket, ident, ts);
CREATE TABLE IF NOT EXISTS tokens(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, hash TEXT, expires REAL, used INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, project_id INTEGER, order_id INTEGER,
  milestone_id INTEGER, amount INTEGER, phone TEXT, method TEXT DEFAULT 'mpesa', status TEXT DEFAULT 'pending',
  checkout_id TEXT, receipt TEXT, note TEXT, created REAL, paid_at REAL);
CREATE TABLE IF NOT EXISTS milestones(id INTEGER PRIMARY KEY, order_id INTEGER, title TEXT, amount INTEGER DEFAULT 0, due TEXT,
  status TEXT DEFAULT 'due', paid_at REAL, position INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS order_files(id INTEGER PRIMARY KEY, order_id INTEGER, user_id INTEGER, filename TEXT, name TEXT, size INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, project_id INTEGER, title TEXT, description TEXT, status TEXT DEFAULT 'todo',
  assignee_id INTEGER, created_by INTEGER, due TEXT, created REAL);
CREATE TABLE IF NOT EXISTS post_comments(id INTEGER PRIMARY KEY, post_id INTEGER, user_id INTEGER, body TEXT, created REAL);
CREATE TABLE IF NOT EXISTS post_reactions(id INTEGER PRIMARY KEY, post_id INTEGER, user_id INTEGER, emoji TEXT, UNIQUE(post_id, user_id, emoji));
CREATE TABLE IF NOT EXISTS follows(id INTEGER PRIMARY KEY, user_id INTEGER, project_id INTEGER, created REAL, UNIQUE(user_id, project_id));
CREATE TABLE IF NOT EXISTS visits_daily(day TEXT PRIMARY KEY, views INTEGER DEFAULT 0, uniq INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS product_views(day TEXT, project_id INTEGER, n INTEGER DEFAULT 0, PRIMARY KEY(day, project_id));
CREATE TABLE IF NOT EXISTS articles(id INTEGER PRIMARY KEY, slug TEXT UNIQUE, title TEXT, kind TEXT DEFAULT 'blog', summary TEXT,
  body TEXT, cover TEXT, published INTEGER DEFAULT 1, created REAL);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, project_id INTEGER, user_id INTEGER, kind TEXT, title TEXT,
  details TEXT, budget TEXT, deadline TEXT, quote INTEGER DEFAULT 0, status TEXT DEFAULT 'new', created REAL);
"""

# every project query shares this: category name, photo count, approved team size, rating
PROJ = """SELECT p.*, c.name cat,
  (SELECT COUNT(*) FROM project_images i WHERE i.project_id=p.id) nimgs,
  (SELECT COUNT(*) FROM participants x WHERE x.project_id=p.id AND x.status='approved') team,
  (SELECT ROUND(AVG(r.rating),1) FROM reviews r WHERE r.project_id=p.id AND r.rating>0) avg,
  (SELECT COUNT(*) FROM reviews r WHERE r.project_id=p.id) nrev,
  (SELECT b.title FROM projects b WHERE b.id=p.base_id) base_title
  FROM projects p JOIN categories c ON c.id=p.category_id"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

def q(sql, args=(), one=False):
    rows = db().execute(sql, args).fetchall()
    return (rows[0] if rows else None) if one else rows

def run(sql, args=()):
    db().execute(sql, args)
    db().commit()

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()

def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def get_setting(key, default=""):
    r = q("SELECT value FROM settings WHERE key=?", (key,), one=True)
    return r["value"] if r else default

def set_setting(key, value):
    run("INSERT INTO settings(key,value,updated) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
        (key, value, time.time()))

def init_db():
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    # upgrade databases created by older versions
    for table, cols in {"projects": [("price", "INTEGER DEFAULT 0"), ("status", "TEXT DEFAULT 'completed'"),
                                     ("progress", "INTEGER DEFAULT 100"), ("source_file", "TEXT"),
                                     ("source_name", "TEXT"), ("repo", "TEXT"),
                                     ("version", "TEXT DEFAULT '1.0'"), ("base_id", "INTEGER"),
                                     ("changelog", "TEXT"), ("video_url", "TEXT"), ("video_file", "TEXT"),
                                     ("download_file", "TEXT"), ("download_name", "TEXT"), ("downloads", "INTEGER DEFAULT 0")],
                        "users": [("role", "TEXT DEFAULT 'visitor'"), ("terms_at", "REAL"), ("bio", "TEXT"), ("skills", "TEXT"),
                                  ("github", "TEXT"), ("website", "TEXT"), ("is_mod", "INTEGER DEFAULT 0"),
                                  ("email_verified", "INTEGER DEFAULT 0")],
                        "events": [("ends", "REAL"), ("capacity", "INTEGER DEFAULT 0"), ("recording", "TEXT"), ("notes", "TEXT"),
                                   ("rem24", "INTEGER DEFAULT 0"), ("rem1", "INTEGER DEFAULT 0")],
                        "orders": [("phone", "TEXT")]}.items():
        have = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
        for col, ddl in cols:
            if col not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    con.execute("UPDATE users SET email_verified=1 WHERE is_admin=1")
    if not con.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
        con.execute("INSERT INTO users(username,email,password_hash,is_admin) VALUES(?,?,?,1)",
                    ("@admin1", C["email"], generate_password_hash("admin123")))
    if not con.execute("SELECT 1 FROM categories").fetchone():
        for n in ["Mobile Apps", "Websites", "Software", "AI", "Automation"]:
            con.execute("INSERT INTO categories(name,slug) VALUES(?,?)", (n, slugify(n)))
    if not con.execute("SELECT 1 FROM settings WHERE key='terms'").fetchone():
        con.execute("INSERT INTO settings(key,value,updated) VALUES('terms',?,?)", (DEFAULT_TERMS, time.time()))
    con.commit()
    con.close()

# ---------- email, notifications, tokens, rate limits ----------
def mail_ready():
    return bool(os.environ.get("SMTP_HOST"))

def send_email(to, subject, body):
    """Send in a background thread so pages never wait for the mail server. Does nothing if SMTP is not configured."""
    if not (mail_ready() and to):
        return
    def job():
        try:
            m = EmailMessage()
            m["From"] = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or C["email"]
            m["To"], m["Subject"] = to, subject
            m.set_content(body + "\n\n--\nTechlab Hub, " + SITE_URL)
            host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587"))
            smtp = smtplib.SMTP_SSL(host, port, timeout=20) if port == 465 else smtplib.SMTP(host, port, timeout=20)
            with smtp as srv:
                if port != 465 and os.environ.get("SMTP_TLS", "1") == "1":
                    srv.starttls()
                if os.environ.get("SMTP_USER"):
                    srv.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
                srv.send_message(m)
        except Exception as e:   # never break a page because mail failed
            print("email failed:", e)
    threading.Thread(target=job, daemon=True).start()

def notify(uid, text, subject="Update from Techlab Hub", path=None):
    """Chat message from Techlab Hub, plus an email when SMTP is configured."""
    msg_to(uid, text, True)
    u = q("SELECT email FROM users WHERE id=? AND is_admin=0", (uid,), one=True)
    if u and u["email"]:
        send_email(u["email"], subject, text + (f"\n\nOpen: {SITE_URL}{path}" if path else ""))

def notify_admin(subject, text, path=None):
    send_email(C["email"], "[Techlab Hub] " + subject, text + (f"\n\nOpen: {SITE_URL}{path}" if path else ""))

def notify_followers(pid, text, path=None):
    for r in q("SELECT user_id FROM follows WHERE project_id=?", (pid,)):
        notify(r["user_id"], text, "Techlab Hub: a product you follow has news", path or f"/projects/{pid}")

def make_token(uid, kind, hours):
    raw = secrets.token_urlsafe(32)
    run("INSERT INTO tokens(user_id,kind,hash,expires,created) VALUES(?,?,?,?,?)",
        (uid, kind, hashlib.sha256(raw.encode()).hexdigest(), time.time() + hours * 3600, time.time()))
    return raw

def find_token(raw, kind):
    return q("SELECT * FROM tokens WHERE hash=? AND kind=? AND used=0 AND expires>?",
             (hashlib.sha256((raw or "").encode()).hexdigest(), kind, time.time()), one=True)

def send_verify(uid, email):
    tok = make_token(uid, "verify", 72)
    send_email(email, "Verify your email for Techlab Hub", f"Hello,\n\nConfirm your email address here:\n{SITE_URL}/verify/{tok}\n\nThe link works for 3 days.")

def client_ip():
    return request.remote_addr or "?"

def rate_blocked(bucket, ident, limit, window):
    n = q("SELECT COUNT(*) n FROM rate_log WHERE bucket=? AND ident=? AND ts>?", (bucket, str(ident), time.time() - window), one=True)["n"]
    return n >= limit

def rate_hit(bucket, ident):
    run("INSERT INTO rate_log(bucket,ident,ts) VALUES(?,?,?)", (bucket, str(ident), time.time()))
    if secrets.randbelow(50) == 0:
        run("DELETE FROM rate_log WHERE ts<?", (time.time() - 86400,))

def start_session(uid):
    session.clear()
    session["uid"] = uid
    session["csrf"] = secrets.token_urlsafe(24)

def youtube_embed(u):
    u = (u or "").strip()
    m = (re.match(r"^https?://(?:www\.|m\.)?youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/)([\w-]{11})", u)
         or re.match(r"^https?://youtu\.be/([\w-]{11})", u))
    if m:
        return "https://www.youtube-nocookie.com/embed/" + m.group(1)
    m = re.match(r"^https?://(?:www\.)?vimeo\.com/(\d+)", u)
    return "https://player.vimeo.com/video/" + m.group(1) if m else ""

def wa_num(phone):
    d = re.sub(r"\D", "", phone or "")
    return "254" + d[1:] if d.startswith("0") else d

def wa_quote(p):
    """WhatsApp link with a ready-made message for a project."""
    free = p["status"] == "free"
    lines = ["Hello Techlab Hub, I would like " + ("to get this free project." if free else "a quotation for this project."), "",
             f"Project: {p['title']}", f"Category: {p['cat']}",
             "Price: " + ("Free" if free else (f"KSh {p['price']:,}" if p["price"] else "On request")),
             "Link: " + url_for("project", pid=p["id"], _external=True)]
    if g.user and not g.user["is_admin"]:
        lines.append(f"My username: {g.user['username']}")
    lines += ["", "Please tell me the next steps."]
    return f"https://wa.me/{C['whatsapp']}?text=" + quote("\n".join(lines))

def clean_url(u):
    u = (u or "").strip()[:300]
    return u if re.match(r"^https?://", u, re.I) else ""

app.jinja_env.filters["ksh"] = lambda n: "KSh {:,}".format(int(n or 0))
app.jinja_env.filters["wa_num"] = wa_num
app.jinja_env.filters["day"] = lambda t: time.strftime("%d %b %Y", time.localtime(t or 0))
app.jinja_env.filters["size"] = lambda n: (f"{n/1048576:.1f} MB" if n >= 1048576 else f"{max(1, n//1024)} KB")
def major(v):
    m = re.match(r"\s*[vV]?(\d+)", v or "")
    return int(m.group(1)) if m else 1

def clean_version(v):
    """'2', 'v2.1' -> '2', '2.1'. Returns None when the text is not a version number."""
    m = re.match(r"^[vV]?(\d{1,3}(?:\.\d{1,3}){0,2})$", (v or "").strip())
    return m.group(1) if m else None

app.jinja_env.filters["embed"] = youtube_embed
app.jinja_env.filters["wa_digits"] = lambda p: ("254" + re.sub(r"\D", "", p or "")[1:]) if re.sub(r"\D", "", p or "").startswith("0") else re.sub(r"\D", "", p or "")
app.jinja_env.filters["vtag"] = lambda v: "v" + ((v or "1.0").strip().lstrip("vV") or "1.0")
app.jinja_env.filters["major"] = major
app.jinja_env.filters["when"] = lambda t: time.strftime("%a %d %b %Y, %H:%M", time.localtime(t or 0))
app.jinja_env.filters["fmt"] = lambda t, f: time.strftime(f, time.localtime(t or 0))
app.jinja_env.filters["dtl"] = lambda t: time.strftime("%Y-%m-%dT%H:%M", time.localtime(t)) if t else ""
app.jinja_env.globals["wa_quote"] = wa_quote

def role_of(u):
    return None if not u else ("admin" if u["is_admin"] else (u["role"] or "visitor"))

@app.before_request
def load_user():
    g.user = q("SELECT * FROM users WHERE id=?", (session["uid"],), one=True) if "uid" in session else None
    if "uid" in session and not g.user:
        session.clear()
    g.role = role_of(g.user)

@app.context_processor
def inject():
    u = g.get("user")
    n = 0
    if u and not u["is_admin"]:
        n = q("SELECT COUNT(*) n FROM messages WHERE user_id=? AND from_admin=1 AND read=0", (u["id"],), one=True)["n"]
    elif u:
        n = q("SELECT COUNT(*) n FROM messages WHERE from_admin=0 AND read=0", one=True)["n"]
    r = g.get("role")
    return dict(C=C, me=u, chat_unread=n, my_role=r, role_label=ROLE_LABEL,
                is_dev=r in ("developer", "admin"), is_client=r == "client", is_member=r in ("developer", "learner", "admin"),
                is_learner=r == "learner", only_sale=r == "client",
                can_mod=bool(u and (u["is_admin"] or u["is_mod"])), SITE_URL=SITE_URL)

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not g.user:
            flash("Log in or create an account to continue.")
            return redirect(url_for("login", next=request.path))
        return f(*a, **k)
    return w

def role_required(*roles):
    """Only the given account types (and the admin) may use the route."""
    def deco(f):
        @wraps(f)
        @login_required
        def w(*a, **k):
            if g.role != "admin" and g.role not in roles:
                abort(403)
            return f(*a, **k)
        return w
    return deco

def dev_or_mod(f):
    """Developers, the admin and moderators (any account type) may use the route."""
    @wraps(f)
    @login_required
    def w(*a, **k):
        if g.role not in ("admin", "developer", "learner") and not g.user["is_mod"]:
            abort(403)
        return f(*a, **k)
    return w

def admin_required(f):
    @wraps(f)
    @login_required
    def w(*a, **k):
        if not g.user["is_admin"]:
            abort(403)
        return f(*a, **k)
    return w

@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, title="Not available for your account type",
                           text="This part of the site is for a different account type. You can browse everything else as usual."), 403

@app.errorhandler(400)
def bad_request(_):
    return render_template("error.html", code=400, title="That did not go through",
                           text="Your page may have been open too long. Go back, refresh it and try again."), 400

@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, title="Page not found", text="That page does not exist or was removed."), 404

def safe_next(default):
    n = request.args.get("next", "")
    return n if n.startswith("/") and not n.startswith("//") else default

def msg_to(uid, text, from_admin):
    run("INSERT INTO messages(user_id,from_admin,body,created) VALUES(?,?,?,?)", (uid, int(from_admin), text[:1000], time.time()))

# ---------- public ----------
def listing(status, args):
    sql, params = PROJ + " WHERE p.status=?", [status]
    if args.get("cat"):
        sql += " AND c.slug=?"; params.append(args["cat"])
    term = args.get("q", "").strip()
    if term:
        sql += " AND (p.title LIKE ? OR p.summary LIKE ? OR p.description LIKE ?)"; params += [f"%{term}%"] * 3
    order = {"low": "p.price ASC", "high": "p.price DESC"}.get(args.get("sort"), "p.created DESC")
    return q(sql + " ORDER BY " + order, params)

PAGES = {  # mode -> (status, url, heading, intro)
    "sale": ("completed", "/projects", "Complete projects", "Finished projects you can buy. Tap Buy and we continue on WhatsApp."),
    "ongoing": ("ongoing", "/ongoing", "Incomplete projects", "Still being built. Developers can ask to join and help finish them."),
    "free": ("free", "/free", "Free projects", "Free to use. Developers can join them and view the source code."),
    "sold": ("sold", "/sold", "Sold products", "Products we have already delivered. Read what people said about them."),
}

def list_page(mode):
    if g.role == "client" and mode != "sale":
        flash("Clients can browse the complete projects that are on sale.")
        return redirect(url_for("projects"))
    status, base, heading, intro = PAGES[mode]
    return render_template("projects.html", mode=mode, base=base, heading=heading, intro=intro, pages=PAGES,
                           cats=q("SELECT * FROM categories"), projects=listing(status, request.args),
                           active=request.args.get("cat", ""))

@app.route("/")
def home():
    def latest(status, n):
        return q(PROJ + " WHERE p.status=? ORDER BY p.created DESC LIMIT ?", (status, n))
    counts = {s: count(f"SELECT COUNT(*) FROM projects WHERE status='{s}'") for s in STATUS_LABEL}
    only_sale = g.role == "client"   # clients only see complete projects that are on sale
    stats = q("SELECT COUNT(*) n, ROUND(AVG(NULLIF(rating,0)),1) avg, COUNT(NULLIF(rating,0)) rated FROM reviews WHERE project_id IS NULL", one=True)
    return render_template("home.html", cats=q("SELECT * FROM categories"), slogans=SLOGANS, counts=counts,
        ongoing=[] if only_sale else latest("ongoing", 3), free=[] if only_sale else latest("free", 3),
        projects=latest("completed", 6), sold=[] if only_sale else latest("sold", 3),
        reviews=q("SELECT r.*, u.username FROM reviews r JOIN users u ON u.id=r.user_id WHERE r.project_id IS NULL ORDER BY r.id DESC LIMIT 3"),
        site=stats, articles=q("SELECT id,slug,title,kind,summary,cover FROM articles WHERE published=1 ORDER BY created DESC LIMIT 3"),
        events=(q("SELECT * FROM events WHERE starts>=? ORDER BY starts LIMIT 3", (time.time() - 3 * 3600,))
                            if g.role in ("developer", "learner", "admin") else []))

@app.route("/projects")
def projects():
    return list_page("sale")

@app.route("/ongoing")
def ongoing():
    return list_page("ongoing")

@app.route("/free")
def free():
    return list_page("free")

@app.route("/sold")
def sold():
    return list_page("sold")

def zip_listing(name):
    """File names inside an uploaded .zip, so developers can see what the source contains."""
    try:
        path = os.path.join(SOURCE, name)
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                files = [(i.filename, i.file_size) for i in z.infolist() if not i.is_dir()]
            return files[:80], len(files)
    except Exception:
        pass
    return [], 0

@app.route("/projects/<int:pid>")
def project(pid):
    p = q(PROJ + " WHERE p.id=?", (pid,), one=True) or abort(404)
    imgs = [r["filename"] for r in q("SELECT filename FROM project_images WHERE project_id=? ORDER BY position,id", (pid,))]
    if not imgs and p["image"]:
        imgs = [p["image"]]
    if g.role == "client" and p["status"] != "completed" and not q("SELECT 1 FROM orders WHERE project_id=? AND user_id=?", (pid, g.user["id"]), one=True):
        abort(404)   # clients only see complete projects on sale (and anything they already ordered)
    dev = g.role in ("developer", "admin")
    member = g.role in ("developer", "learner", "admin")
    src_ok = dev or (g.role == "learner" and p["status"] == "free")   # learners may read the source of free projects only
    # the team and the join form are for developers and learners, source code for developers (learners: free projects)
    team = q("SELECT x.role, u.username FROM participants x JOIN users u ON u.id=x.user_id WHERE x.project_id=? AND x.status='approved' ORDER BY x.id", (pid,)) if member else []
    mine = q("SELECT * FROM participants WHERE project_id=? AND user_id=?", (pid, g.user["id"]), one=True) if g.role in ("developer", "learner") else None
    files, nfiles = zip_listing(p["source_file"]) if src_ok and p["source_file"] else ([], 0)
    demos = q("SELECT * FROM demo_requests WHERE project_id=? AND user_id=? ORDER BY id DESC", (pid, g.user["id"])) if g.role == "client" else []
    reviews = q("SELECT r.*, u.username FROM reviews r JOIN users u ON u.id=r.user_id WHERE r.project_id=? ORDER BY r.id DESC LIMIT 100", (pid,))
    base = q("SELECT id,title,version FROM projects WHERE id=?", (p["base_id"],), one=True) if p["base_id"] else None
    newer = q("SELECT id,title,version FROM projects WHERE base_id=? ORDER BY id", (pid,))
    orders = q("SELECT * FROM orders WHERE project_id=? AND user_id=? ORDER BY id DESC", (pid, g.user["id"])) if g.role == "client" else []
    following = bool(g.user and q("SELECT 1 FROM follows WHERE user_id=? AND project_id=?", (g.user["id"], pid), one=True))
    on_team = bool(g.role == "admin" or (mine and mine["status"] == "approved"))
    ntasks = count(f"SELECT COUNT(*) FROM tasks WHERE project_id={int(pid)}") if on_team else 0
    return render_template("project.html", p=p, imgs=imgs, team=team, mine=mine, files=files, nfiles=nfiles,
                           demos=demos, reviews=reviews, pages=PAGES, base=base, newer=newer, orders=orders,
                           following=following, on_team=on_team, ntasks=ntasks, can_buy=bool(g.role == "client"), src_ok=src_ok,
                           order_kinds=ORDER_KINDS, can_order=major(p["version"]) >= 2)

@app.route("/projects/<int:pid>/source")
@role_required("developer", "learner")
def source(pid):
    p = q("SELECT * FROM projects WHERE id=?", (pid,), one=True) or abort(404)
    if not p["source_file"]:
        abort(404)
    if g.role == "learner" and p["status"] != "free":
        abort(403)
    return send_from_directory(SOURCE, p["source_file"], as_attachment=True, download_name=p["source_name"] or p["source_file"])

@app.route("/projects/<int:pid>/join", methods=["POST"])
@role_required("developer", "learner")
def join_project(pid):
    p = q("SELECT * FROM projects WHERE id=? AND status IN ('ongoing','free')", (pid,), one=True) or abort(404)
    if g.user["is_admin"]:
        abort(403)
    role, text = request.form.get("role", "").strip()[:60], request.form.get("message", "").strip()[:600]
    if not role or not text:
        flash("Tell us what role you would take and why you want to join.")
    else:
        try:
            run("INSERT INTO participants(project_id,user_id,role,message,created) VALUES(?,?,?,?,?)", (pid, g.user["id"], role, text, time.time()))
        except sqlite3.IntegrityError:
            flash("You have already asked to join this project.")
        else:
            msg_to(g.user["id"], f"Request to join \"{p['title']}\" as {role}.", False)
            flash("Request sent. We will message you once we review it.")
    return redirect(url_for("project", pid=pid) + "#join")

@app.route("/projects/<int:pid>/demo", methods=["POST"])
@role_required("client")
def request_demo(pid):
    p = q("SELECT * FROM projects WHERE id=? AND status IN ('completed','free')", (pid,), one=True) or abort(404)
    if g.user["is_admin"]:
        abort(403)
    when, text = request.form.get("preferred", "").strip()[:80], request.form.get("message", "").strip()[:500]
    if q("SELECT 1 FROM demo_requests WHERE project_id=? AND user_id=? AND status IN ('new','scheduled')", (pid, g.user["id"]), one=True):
        flash("You already have an open demo request for this product.")
    elif not when:
        flash("Tell us when you would like the demo, for example \"Friday afternoon\".")
    else:
        run("INSERT INTO demo_requests(project_id,user_id,preferred,message,created) VALUES(?,?,?,?,?)", (pid, g.user["id"], when, text, time.time()))
        msg_to(g.user["id"], f"Demo request for \"{p['title']}\". Preferred time: {when}." + (f" {text}" if text else ""), False)
        flash("Demo requested. We will confirm the time in your chat.")
    return redirect(url_for("project", pid=pid) + "#demo")

# ---------- custom orders (version 2 and above) ----------
def needs_verify():
    return bool(mail_ready() and g.user and not g.user["is_admin"] and not g.user["email_verified"])

def save_order_files(oid, files):
    """Store client attachments privately. Returns (saved, skipped)."""
    have = count(f"SELECT COUNT(*) FROM order_files WHERE order_id={int(oid)}")
    saved = skipped = 0
    for x in files:
        if not x or not x.filename:
            continue
        ext = x.filename.rsplit(".", 1)[-1].lower() if "." in x.filename else ""
        x.stream.seek(0, os.SEEK_END); size = x.stream.tell(); x.stream.seek(0)
        if ext not in ORDER_EXT or size > 15 * 1024 * 1024 or have + saved >= 10 or size == 0:
            skipped += 1
            continue
        name = uuid.uuid4().hex + "." + ext
        x.save(os.path.join(ORDERFILES, name))
        run("INSERT INTO order_files(order_id,user_id,filename,name,size,created) VALUES(?,?,?,?,?,?)",
            (oid, g.user["id"], name, secure_filename(x.filename) or name, size, time.time()))
        saved += 1
    return saved, skipped

@app.route("/projects/<int:pid>/order", methods=["POST"])
@role_required("client")
def place_order(pid):
    p = q("SELECT * FROM projects WHERE id=?", (pid,), one=True) or abort(404)
    if g.user["is_admin"] or major(p["version"]) < 2:
        abort(403)
    f = request.form
    if needs_verify():
        flash("Please verify your email first. We sent you a link, or use Resend in the banner at the top.")
        return redirect(url_for("project", pid=pid) + "#order")
    kind = f.get("kind") if f.get("kind") in ORDER_KINDS else "Other"
    title, details = f.get("title", "").strip()[:100], f.get("details", "").strip()[:2000]
    budget, deadline = f.get("budget", "").strip()[:60], f.get("deadline", "").strip()[:60]
    phone = re.sub(r"[^\d+ ]", "", f.get("phone", ""))[:20]
    recent = count(f"SELECT COUNT(*) FROM orders WHERE user_id={int(g.user['id'])} AND created>{time.time() - 600}")
    if not title or len(details) < 20:
        flash("Give your order a short title and explain what you want in a few sentences.")
    elif recent >= 3:
        flash("You have sent several orders just now. Please wait a few minutes or message us on chat.")
    else:
        cur = db().execute("INSERT INTO orders(project_id,user_id,kind,title,details,budget,deadline,phone,created) VALUES(?,?,?,?,?,?,?,?,?)",
                           (pid, g.user["id"], kind, title, details, budget, deadline, phone, time.time()))
        db().commit()
        saved, skipped = save_order_files(cur.lastrowid, request.files.getlist("files"))
        msg_to(g.user["id"], f"Custom order ({kind}): \"{title}\", based on {p['title']} {('v' + p['version'].lstrip('vV'))}."
               + (f" Budget: {budget}." if budget else "") + (f" Needed by: {deadline}." if deadline else "")
               + (f" {saved} file(s) attached." if saved else ""), False)
        notify_admin(f"New custom order: {title}", f"{g.user['username']} ordered a {kind} based on {p['title']}.\n\n{details}\n\nBudget: {budget or '-'}  Needed by: {deadline or '-'}", "/admin/orders")
        flash("Order sent. We will review it and reply in your chat with a quotation."
              + (f" {skipped} file(s) skipped: allowed types only, 15 MB each, 10 per order." if skipped else ""))
    return redirect(url_for("project", pid=pid) + "#order")

@app.route("/orders")
@role_required("client")
def my_orders():
    rows = q("""SELECT o.*, p.title ptitle, p.version FROM orders o JOIN projects p ON p.id=o.project_id
                WHERE o.user_id=? ORDER BY o.id DESC""", (g.user["id"],))
    return render_template("orders.html", orders=rows)

# ---------- developer events ----------
@app.route("/events")
@role_required("developer", "learner")
def events():
    cutoff = time.time() - 3 * 3600   # an event stays "upcoming" for 3 hours after it starts
    rows = q("""SELECT e.*, (SELECT COUNT(*) FROM event_rsvps r WHERE r.event_id=e.id) going,
                (SELECT 1 FROM event_rsvps r WHERE r.event_id=e.id AND r.user_id=?) mine
                FROM events e ORDER BY e.starts""", (g.user["id"],))
    return render_template("events.html", upcoming=[e for e in rows if e["starts"] >= cutoff],
                           past=[e for e in rows if e["starts"] < cutoff][::-1])

@app.route("/events/<int:eid>/rsvp", methods=["POST"])
@role_required("developer", "learner")
def rsvp(eid):
    ev = q("SELECT * FROM events WHERE id=?", (eid,), one=True) or abort(404)
    if g.user["is_admin"]:
        abort(403)
    if q("SELECT 1 FROM event_rsvps WHERE event_id=? AND user_id=?", (eid, g.user["id"]), one=True):
        run("DELETE FROM event_rsvps WHERE event_id=? AND user_id=?", (eid, g.user["id"]))
        flash("RSVP cancelled.")
    elif ev["capacity"] and count(f"SELECT COUNT(*) FROM event_rsvps WHERE event_id={int(eid)}") >= ev["capacity"]:
        flash("Sorry, this event is full.")
    else:
        run("INSERT INTO event_rsvps(event_id,user_id,created) VALUES(?,?,?)", (eid, g.user["id"], time.time()))
        flash("You are on the list. See you there!")
    return redirect(url_for("events") + f"#e{eid}")

# ---------- developer chat groups: share projects and ideas ----------
@app.route("/groups")
@dev_or_mod
def groups():
    rows = q("""SELECT c.*, (SELECT COUNT(*) FROM group_members m WHERE m.group_id=c.id) members,
                (SELECT COUNT(*) FROM group_posts p WHERE p.group_id=c.id) posts,
                (SELECT MAX(created) FROM group_posts p WHERE p.group_id=c.id) last,
                (SELECT 1 FROM group_members m WHERE m.group_id=c.id AND m.user_id=?) joined
                FROM chat_groups c ORDER BY c.id DESC""", (g.user["id"],))
    return render_template("groups.html", groups=rows)

def is_member(gid):
    return bool(g.user["is_admin"] or g.user["is_mod"] or q("SELECT 1 FROM group_members WHERE group_id=? AND user_id=?", (gid, g.user["id"]), one=True))

@app.route("/groups/<int:gid>")
@dev_or_mod
def group_room(gid):
    grp = q("SELECT * FROM chat_groups WHERE id=?", (gid,), one=True) or abort(404)
    if not is_member(gid):
        flash("Join the group first to read and post.")
        return redirect(url_for("groups"))
    members = count(f"SELECT COUNT(*) FROM group_members WHERE group_id={int(gid)}")
    return render_template("group.html", grp=grp, members=members, post_kinds=POST_KINDS)

@app.route("/groups/<int:gid>/<act>", methods=["POST"])
@dev_or_mod
def group_membership(gid, act):
    q("SELECT 1 FROM chat_groups WHERE id=?", (gid,), one=True) or abort(404)
    if act not in ("join", "leave") or g.user["is_admin"] or g.role not in ("developer", "learner"):
        abort(404)
    if act == "join":
        run("INSERT OR IGNORE INTO group_members(group_id,user_id,created) VALUES(?,?,?)", (gid, g.user["id"], time.time()))
        return redirect(url_for("group_room", gid=gid))
    run("DELETE FROM group_members WHERE group_id=? AND user_id=?", (gid, g.user["id"]))
    flash("You left the group.")
    return redirect(url_for("groups"))

@app.route("/api/groups/<int:gid>/posts", methods=["GET", "POST"])
@dev_or_mod
def api_group_posts(gid):
    q("SELECT 1 FROM chat_groups WHERE id=?", (gid,), one=True) or abort(404)
    if not is_member(gid):
        abort(403)
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        body = (d.get("body") or "").strip()[:1500]
        kind = d.get("kind") if d.get("kind") in POST_KINDS else "message"
        if body:
            run("INSERT INTO group_posts(group_id,user_id,kind,body,link,created) VALUES(?,?,?,?,?,?)",
                (gid, g.user["id"], kind, body, clean_url(d.get("link")), time.time()))
    after = request.args.get("after", 0, type=int)
    base = """SELECT p.id,p.kind,p.body,p.link,p.created,p.user_id,u.username,u.is_admin
              FROM group_posts p JOIN users u ON u.id=p.user_id WHERE p.group_id=? AND p.id>?"""
    rows = q(base + " ORDER BY p.id LIMIT 200", (gid, after)) if after else q(base + " ORDER BY p.id DESC LIMIT 100", (gid, 0))[::-1]
    return jsonify([dict(id=r["id"], kind=r["kind"], body=r["body"], link=r["link"], created=r["created"],
                         name="Techlab Hub (admin)" if r["is_admin"] else r["username"], admin=bool(r["is_admin"]),
                         mine=r["user_id"] == g.user["id"],
                         can_del=bool(g.user["is_admin"] or g.user["is_mod"] or r["user_id"] == g.user["id"])) for r in rows])

@app.route("/api/groups/<int:gid>/posts/<int:pid>/delete", methods=["POST"])
@dev_or_mod
def api_group_post_delete(gid, pid):
    r = q("SELECT * FROM group_posts WHERE id=? AND group_id=?", (pid, gid), one=True) or abort(404)
    if not g.user["is_admin"] and not g.user["is_mod"] and r["user_id"] != g.user["id"]:
        abort(403)
    run("DELETE FROM post_comments WHERE post_id=?", (pid,))
    run("DELETE FROM post_reactions WHERE post_id=?", (pid,))
    run("DELETE FROM group_posts WHERE id=?", (pid,))
    return jsonify(ok=True)

# ---------- reviews and comments (products and the website) ----------
@app.route("/reviews")
def reviews():
    rows = q("SELECT r.*, u.username FROM reviews r JOIN users u ON u.id=r.user_id WHERE r.project_id IS NULL ORDER BY r.id DESC LIMIT 200")
    return render_template("reviews.html", reviews=rows)

@app.route("/reviews/add", methods=["POST"])
@login_required
def add_review():
    f = request.form
    pid = f.get("project_id", type=int)
    back = (url_for("project", pid=pid) if pid else url_for("reviews")) + "#reviews"
    if g.user["is_admin"]:
        flash("Admins moderate reviews. Log in with a normal account to post one.")
        return redirect(back)
    if pid and not q("SELECT 1 FROM projects WHERE id=?", (pid,), one=True):
        abort(404)
    rating = f.get("rating", 0, type=int)
    rating = rating if 1 <= rating <= 5 else 0
    body = f.get("body", "").strip()[:800]
    last = q("SELECT MAX(created) t FROM reviews WHERE user_id=?", (g.user["id"],), one=True)["t"]
    if len(body) < 2:
        flash("Write a short comment first.")
    elif last and time.time() - last < 15:
        flash("Slow down a little and try again in a few seconds.")
    else:
        run("INSERT INTO reviews(project_id,user_id,rating,body,created) VALUES(?,?,?,?,?)", (pid, g.user["id"], rating, body, time.time()))
        flash("Thanks, your review is posted.")
    return redirect(back)

@app.route("/reviews/<int:rid>/delete", methods=["POST"])
@login_required
def delete_review(rid):
    r = q("SELECT * FROM reviews WHERE id=?", (rid,), one=True) or abort(404)
    if not g.user["is_admin"] and not g.user["is_mod"] and r["user_id"] != g.user["id"]:
        abort(403)
    run("DELETE FROM reviews WHERE id=?", (rid,))
    flash("Review deleted.")
    return redirect((url_for("project", pid=r["project_id"]) if r["project_id"] else url_for("reviews")) + "#reviews")

@app.route("/terms")
def terms():
    row = q("SELECT value, updated FROM settings WHERE key='terms'", one=True)
    return render_template("terms.html", text=row["value"] if row else DEFAULT_TERMS, updated=row["updated"] if row else None)

@app.route("/join", methods=["GET", "POST"])
def join():
    f = request.form
    if request.method == "POST":
        if f.get("website"):  # hidden spam trap: real people leave it empty
            return redirect(url_for("join"))
        name, email, text = f.get("name", "").strip(), f.get("email", "").strip(), f.get("message", "").strip()
        if not name or not text:
            flash("Please add your name and a short message.")
        elif not EMAIL_RE.match(email):
            flash("Enter a valid email address so we can reply.")
        else:
            run("INSERT INTO applications(name,email,phone,role,skills,link,message,created) VALUES(?,?,?,?,?,?,?,?)",
                (name[:80], email[:120], f.get("phone", "")[:20], f.get("role", "")[:60], f.get("skills", "")[:200],
                 f.get("link", "")[:200], text[:1500], time.time()))
            flash("Thanks! We read every request and will reply by email or WhatsApp.")
            return redirect(url_for("join"))
    return render_template("join.html", roles=ROLES, f=f)

@app.route("/contact")
def contact():
    return render_template("contact.html")

# ---------- accounts ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    f = request.form
    if request.method == "POST":
        u, e, p = (f.get(k, "").strip() for k in ("username", "email", "password"))
        role = f.get("role", "")
        if rate_blocked("register", client_ip(), 8, 3600):
            flash("Too many accounts were created from your network. Please try again later.")
        elif role not in ROLE_LABEL:
            flash("Choose how you will use the site: developer, learner, client or visitor.")
        elif not USERNAME_RE.match(u):
            flash("Username must be 3-20 letters or numbers only. No spaces or special characters.")
        elif not EMAIL_RE.match(e):
            flash("Enter a valid email address.")
        elif len(p) < 6:
            flash("Password must be at least 6 characters.")
        elif not f.get("agree"):
            flash("Please read and accept the terms and conditions.")
        elif q("SELECT 1 FROM users WHERE lower(username)=lower(?)", (u,), one=True):
            flash("That username is taken. Try another.")
        else:
            rate_hit("register", client_ip())
            run("INSERT INTO users(username,email,password_hash,role,terms_at) VALUES(?,?,?,?,?)",
                (u, e, generate_password_hash(p), role, time.time()))
            uid = q("SELECT id FROM users WHERE username=?", (u,), one=True)["id"]
            start_session(uid)
            if mail_ready():
                send_verify(uid, e)
                flash("Welcome! We sent a confirmation link to your email.")
            return redirect(safe_next(url_for("chat")))
    return render_template("auth.html", mode="register", f=f, choices=ROLE_CHOICES)

@app.route("/login", methods=["GET", "POST"])
def login():
    f = request.form
    if request.method == "POST":
        uname, ip = f.get("username", "").strip(), client_ip()
        row = q("SELECT * FROM users WHERE lower(username)=lower(?)", (uname,), one=True)
        role = f.get("role", "")
        if rate_blocked("login", ip, 12, 900) or rate_blocked("login", uname.lower(), 6, 900):
            flash("Too many failed attempts. Wait about 15 minutes and try again, or use Forgot password.")
        elif not row or not check_password_hash(row["password_hash"], f.get("password", "")):
            rate_hit("login", ip); rate_hit("login", uname.lower())
            flash("Wrong username or password.")
        elif row["is_admin"]:
            start_session(row["id"])
            return redirect(url_for("admin_home"))
        elif role not in ROLE_LABEL:
            flash("Choose how you want to log in: developer, learner, client or visitor.")
        elif (row["role"] or "visitor") != role:
            mine = ROLE_LABEL[row["role"] or "visitor"]
            flash(f"This account is registered as a {mine.lower()}. Choose {mine} to log in.")
        else:
            start_session(row["id"])
            return redirect(safe_next(url_for("home")))
    return render_template("auth.html", mode="login", f=f, choices=ROLE_CHOICES)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# ---------- chat ----------
@app.route("/chat")
@login_required
def chat():
    if g.user["is_admin"]:
        return redirect(url_for("inbox"))
    return render_template("chat.html", uid=g.user["id"], title="Chat with Techlab Hub")

@app.route("/api/messages/<int:uid>", methods=["GET", "POST"])
@login_required
def api_messages(uid):
    adm = bool(g.user["is_admin"])
    if not adm and uid != g.user["id"]:
        abort(403)
    if request.method == "POST":
        body = ((request.get_json(silent=True) or {}).get("body") or "").strip()
        if body:
            msg_to(uid, body, adm)
    after = request.args.get("after", 0, type=int)
    rows = q("SELECT id,from_admin,body FROM messages WHERE user_id=? AND id>? ORDER BY id", (uid, after))
    run("UPDATE messages SET read=1 WHERE user_id=? AND from_admin=?", (uid, 0 if adm else 1))
    return jsonify([dict(r) for r in rows])

# ---------- admin ----------
def save_image(f):
    ext = f.filename.rsplit(".", 1)[-1].lower() if f and f.filename and "." in f.filename else ""
    if ext in IMG_EXT:
        name = uuid.uuid4().hex + "." + ext
        f.save(os.path.join(UPLOADS, name))
        return name
    return None

def remove_file(name, folder=None):
    try:
        os.remove(os.path.join(folder or UPLOADS, name))
    except OSError:
        pass

def count(sql):
    return q(sql, one=True)[0]

def admin_ctx():
    return dict(tabs=TABS, weak_admin=check_password_hash(g.user["password_hash"], "admin123"),
        mail_on=mail_ready(), n_pay=count("SELECT COUNT(*) FROM payments WHERE status='paid' AND paid_at>%d" % (time.time() - 7 * 86400)),
        n_part=count("SELECT COUNT(*) FROM participants WHERE status='pending'"),
        n_demo=count("SELECT COUNT(*) FROM demo_requests WHERE status='new'"),
        n_join=count("SELECT COUNT(*) FROM applications WHERE status='new'"),
        n_order=count("SELECT COUNT(*) FROM orders WHERE status='new'"),
        unread=count("SELECT COUNT(*) FROM messages WHERE from_admin=0 AND read=0"))

@app.route("/admin")
@admin_required
def admin_home():
    stats = dict(done=count("SELECT COUNT(*) FROM projects WHERE status='completed'"),
                 live=count("SELECT COUNT(*) FROM projects WHERE status='ongoing'"),
                 free=count("SELECT COUNT(*) FROM projects WHERE status='free'"),
                 sold=count("SELECT COUNT(*) FROM projects WHERE status='sold'"),
                 cats=count("SELECT COUNT(*) FROM categories"),
                 reviews=count("SELECT COUNT(*) FROM reviews"),
                 users=count("SELECT COUNT(*) FROM users WHERE is_admin=0"),
                 events=count("SELECT COUNT(*) FROM events WHERE starts>=%d" % (time.time() - 3 * 3600)),
                 groups=count("SELECT COUNT(*) FROM chat_groups"))
    dash = HOOKS["dashboard"]() if "dashboard" in HOOKS else None
    return render_template("admin.html", tab="overview", stats=stats, dash=dash, extra_tabs=EXTRA_TABS, **admin_ctx())

def delete_orders(where, args=()):
    """Delete orders (with their milestones and private attachments) matching a WHERE clause."""
    for o in q("SELECT id FROM orders WHERE " + where, args):
        for r in q("SELECT filename FROM order_files WHERE order_id=?", (o["id"],)):
            remove_file(r["filename"], ORDERFILES)
        run("DELETE FROM order_files WHERE order_id=?", (o["id"],))
        run("DELETE FROM milestones WHERE order_id=?", (o["id"],))
        run("DELETE FROM orders WHERE id=?", (o["id"],))

def save_upload(field, allowed, folder, old, remove_flag, col_file, col_name, pid, label):
    """Save one optional file for a project. Returns a problem text or ''."""
    up, bad = request.files.get(field), ""
    if up and up.filename:
        ext = up.filename.rsplit(".", 1)[-1].lower() if "." in up.filename else ""
        if ext in allowed:
            name = uuid.uuid4().hex + "." + ext
            up.save(os.path.join(folder, name))
            if col_name:
                run(f"UPDATE projects SET {col_file}=?, {col_name}=? WHERE id=?", (name, secure_filename(up.filename) or name, pid))
            else:
                run(f"UPDATE projects SET {col_file}=? WHERE id=?", (name, pid))
            if old:
                remove_file(old, folder)
        else:
            bad = f" {label} not saved: use {', '.join('.' + e for e in sorted(allowed))}."
    elif request.form.get(remove_flag) and old:
        remove_file(old, folder)
        run(f"UPDATE projects SET {col_file}=NULL" + (f", {col_name}=NULL" if col_name else "") + " WHERE id=?", (pid,))
    return bad

def save_project(f):
    status = f.get("status") if f.get("status") in STATUS_LABEL else "completed"
    try:
        price = max(0, int(f.get("price") or 0))
    except ValueError:
        price = 0
    if status in ("free", "ongoing"):
        price = 0
    try:
        progress = min(100, max(0, int(f.get("progress") or 0))) if status == "ongoing" else 100
    except ValueError:
        progress = 0
    ver = clean_version(f.get("version"))
    bad_ver = ver is None and f.get("version", "").strip() != ""
    ver = ver or "1.0"
    pid = f.get("id")
    old_row = q("SELECT * FROM projects WHERE id=?", (pid,), one=True) if pid else None
    try:
        base = int(f.get("base_id") or 0)
    except ValueError:
        base = 0
    if base and (str(base) == str(pid) or not q("SELECT 1 FROM projects WHERE id=?", (base,), one=True)):
        base = 0
    vurl = (f.get("video_url") or "").strip()
    bad_vurl = bool(vurl) and not youtube_embed(vurl)
    vals = (f["title"], f["summary"], f.get("description", ""), f["category_id"], clean_url(f.get("link")),
            clean_url(f.get("repo")), price, status, progress, ver, base or None,
            f.get("changelog", "").strip()[:4000], "" if bad_vurl else vurl[:200])
    if pid:
        run("UPDATE projects SET title=?,summary=?,description=?,category_id=?,link=?,repo=?,price=?,status=?,progress=?,version=?,base_id=?,changelog=?,video_url=? WHERE id=?", vals + (pid,))
        for rid in f.getlist("remove"):
            r = q("SELECT filename FROM project_images WHERE id=? AND project_id=?", (rid, pid), one=True)
            if r:
                remove_file(r["filename"]); run("DELETE FROM project_images WHERE id=?", (rid,))
    else:
        cur = db().execute("INSERT INTO projects(title,summary,description,category_id,link,repo,price,status,progress,version,base_id,changelog,video_url,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", vals + (time.time(),))
        db().commit(); pid = cur.lastrowid
    have = count(f"SELECT COUNT(*) FROM project_images WHERE project_id={int(pid)}")
    added = skipped = 0
    for x in request.files.getlist("images"):
        if not x or not x.filename:
            continue
        name = save_image(x) if have + added < MAX_IMGS else None
        if name:
            run("INSERT INTO project_images(project_id,filename,position) VALUES(?,?,?)", (pid, name, have + added)); added += 1
        else:
            skipped += 1
    cover = q("SELECT filename FROM project_images WHERE project_id=? ORDER BY position,id LIMIT 1", (pid,), one=True)
    run("UPDATE projects SET image=? WHERE id=?", (cover["filename"] if cover else None, pid))
    cur_row = q("SELECT * FROM projects WHERE id=?", (pid,), one=True)
    bad = save_upload("source", SRC_EXT, SOURCE, cur_row["source_file"], "remove_source", "source_file", "source_name", pid, "Source code")
    bad += save_upload("video", VID_EXT, UPLOADS, cur_row["video_file"], "remove_video", "video_file", None, pid, "Demo video")
    bad += save_upload("download", DL_EXT, DOWNLOADS, cur_row["download_file"], "remove_download", "download_file", "download_name", pid, "Download file")
    # people who follow a product hear when it becomes available, or when a newer version appears
    if old_row and old_row["status"] != status and status in ("completed", "free"):
        notify_followers(pid, f"Good news: \"{f['title']}\" is now {'free to download' if status == 'free' else 'ready to buy'}.")
    if not old_row and base:
        notify_followers(base, f"A new version is out: \"{f['title']}\" ({'v' + ver}). See what changed.", f"/projects/{pid}")
    flash("Project saved." + (" Version must look like 1.0 or 2.0, so 1.0 was used." if bad_ver else "")
          + (" Custom orders are open for clients on this version." if major(ver) >= 2 else "")
          + (" Video link not saved: use a YouTube or Vimeo link." if bad_vurl else "")
          + (f" {skipped} file(s) skipped: images only, 10 per project." if skipped else "") + bad)

@app.route("/admin/<tab>", methods=["GET", "POST"])
@admin_required
def admin(tab):
    if tab not in dict(TABS):
        abort(404)
    f, act = request.form, request.form.get("action")
    if request.method == "POST":
        if any(fn(f, act) for fn in ADMIN_POST.get(tab, [])):
            return redirect(request.url)
        if tab == "projects" and act == "save":
            save_project(f)
        elif tab == "projects" and act == "delete":
            for r in q("SELECT filename FROM project_images WHERE project_id=?", (f["id"],)):
                remove_file(r["filename"])
            row = q("SELECT source_file, video_file, download_file FROM projects WHERE id=?", (f["id"],), one=True)
            if row:
                for col, folder in (("source_file", SOURCE), ("video_file", UPLOADS), ("download_file", DOWNLOADS)):
                    if row[col]:
                        remove_file(row[col], folder)
            delete_orders("project_id=?", (f["id"],))
            for t in ("project_images", "participants", "reviews", "demo_requests", "tasks", "follows", "product_views"):
                run(f"DELETE FROM {t} WHERE project_id=?", (f["id"],))
            run("UPDATE projects SET base_id=NULL WHERE base_id=?", (f["id"],))
            run("DELETE FROM projects WHERE id=?", (f["id"],)); flash("Project deleted.")
        elif tab == "orders" and act in ("status", "delete"):
            o = q("SELECT * FROM orders WHERE id=?", (f["id"],), one=True)
            if o and act == "delete":
                delete_orders("id=?", (o["id"],)); flash("Order deleted.")
            elif o and f.get("status") in ORDER_STATUSES:
                try:
                    quote = max(0, int(f.get("quote") or 0))
                except ValueError:
                    quote = 0
                run("UPDATE orders SET status=?, quote=? WHERE id=?", (f["status"], quote, o["id"]))
                if f["status"] != o["status"] or quote != (o["quote"] or 0):
                    notify(o["user_id"], f"Update on your order \"{o['title']}\": {f['status']}."
                           + (f" Our quotation: KSh {quote:,}." if quote else "") + " Reply here to talk it through.",
                           "Update on your Techlab Hub order", f"/orders/{o['id']}")
                flash("Order updated and the client was notified.")
        elif tab == "events" and act == "save":
            def when(key):
                try:
                    return time.mktime(time.strptime(f.get(key, ""), "%Y-%m-%dT%H:%M"))
                except ValueError:
                    return None
            starts, ends = when("starts"), when("ends")
            title = f.get("title", "").strip()[:120]
            if not title or not starts:
                flash("An event needs a title and a start date and time.")
            else:
                kind = f.get("kind") if f.get("kind") in EVENT_KINDS else "Meetup"
                try:
                    cap = max(0, int(f.get("capacity") or 0))
                except ValueError:
                    cap = 0
                vals = (title, kind, f.get("description", "").strip()[:3000], f.get("location", "").strip()[:160],
                        clean_url(f.get("link")), starts, ends if ends and ends > starts else None, cap,
                        clean_url(f.get("recording")), f.get("notes", "").strip()[:3000])
                if f.get("id"):
                    run("UPDATE events SET title=?,kind=?,description=?,location=?,link=?,starts=?,ends=?,capacity=?,recording=?,notes=? WHERE id=?", vals + (f["id"],))
                    flash("Event updated.")
                else:
                    run("INSERT INTO events(title,kind,description,location,link,starts,ends,capacity,recording,notes,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)", vals + (time.time(),))
                    for d in q("SELECT id FROM users WHERE is_admin=0 AND role IN ('developer','learner')"):
                        notify(d["id"], f"New developer event: {title} on {time.strftime('%a %d %b, %H:%M', time.localtime(starts))}. Open Events to RSVP.",
                               f"New developer event: {title}", "/events")
                    flash("Event created. Developers were notified.")
        elif tab == "events" and act == "delete":
            run("DELETE FROM event_rsvps WHERE event_id=?", (f["id"],))
            run("DELETE FROM events WHERE id=?", (f["id"],)); flash("Event deleted.")
        elif tab == "groups" and act == "add":
            name = f.get("name", "").strip()[:60]
            if not name:
                flash("Give the group a name.")
            else:
                topic = f.get("topic") if f.get("topic") in GROUP_TOPICS else "General"
                run("INSERT INTO chat_groups(name,topic,description,created) VALUES(?,?,?,?)", (name, topic, f.get("description", "").strip()[:400], time.time()))
                flash("Chat group created. Developers can join it from the Groups page.")
        elif tab == "groups" and act == "delete":
            for t in ("group_posts", "group_members"):
                run(f"DELETE FROM {t} WHERE group_id=?", (f["id"],))
            run("DELETE FROM chat_groups WHERE id=?", (f["id"],)); flash("Group deleted with all its posts.")
        elif tab == "participation" and act in ("approve", "decline", "remove"):
            x = q("SELECT x.*, p.title FROM participants x JOIN projects p ON p.id=x.project_id WHERE x.id=?", (f["id"],), one=True)
            if x and act == "remove":
                run("DELETE FROM participants WHERE id=?", (x["id"],)); flash("Removed from the project.")
            elif x:
                ok = act == "approve"
                run("UPDATE participants SET status=? WHERE id=?", ("approved" if ok else "declined", x["id"]))
                notify(x["user_id"], f"Your request to join \"{x['title']}\" was approved. Welcome to the team!" if ok
                       else f"Your request to join \"{x['title']}\" was not approved this time. Thanks for offering.",
                       "Your request to join a Techlab Hub project", f"/projects/{x['project_id']}")
                flash("Approved. They now show on the project." if ok else "Declined.")
        elif tab == "demos" and act in ("status", "delete"):
            d = q("SELECT d.*, p.title FROM demo_requests d JOIN projects p ON p.id=d.project_id WHERE d.id=?", (f["id"],), one=True)
            if d and act == "delete":
                run("DELETE FROM demo_requests WHERE id=?", (d["id"],)); flash("Demo request deleted.")
            elif d and f.get("status") in DEMO_STATUSES:
                run("UPDATE demo_requests SET status=? WHERE id=?", (f["status"], d["id"]))
                if f["status"] != d["status"] and f["status"] != "new":
                    notify(d["user_id"], f"Your demo request for \"{d['title']}\" is now: {f['status']}. Reply here to agree the time.",
                           "Your demo request", f"/projects/{d['project_id']}")
                flash("Demo request updated.")
        elif tab == "reviews" and act == "delete":
            run("DELETE FROM reviews WHERE id=?", (f["id"],)); flash("Review deleted.")
        elif tab == "terms" and act == "save":
            set_setting("terms", f.get("terms", "").strip()[:30000]); flash("Terms and conditions updated. They are live now.")
        elif tab == "join" and act in ("status", "delete"):
            if act == "delete":
                run("DELETE FROM applications WHERE id=?", (f["id"],))
            elif f.get("status") in APP_STATUSES:
                run("UPDATE applications SET status=? WHERE id=?", (f["status"], f["id"]))
        elif tab == "categories" and act == "add" and f.get("name", "").strip():
            try:
                run("INSERT INTO categories(name,slug) VALUES(?,?)", (f["name"].strip(), slugify(f["name"])))
            except sqlite3.IntegrityError:
                flash("That category already exists.")
        elif tab == "categories" and act == "delete":
            if q("SELECT 1 FROM projects WHERE category_id=?", (f["id"],), one=True):
                flash("Move or delete the projects in this category first.")
            else:
                run("DELETE FROM categories WHERE id=?", (f["id"],))
        elif tab == "users" and act == "delete":
            delete_orders("user_id=?", (f["id"],))
            for t in ("messages", "participants", "reviews", "demo_requests", "event_rsvps", "group_members", "group_posts",
                      "post_comments", "post_reactions", "follows", "tokens"):
                run(f"DELETE FROM {t} WHERE user_id=?", (f["id"],))
            run("UPDATE tasks SET assignee_id=NULL WHERE assignee_id=?", (f["id"],))
            run("DELETE FROM users WHERE id=? AND is_admin=0", (f["id"],)); flash("User removed.")
        elif tab == "users" and act == "role" and f.get("role") in ROLE_LABEL:
            run("UPDATE users SET role=? WHERE id=? AND is_admin=0", (f["role"], f["id"])); flash("Account type changed.")
        elif tab == "account":
            if not check_password_hash(g.user["password_hash"], f.get("current", "")):
                flash("Current password is wrong.")
            else:
                new_u, new_p = f.get("username", "").strip(), f.get("password", "")
                if new_u:
                    if q("SELECT 1 FROM users WHERE lower(username)=lower(?) AND id!=?", (new_u, g.user["id"]), one=True):
                        flash("That username is taken."); return redirect(request.url)
                    run("UPDATE users SET username=? WHERE id=?", (new_u, g.user["id"]))
                if new_p:
                    run("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(new_p), g.user["id"]))
                flash("Admin login updated.")
        return redirect(request.url)
    edit = q("SELECT * FROM projects WHERE id=?", (request.args.get("edit", 0),), one=True) if tab == "projects" else None
    data = dict(cats=q("SELECT * FROM categories"), e=edit, eimgs=[], projects=[], users=[], reqs=[], apps=[],
                demos=[], allrev=[], terms="", terms_updated=None, statuses=STATUS_LABEL, choices=ROLE_CHOICES,
                demo_statuses=DEMO_STATUSES, orders=[], events=[], ee=None, groups=[], order_statuses=ORDER_STATUSES,
                event_kinds=EVENT_KINDS, group_topics=GROUP_TOPICS)
    if tab == "projects":
        data["projects"] = q(PROJ + " ORDER BY created DESC")
        if edit:
            data["eimgs"] = q("SELECT * FROM project_images WHERE project_id=? ORDER BY position,id", (edit["id"],))
    elif tab == "users":
        data["users"] = q("SELECT * FROM users WHERE is_admin=0")
    elif tab == "orders":
        data["orders"] = q("""SELECT o.*, u.username, p.title ptitle, p.version,
                              (SELECT b.title FROM projects b WHERE b.id=p.base_id) base_title
                              FROM orders o JOIN users u ON u.id=o.user_id JOIN projects p ON p.id=o.project_id
                              ORDER BY (o.status='new') DESC, o.id DESC""")
    elif tab == "events":
        data["events"] = q("""SELECT e.*, (SELECT COUNT(*) FROM event_rsvps r WHERE r.event_id=e.id) going,
                              (SELECT group_concat(u.username, ', ') FROM event_rsvps r JOIN users u ON u.id=r.user_id WHERE r.event_id=e.id) names
                              FROM events e ORDER BY e.starts DESC""")
        data["ee"] = q("SELECT * FROM events WHERE id=?", (request.args.get("edit", 0),), one=True)
    elif tab == "groups":
        data["groups"] = q("""SELECT c.*, (SELECT COUNT(*) FROM group_members m WHERE m.group_id=c.id) members,
                              (SELECT COUNT(*) FROM group_posts p WHERE p.group_id=c.id) posts FROM chat_groups c ORDER BY c.id DESC""")
    elif tab == "participation":
        data["reqs"] = q("SELECT x.*, u.username, p.title FROM participants x JOIN users u ON u.id=x.user_id JOIN projects p ON p.id=x.project_id ORDER BY (x.status='pending') DESC, x.id DESC")
    elif tab == "demos":
        data["demos"] = q("SELECT d.*, u.username, p.title FROM demo_requests d JOIN users u ON u.id=d.user_id JOIN projects p ON p.id=d.project_id ORDER BY (d.status='new') DESC, d.id DESC")
    elif tab == "reviews":
        data["allrev"] = q("SELECT r.*, u.username, p.title FROM reviews r JOIN users u ON u.id=r.user_id LEFT JOIN projects p ON p.id=r.project_id ORDER BY r.id DESC LIMIT 300")
    elif tab == "terms":
        row = q("SELECT value, updated FROM settings WHERE key='terms'", one=True)
        data["terms"], data["terms_updated"] = (row["value"], row["updated"]) if row else (DEFAULT_TERMS, None)
    elif tab == "join":
        data["apps"] = q("SELECT * FROM applications ORDER BY (status='new') DESC, id DESC")
    if tab in ADMIN_DATA:
        data.update(ADMIN_DATA[tab]())
    return render_template("admin.html", tab=tab, extra_tabs=EXTRA_TABS, **data, **admin_ctx())

@app.route("/admin/inbox")
@admin_required
def inbox():
    rows = q("""SELECT u.id, u.username, MAX(m.id) last,
                SUM(CASE WHEN m.from_admin=0 AND m.read=0 THEN 1 ELSE 0 END) unread
                FROM messages m JOIN users u ON u.id=m.user_id GROUP BY u.id ORDER BY last DESC""")
    return render_template("inbox.html", rows=rows)

@app.route("/admin/inbox/<int:uid>")
@admin_required
def inbox_chat(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True) or abort(404)
    return render_template("chat.html", uid=uid, title="Chat with " + u["username"])

import security, payments, community, growth, learn, siteinfo
for _mod in (security, payments, community, growth, learn, siteinfo):
    _mod.register(globals())

init_db()
if __name__ == "__main__":
    app.run(debug=True, port=5000)
