"""Footer, partners and legal pages, all editable by the admin: partners (logo, link, description), copyright,
about text, address, extra footer links, privacy policy, cookie policy and the cookie notice."""
import os
import re
import sqlite3
import time

PARTNERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS partners(id INTEGER PRIMARY KEY, name TEXT, logo TEXT, website TEXT, description TEXT,
  position INTEGER DEFAULT 0, visible INTEGER DEFAULT 1, created REAL);
"""

SITE_DEFAULTS = dict(
    foot_about="We build mobile apps, websites, software, AI and automation for businesses that want to grow.",
    foot_copyright="\u00a9 {year} Techlab Hub. All rights reserved.",
    foot_address="",
    foot_links="",
    foot_partners_title="Our partners",
    cookie_banner="1",
    cookie_text="We use essential cookies to keep you logged in and your forms safe, and we remember your theme choice on this device. We do not use advertising cookies.",
    privacy="""PRIVACY POLICY

1. What we collect
When you create an account we keep your username, email address and the account type you chose. When you order, request a demo, join a project, chat or post a review, we keep what you send us. If you pay by M-Pesa we keep the phone number and receipt for that payment.

2. Why we use it
To run your account, deliver what you ordered, answer your messages, keep the site secure and send you notices about your orders and account.

3. Who can see it
Reviews, comments, group posts and your public developer profile are visible to others as described on those pages. Our team can see your account details and messages. We do not sell your personal data.

4. Service providers
We use payment, email and hosting providers, and fonts and embedded videos may load from Google and YouTube. They receive only what is needed to provide their service.

5. How long we keep it
We keep your data while your account is active and as long as needed for orders, payments and legal records. You can ask us to delete your account.

6. Your choices
You can ask to see, correct or delete the personal data we hold about you by writing to us at the email address below.

7. Contact
Privacy questions: """,
    cookies="""COOKIE POLICY

Cookies are small files a website stores on your device.

Essential cookies (always on)
- Session cookie: keeps you logged in and protects forms against forgery. It is removed when the session ends or you log out.
- Cookie notice cookie: remembers that you have seen the cookie notice, for one year.

Stored on your device (not cookies)
- Theme choice (dark or light) and whether you have seen the intro. These stay on your device and are never sent to us.

Third parties
- Fonts are loaded from Google Fonts and some project videos from YouTube. Those services may set their own cookies or log your IP address when the content loads.

We do not use advertising or tracking cookies. You can delete cookies in your browser settings at any time, but you will then be logged out.

