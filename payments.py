"""M-Pesa (Daraja STK Push), order milestones, receipts and invoices, order attachments."""
import base64
import json
import random
import re
import secrets
import time
import urllib.error
import urllib.request


def register(h):
    globals().update(h)

    def env(k, d=""):
        return os.environ.get(k, d).strip()

    def mp_mode():
        """mock = test without Safaricom, live = real STK Push, off = not configured."""
        if env("MPESA_MOCK") == "1":
            return "mock"
        keys = ("MPESA_CONSUMER_KEY", "MPESA_CONSUMER_SECRET", "MPESA_SHORTCODE", "MPESA_PASSKEY")
        return "live" if all(env(k) for k in keys) else "off"

    def mp_base():
        return "https://api.safaricom.co.ke" if env("MPESA_ENV") == "production" else "https://sandbox.safaricom.co.ke"

    _tok = {"v": None, "exp": 0}

    def mp_token():
        if _tok["v"] and _tok["exp"] > time.time() + 30:
            return _tok["v"]
        auth = base64.b64encode(f"{env('MPESA_CONSUMER_KEY')}:{env('MPESA_CONSUMER_SECRET')}".encode()).decode()
        req = urllib.request.Request(mp_base() + "/oauth/v1/generate?grant_type=client_credentials", headers={"Authorization": "Basic " + auth})
        data = json.load(urllib.request.urlopen(req, timeout=20))
        _tok["v"], _tok["exp"] = data["access_token"], time.time() + int(data.get("expires_in", 3000))
        return _tok["v"]

    def mp_post(path, payload):
        req = urllib.request.Request(mp_base() + path, data=json.dumps(payload).encode(),
                                     headers={"Authorization": "Bearer " + mp_token(), "Content-Type": "application/json"})
        try:
            return json.load(urllib.request.urlopen(req, timeout=25))
        except urllib.error.HTTPError as e:
            try:
                return json.load(e)
            except Exception:
                return {"errorMessage": f"HTTP {e.code}"}

    def stamp_pass():
        ts = time.strftime("%Y%m%d%H%M%S")
        return ts, base64.b64encode((env("MPESA_SHORTCODE") + env("MPESA_PASSKEY") + ts).encode()).decode()

    def cb_token():
        t = get_setting("mpesa_cb_token")
        if not t:
            t = secrets.token_urlsafe(24)
            set_setting("mpesa_cb_token", t)
        return t

    def norm_phone(p):
        d = re.sub(r"\D", "", p or "")
        if d.startswith("0"):
            d = "254" + d[1:]
        elif len(d) == 9 and d[0] in "71":
            d = "254" + d
        return d if re.fullmatch(r"254[17]\d{8}", d) else ""

    def stk_push(phone, amount, ref, desc):
        ts, pw = stamp_pass()
        return mp_post("/mpesa/stkpush/v1/processrequest", {
            "BusinessShortCode": env("MPESA_SHORTCODE"), "Password": pw, "Timestamp": ts,
            "TransactionType": env("MPESA_TYPE", "CustomerPayBillOnline"), "Amount": int(amount), "PartyA": phone,
            "PartyB": env("MPESA_PARTYB") or env("MPESA_SHORTCODE"), "PhoneNumber": phone,
            "CallBackURL": f"{SITE_URL}/api/mpesa/callback/{cb_token()}", "AccountReference": ref[:12], "TransactionDesc": desc[:13]})

    def stk_query(checkout_id):
        ts, pw = stamp_pass()
        return mp_post("/mpesa/stkpushquery/v1/query", {"BusinessShortCode": env("MPESA_SHORTCODE"), "Password": pw,
                                                          "Timestamp": ts, "CheckoutRequestID": checkout_id})

    def label_of(pay):
        if pay["milestone_id"]:
            r = q("SELECT m.title, o.title ot FROM milestones m JOIN orders o ON o.id=m.order_id WHERE m.id=?", (pay["milestone_id"],), one=True)
            if r:
                return f"\"{r['title']}\" on order \"{r['ot']}\""
        if pay["project_id"]:
            r = q("SELECT title FROM projects WHERE id=?", (pay["project_id"],), one=True)
            if r:
                return r["title"]
        return "your purchase"

    def mark_paid(pay, receipt):
        cur = db().execute("UPDATE payments SET status='paid', receipt=?, paid_at=? WHERE id=? AND status!='paid'", (receipt, time.time(), pay["id"]))
        db().commit()
        if cur.rowcount == 0:
            return
        if pay["milestone_id"]:
            run("UPDATE milestones SET status='paid', paid_at=? WHERE id=?", (time.time(), pay["milestone_id"]))
        what = label_of(pay)
        notify(pay["user_id"], f"Payment received: KSh {pay['amount']:,} for {what}. Receipt {receipt}. Thank you!",
               "Payment received, Techlab Hub", f"/invoice/payment/{pay['id']}")
        u = q("SELECT username FROM users WHERE id=?", (pay["user_id"],), one=True)
        notify_admin(f"Payment received: KSh {pay['amount']:,}", f"{u['username'] if u else 'A client'} paid KSh {pay['amount']:,} for {what}. Receipt {receipt}.", "/admin/payments")

    def mark_failed(pay, why):
        run("UPDATE payments SET status='failed', note=? WHERE id=? AND status='pending'", ((why or "")[:200], pay["id"]))

    def start_payment(uid, kind, amount, phone, desc, project_id=None, order_id=None, milestone_id=None):
        """Create a payment and send the STK push. Returns (payment_id, error_text)."""
        mode = mp_mode()
        if mode == "off":
            return None, "M-Pesa payments are not switched on yet. Please pay on WhatsApp instead."
        cur = db().execute("INSERT INTO payments(user_id,kind,project_id,order_id,milestone_id,amount,phone,method,created) VALUES(?,?,?,?,?,?,?,?,?)",
                           (uid, kind, project_id, order_id, milestone_id, int(amount), phone, "mpesa", time.time()))
        db().commit()
        pid = cur.lastrowid
        pay = q("SELECT * FROM payments WHERE id=?", (pid,), one=True)
        if mode == "mock":
            run("UPDATE payments SET checkout_id=? WHERE id=?", ("MOCK" + secrets.token_hex(4), pid))
            mark_paid(pay, "MOCK" + "".join(random.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8)))
            return pid, ""
        try:
            r = stk_push(phone, amount, f"TLH{pid}", desc)
        except Exception as e:
            mark_failed(pay, f"Could not reach M-Pesa: {e}")
            return pid, "We could not reach M-Pesa just now. Please try again in a moment."
        if str(r.get("ResponseCode")) != "0":
            mark_failed(pay, r.get("errorMessage") or r.get("ResponseDescription") or "Request rejected")
            return pid, "M-Pesa did not accept the request: " + (r.get("errorMessage") or r.get("ResponseDescription") or "try again")
        run("UPDATE payments SET checkout_id=? WHERE id=?", (r.get("CheckoutRequestID"), pid))
        return pid, ""

    @app.context_processor
    def pay_ctx():
        return dict(mpesa_on=mp_mode() != "off", mpesa_mode=mp_mode())

    app.jinja_env.filters["inv"] = lambda n: "TLH-%06d" % int(n or 0)

    # ---------- callback from Safaricom ----------
    @app.route("/api/mpesa/callback/<token>", methods=["POST"])
    def mpesa_callback(token):
        if not hmac.compare_digest(token, get_setting("mpesa_cb_token", "x")):
            abort(404)
        cb = ((request.get_json(silent=True) or {}).get("Body") or {}).get("stkCallback") or {}
        pay = q("SELECT * FROM payments WHERE checkout_id=?", (cb.get("CheckoutRequestID"),), one=True)
        if pay:
            items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
            receipt = str(items.get("MpesaReceiptNumber") or "")
            if pay["status"] == "pending":
                if cb.get("ResultCode") == 0:
                    amt = items.get("Amount")
                    if amt is not None and float(amt) + 0.001 < pay["amount"]:
                        mark_failed(pay, "Amount paid was less than the amount due")
                    else:
                        mark_paid(pay, receipt or "paid")
                else:
                    mark_failed(pay, cb.get("ResultDesc"))
            elif pay["status"] == "paid" and (pay["receipt"] or "").startswith("(") and receipt:
                run("UPDATE payments SET receipt=? WHERE id=?", (receipt, pay["id"]))
        return jsonify(ResultCode=0, ResultDesc="Accepted")

    # ---------- paying ----------
    def verified_or_back(back):
        if needs_verify():
            flash("Please verify your email first. Use Resend in the banner at the top if you did not get the link.")
            return redirect(back)

    def pay_phone():
        return norm_phone(request.form.get("phone", ""))

    @app.route("/projects/<int:pid>/pay", methods=["POST"])
    @role_required("client")
    def pay_product(pid):
        p = q("SELECT * FROM projects WHERE id=? AND status='completed' AND price>0", (pid,), one=True) or abort(404)
        if g.user["is_admin"]:
            abort(403)
        back = url_for("project", pid=pid) + "#pay"
        r = verified_or_back(back)
        if r:
            return r
        phone = pay_phone()
        if not phone:
            flash("Enter a valid Safaricom number, for example 0712 345 678.")
        elif rate_blocked("pay", g.user["id"], 6, 600):
            flash("Too many payment attempts. Please wait a few minutes.")
        else:
            rate_hit("pay", g.user["id"])
            payid, err = start_payment(g.user["id"], "product", p["price"], phone, "Techlab Hub", project_id=pid)
            if payid:
                return redirect(url_for("payment_page", payid=payid))
            flash(err)
        return redirect(back)

    @app.route("/milestones/<int:mid>/pay", methods=["POST"])
    @role_required("client")
    def pay_milestone(mid):
        m = q("SELECT m.*, o.user_id, o.title ot FROM milestones m JOIN orders o ON o.id=m.order_id WHERE m.id=?", (mid,), one=True) or abort(404)
        if m["user_id"] != g.user["id"]:
            abort(403)
        back = url_for("order_detail", oid=m["order_id"]) + "#milestones"
        r = verified_or_back(back)
        if r:
            return r
        phone = pay_phone()
        if m["status"] == "paid" or m["amount"] <= 0:
            flash("Nothing to pay on this stage.")
        elif not phone:
            flash("Enter a valid Safaricom number, for example 0712 345 678.")
        elif rate_blocked("pay", g.user["id"], 6, 600):
            flash("Too many payment attempts. Please wait a few minutes.")
        else:
            rate_hit("pay", g.user["id"])
            payid, err = start_payment(g.user["id"], "milestone", m["amount"], phone, "Techlab order", order_id=m["order_id"], milestone_id=mid)
            if payid:
                return redirect(url_for("payment_page", payid=payid))
            flash(err)
        return redirect(back)

    def own_payment(payid):
        pay = q("SELECT * FROM payments WHERE id=?", (payid,), one=True) or abort(404)
        if not g.user["is_admin"] and pay["user_id"] != g.user["id"]:
            abort(403)
        return pay

    @app.route("/payments")
    @role_required("client")
    def my_payments():
        rows = q("""SELECT y.*, p.title ptitle, m.title mtitle FROM payments y LEFT JOIN projects p ON p.id=y.project_id
                    LEFT JOIN milestones m ON m.id=y.milestone_id WHERE y.user_id=? ORDER BY y.id DESC""", (g.user["id"],))
        return render_template("payments.html", pays=rows)

    @app.route("/payments/<int:payid>")
    @login_required
    def payment_page(payid):
        pay = own_payment(payid)
        return render_template("payment.html", pay=pay, what=label_of(pay))

    @app.route("/api/payments/<int:payid>")
    @login_required
    def api_payment(payid):
        pay = own_payment(payid)
        if pay["status"] == "pending" and pay["method"] == "mpesa" and mp_mode() == "live":
            age = time.time() - pay["created"]
            if age > 12 and pay["checkout_id"]:     # callback may not reach a local server: ask M-Pesa directly
                try:
                    r = stk_query(pay["checkout_id"])
                    code = str(r.get("ResultCode", ""))
                    if code == "0":
                        mark_paid(pay, "(see your M-Pesa SMS)")
                    elif code:
                        mark_failed(pay, r.get("ResultDesc"))
                except Exception:
                    pass
            if age > 600:
                mark_failed(pay, "No answer from the phone")
            pay = q("SELECT * FROM payments WHERE id=?", (payid,), one=True)
        return jsonify(status=pay["status"], receipt=pay["receipt"] or "", desc=pay["note"] or "")

    # ---------- receipts and invoices ----------
    @app.route("/invoice/payment/<int:payid>")
    @login_required
    def invoice_payment(payid):
        pay = own_payment(payid)
        u = q("SELECT username,email FROM users WHERE id=?", (pay["user_id"],), one=True)
        return render_template("invoice.html", mode="receipt", pay=pay, buyer=u, lines=[(label_of(pay), pay["amount"])],
                               total=pay["amount"], paid=pay["amount"] if pay["status"] == "paid" else 0, number=pay["id"])

    @app.route("/invoice/order/<int:oid>")
    @login_required
    def invoice_order(oid):
        o = q("SELECT o.*, p.title ptitle, p.version FROM orders o JOIN projects p ON p.id=o.project_id WHERE o.id=?", (oid,), one=True) or abort(404)
        if not g.user["is_admin"] and o["user_id"] != g.user["id"]:
            abort(403)
        ms = q("SELECT * FROM milestones WHERE order_id=? ORDER BY position,id", (oid,))
        lines = [(f"{m['title']}" + (f" (due {m['due']})" if m["due"] else ""), m["amount"]) for m in ms] or [(o["title"], o["quote"] or 0)]
        buyer = q("SELECT username,email FROM users WHERE id=?", (o["user_id"],), one=True)
        paid = sum(m["amount"] for m in ms if m["status"] == "paid")
        return render_template("invoice.html", mode="order", o=o, buyer=buyer, lines=lines, ms=ms,
                               total=sum(a for _, a in lines), paid=paid, number=o["id"])

    # ---------- order detail, attachments ----------
    def own_order(oid):
        o = q("""SELECT o.*, p.title ptitle, p.version, u.username, u.email FROM orders o JOIN projects p ON p.id=o.project_id
                 JOIN users u ON u.id=o.user_id WHERE o.id=?""", (oid,), one=True) or abort(404)
        if not g.user["is_admin"] and o["user_id"] != g.user["id"]:
            abort(403)
        return o

    @app.route("/orders/<int:oid>")
    @login_required
    def order_detail(oid):
        o = own_order(oid)
        ms = q("SELECT * FROM milestones WHERE order_id=? ORDER BY position,id", (oid,))
        files = q("SELECT f.*, u.is_admin FROM order_files f JOIN users u ON u.id=f.user_id WHERE f.order_id=? ORDER BY f.id", (oid,))
        pays = q("SELECT * FROM payments WHERE order_id=? ORDER BY id DESC", (oid,))
        return render_template("order.html", o=o, ms=ms, files=files, pays=pays, paid=sum(m["amount"] for m in ms if m["status"] == "paid"),
                               total=sum(m["amount"] for m in ms))

    @app.route("/orders/<int:oid>/files", methods=["POST"])
    @login_required
    def order_upload(oid):
        own_order(oid)
        saved, skipped = save_order_files(oid, request.files.getlist("files"))
        flash(f"{saved} file(s) added." + (f" {skipped} skipped: allowed types only, 15 MB each, 10 per order." if skipped else ""))
        return redirect(url_for("order_detail", oid=oid) + "#files")

    @app.route("/orders/<int:oid>/files/<int:fid>")
    @login_required
    def order_file(oid, fid):
        own_order(oid)
        r = q("SELECT * FROM order_files WHERE id=? AND order_id=?", (fid, oid), one=True) or abort(404)
        return send_from_directory(ORDERFILES, r["filename"], as_attachment=True, download_name=r["name"])

    # ---------- admin: milestones and the payments tab ----------
    def admin_orders(f, act):
        if act == "ms_add":
            o = q("SELECT id FROM orders WHERE id=?", (f.get("order_id"),), one=True)
            try:
                amount = max(0, int(f.get("amount") or 0))
            except ValueError:
                amount = 0
            if o and f.get("title", "").strip():
                pos = count(f"SELECT COUNT(*) FROM milestones WHERE order_id={int(o['id'])}")
                run("INSERT INTO milestones(order_id,title,amount,due,position) VALUES(?,?,?,?,?)", (o["id"], f["title"].strip()[:80], amount, f.get("due", "").strip()[:40], pos))
                flash("Stage added.")
            else:
                flash("A stage needs a title.")
        elif act == "ms_split":
            o = q("SELECT * FROM orders WHERE id=?", (f.get("order_id"),), one=True)
            if not o or not o["quote"]:
                flash("Set a quotation first, then split it into stages.")
            elif count(f"SELECT COUNT(*) FROM milestones WHERE order_id={int(o['id'])}"):
                flash("This order already has stages. Delete them first to split again.")
            else:
                a = round(o["quote"] * 0.3); b = round(o["quote"] * 0.4)
                for i, (t, amt) in enumerate((("Deposit (30%)", a), ("Design and build (40%)", b), ("Delivery (30%)", o["quote"] - a - b))):
                    run("INSERT INTO milestones(order_id,title,amount,position) VALUES(?,?,?,?)", (o["id"], t, amt, i))
                notify(o["user_id"], f"Your order \"{o['title']}\" now has payment stages. Open it to see them and pay with M-Pesa.",
                       "Payment stages for your order", f"/orders/{o['id']}")
                flash("Quotation split into deposit, build and delivery stages. The client was notified.")
        elif act == "ms_paid":
            m = q("SELECT m.*, o.user_id FROM milestones m JOIN orders o ON o.id=m.order_id WHERE m.id=?", (f.get("id"),), one=True)
            if m and m["status"] != "paid":
                cur = db().execute("INSERT INTO payments(user_id,kind,order_id,milestone_id,amount,method,status,receipt,created,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                   (m["user_id"], "milestone", m["order_id"], m["id"], m["amount"], "manual", "pending", "", time.time(), "recorded by admin"))
                db().commit()
                mark_paid(q("SELECT * FROM payments WHERE id=?", (cur.lastrowid,), one=True), f.get("receipt", "").strip()[:40] or "manual")
                flash("Payment recorded and the client was sent a receipt.")
        elif act == "ms_delete":
            run("DELETE FROM milestones WHERE id=? AND status!='paid'", (f.get("id"),)); flash("Stage removed (paid stages are kept).")
        else:
            return False
        return True
    ADMIN_POST.setdefault("orders", []).append(admin_orders)

    def orders_data():
        ms, files = {}, {}
        for m in q("SELECT * FROM milestones ORDER BY position,id"):
            ms.setdefault(m["order_id"], []).append(m)
        for fl in q("SELECT * FROM order_files ORDER BY id"):
            files.setdefault(fl["order_id"], []).append(fl)
        return dict(ms=ms, ofiles=files)
    ADMIN_DATA["orders"] = orders_data

    def payments_data():
        rows = q("""SELECT y.*, u.username, p.title ptitle, m.title mtitle, o.title otitle FROM payments y
                    LEFT JOIN users u ON u.id=y.user_id LEFT JOIN projects p ON p.id=y.project_id
                    LEFT JOIN milestones m ON m.id=y.milestone_id LEFT JOIN orders o ON o.id=y.order_id ORDER BY y.id DESC LIMIT 300""")
        tot = q("SELECT COALESCE(SUM(amount),0) s, COUNT(*) n FROM payments WHERE status='paid'", one=True)
        return dict(pays=rows, paid_total=tot["s"], paid_n=tot["n"])
    ADMIN_DATA["payments"] = payments_data
