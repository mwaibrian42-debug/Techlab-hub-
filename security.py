"""Security: CSRF protection, security headers, password reset, email verification, backups."""
import hmac
import os
import re
import secrets
import sqlite3
import tempfile
import time
import zipfile


def register(h):
    globals().update(h)          # use the app's helpers: app, q, run, flash, ...

    FORM_RE = re.compile(r'(<form\b[^>]*\bmethod=["\']?post["\']?[^>]*>)', re.I)

    # ---------- CSRF ----------
    @app.before_request
    def csrf_guard():
        if request.endpoint == "static":
            return
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and not request.path.startswith("/api/mpesa/callback/"):
            sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token") or ""
            if not hmac.compare_digest(sent, session.get("csrf", "")):
                abort(400)

    @app.context_processor
    def security_ctx():
        u = g.get("user")
        return dict(csrf_token=lambda: session.get("csrf", ""),
                    need_verify=bool(mail_ready() and u and not u["is_admin"] and not u["email_verified"]))

    @app.after_request
    def harden(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if os.environ.get("HTTPS") == "1":
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        tok = session.get("csrf")
        if tok and resp.mimetype == "text/html" and not resp.direct_passthrough:
            html = resp.get_data(as_text=True)
            resp.set_data(FORM_RE.sub(lambda m: m.group(1) + f'<input type="hidden" name="_csrf" value="{tok}">', html))
        return resp

    # ---------- password reset ----------
    @app.route("/forgot", methods=["GET", "POST"])
    def forgot():
        if request.method == "POST":
            who, ip = request.form.get("who", "").strip(), client_ip()
            if rate_blocked("forgot", ip, 5, 3600):
                flash("Too many requests. Please try again in an hour.")
            else:
                rate_hit("forgot", ip)
                u = q("SELECT * FROM users WHERE lower(username)=lower(?) OR lower(email)=lower(?) ORDER BY is_admin LIMIT 1", (who, who), one=True) if who else None
                if not mail_ready():
                    flash("Email sending is not set up on this site yet. Message us on WhatsApp and we will send you a reset link.")
                else:
                    if u and u["email"]:
                        tok = make_token(u["id"], "reset", 1)
                        send_email(u["email"], "Reset your Techlab Hub password",
                                   f"Hello {u['username']},\n\nChoose a new password here:\n{SITE_URL}/reset/{tok}\n\nThe link works for 1 hour. If you did not ask for this, ignore this email.")
                    flash("If that account exists, we sent a reset link to its email. Check your inbox and spam folder.")
        return render_template("forgot.html")

    @app.route("/reset/<token>", methods=["GET", "POST"])
    def reset(token):
        t = find_token(token, "reset")
        if not t:
            flash("That reset link is invalid or has expired. Ask for a new one.")
            return redirect(url_for("forgot"))
        if request.method == "POST":
            p1, p2 = request.form.get("password", ""), request.form.get("again", "")
            if len(p1) < 6:
                flash("Password must be at least 6 characters.")
            elif p1 != p2:
                flash("The two passwords do not match.")
            else:
                run("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(p1), t["user_id"]))
                run("UPDATE tokens SET used=1 WHERE user_id=? AND kind='reset'", (t["user_id"],))
                flash("Password changed. You can log in now.")
                return redirect(url_for("login"))
        return render_template("reset.html", token=token)

    # ---------- email verification ----------
    @app.route("/verify/<token>")
    def verify(token):
        t = find_token(token, "verify")
        if not t:
            flash("That confirmation link is invalid or has expired. Use Resend in the banner after you log in.")
        else:
            run("UPDATE users SET email_verified=1 WHERE id=?", (t["user_id"],))
            run("UPDATE tokens SET used=1 WHERE id=?", (t["id"],))
            flash("Email confirmed. Thank you!")
        return redirect(url_for("home"))

    @app.route("/verify/resend", methods=["POST"])
    @login_required
    def verify_resend():
        if rate_blocked("verify", g.user["id"], 3, 3600):
            flash("Please wait a while before asking for another link.")
        elif mail_ready() and not g.user["is_admin"] and g.user["email"]:
            rate_hit("verify", g.user["id"])
            send_verify(g.user["id"], g.user["email"])
            flash("Confirmation link sent. Check your inbox and spam folder.")
        return redirect(request.referrer if (request.referrer or "").startswith(request.host_url) else url_for("home"))

    # ---------- admin: reset link, verify, moderator ----------
    def admin_users(f, act):
        if act == "resetlink":
            tok = make_token(int(f["id"]), "reset", 24)
            flash(f"Reset link (valid 24 hours, send it to the user): {SITE_URL}/reset/{tok}")
        elif act == "verify":
            run("UPDATE users SET email_verified=1 WHERE id=? AND is_admin=0", (f["id"],)); flash("Email marked as verified.")
        elif act == "mod":
            run("UPDATE users SET is_mod=1-COALESCE(is_mod,0) WHERE id=? AND is_admin=0", (f["id"],)); flash("Moderator status changed.")
        else:
            return False
        return True
    ADMIN_POST.setdefault("users", []).append(admin_users)

    # ---------- backups ----------
    @app.route("/admin/backup.zip")
    @admin_required
    def backup_zip():
        tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False); tmp.close()
        snap = tmp.name + ".db"
        src, dst = sqlite3.connect(DB), sqlite3.connect(snap)
        src.backup(dst); dst.close(); src.close()
        with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "techlab.db")
            for folder, arc in ((UPLOADS, "uploads"), (SOURCE, "private/source"), (ORDERFILES, "private/orders"), (DOWNLOADS, "private/downloads")):
                for root, _, files in os.walk(folder):
                    for fn in files:
                        p = os.path.join(root, fn)
                        z.write(p, os.path.join(arc, os.path.relpath(p, folder)))
        os.remove(snap)

        @after_this_request
        def cleanup(r):
            try:
                os.remove(tmp.name)
            except OSError:
                pass
            return r
        return send_file(tmp.name, as_attachment=True, download_name="techlab-backup-" + time.strftime("%Y%m%d-%H%M") + ".zip")