Questions about cookies: """,
)

def register(h):
    globals().update(h)
    con = sqlite3.connect(DB); con.executescript(PARTNERS_SCHEMA); con.commit(); con.close()

    def conf(key):
        return get_setting(key, SITE_DEFAULTS[key])

    def footer_links(text):
        out = []
        for line in (text or "").splitlines():
            label, _, url = line.partition("|")
            label, url = label.strip()[:40], url.strip()
            if label and (url.startswith("/") and not url.startswith("//") or re.match(r"^https?://", url, re.I)):
                out.append((label, url))
        return out[:12]

    @app.context_processor
    def footer_ctx():
        cr = conf("foot_copyright").replace("{year}", str(time.localtime().tm_year))
        return dict(foot=dict(
            about=conf("foot_about"), copyright=cr, address=conf("foot_address"), links=footer_links(conf("foot_links")),
            partners_title=conf("foot_partners_title"), cookie_banner=conf("cookie_banner") == "1", cookie_text=conf("cookie_text"),
            partners=q("SELECT * FROM partners WHERE visible=1 ORDER BY position, id")))

    # ---------- public pages ----------
    @app.route("/partners")
    def partners():
        return render_template("partners.html", rows=q("SELECT * FROM partners WHERE visible=1 ORDER BY position, id"))

    def legal(key, title):
        row = q("SELECT value, updated FROM settings WHERE key=?", (key,), one=True)
        text = row["value"] if row else SITE_DEFAULTS[key] + C["email"]
        return render_template("legal.html", title=title, text=text, updated=row["updated"] if row else None)

    @app.route("/privacy")
    def privacy():
        return legal("privacy", "Privacy policy")

    @app.route("/cookies")
    def cookies():
        return legal("cookies", "Cookie policy")

    # ---------- admin: Partners ----------
    def admin_partners(f, act):
        if act == "delete":
            r = q("SELECT logo FROM partners WHERE id=?", (f.get("id"),), one=True)
            if r and r["logo"]:
                remove_file(r["logo"])
            run("DELETE FROM partners WHERE id=?", (f.get("id"),)); flash("Partner removed.")
        elif act == "toggle":
            run("UPDATE partners SET visible=1-visible WHERE id=?", (f.get("id"),))
        elif act == "save":
            name = f.get("name", "").strip()[:80]
            if not name:
                flash("A partner needs a name."); return True
            try:
                pos = int(f.get("position") or 0)
            except ValueError:
                pos = 0
            vals = (name, clean_url(f.get("website")), f.get("description", "").strip()[:400], pos, 1 if f.get("visible") else 0)
            pid, logo = f.get("id"), None
            up = request.files.get("logo")
            if up and up.filename:
                logo = save_image(up)
                if not logo:
                    flash("The logo was not saved: use a PNG, JPG, GIF or WEBP image.")
            if pid:
                run("UPDATE partners SET name=?,website=?,description=?,position=?,visible=? WHERE id=?", vals + (pid,))
                if logo:
                    old = q("SELECT logo FROM partners WHERE id=?", (pid,), one=True)
                    if old and old["logo"]:
                        remove_file(old["logo"])
                    run("UPDATE partners SET logo=? WHERE id=?", (logo, pid))
                elif f.get("remove_logo"):
                    old = q("SELECT logo FROM partners WHERE id=?", (pid,), one=True)
                    if old and old["logo"]:
                        remove_file(old["logo"])
                    run("UPDATE partners SET logo=NULL WHERE id=?", (pid,))
            else:
                run("INSERT INTO partners(name,website,description,position,visible,logo,created) VALUES(?,?,?,?,?,?,?)", vals + (logo, time.time()))
            flash("Partner saved. It shows in the site footer now.")
        else:
            return False
        return True
    ADMIN_POST.setdefault("partners", []).append(admin_partners)

    def partners_data():
        return dict(plist=q("SELECT * FROM partners ORDER BY position, id"),
                    pedit=q("SELECT * FROM partners WHERE id=?", (request.args.get("edit", 0),), one=True))
    ADMIN_DATA["partners"] = partners_data

    # ---------- admin: Footer and legal ----------
    def admin_footer(f, act):
        if act != "save":
            return False
        for key in ("foot_about", "foot_copyright", "foot_address", "foot_links", "foot_partners_title", "cookie_text"):
            set_setting(key, f.get(key, "").strip()[:2000])
        set_setting("cookie_banner", "1" if f.get("cookie_banner") else "0")
        for key in ("privacy", "cookies"):
            set_setting(key, f.get(key, "").strip()[:30000] or SITE_DEFAULTS[key] + C["email"])
        flash("Footer and legal pages saved. They are live now.")
        return True
    ADMIN_POST.setdefault("footer", []).append(admin_footer)

    def footer_data():
        row = {r["key"]: r for r in q("SELECT key, value, updated FROM settings WHERE key IN ('privacy','cookies')")}
        d = {k: conf(k) for k in SITE_DEFAULTS if k not in ("privacy", "cookies")}
        d["privacy"] = row["privacy"]["value"] if "privacy" in row else SITE_DEFAULTS["privacy"] + C["email"]
        d["cookies"] = row["cookies"]["value"] if "cookies" in row else SITE_DEFAULTS["cookies"] + C["email"]
        return dict(fs=d)
    ADMIN_DATA["footer"] = footer_data
