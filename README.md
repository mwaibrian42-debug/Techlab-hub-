# Techlab Hub website (Flask)
    pip install -r requirements.txt
    python app.py        # http://127.0.0.1:5000
Admin: log in at /login with the admin credentials (any account type choice works for admin), then change them under Admin > Account.
Before going live: set SECRET_KEY, change the admin password, serve with gunicorn/waitress behind HTTPS.

## Account types
Everyone picks Developer, Client or Visitor when registering and again when logging in (must match the account).
- Developer: join free and incomplete projects, see who is on the team, download/view source code.
- Client: buy, ask for demos, review and comment.
- Visitor: browse, review and comment.
Admin > Users can change anyone's account type.

## Project types (set in Admin > Projects)
Complete (for sale), Incomplete (open to join), Free, Sold.
Source code archives are stored in private/source (not public) and only served to developer accounts.

## Terms and conditions
Edit in Admin > Terms. Shown at /terms and accepted at registration. Have a lawyer review the starter text.

## Events and chat groups (developers)
Admin > Events: create events (meetup, workshop, hackathon...) with date, place and link. Existing developers get a chat notification. Developers RSVP at /events.
Admin > Chat groups: create groups. Developers join at /groups and post messages, projects or ideas (with an optional link). Admin can open any group and delete posts.

## Versions and custom orders
In Admin > Projects set a **Version** (1.0, 2.0...) and optionally **Builds on** (the version 1 product it extends).
Version 2 and above shows "Custom orders open": client accounts describe the website, app or software they want, linked to that product.
Admin > Orders: set a status and a quotation, the client is notified in chat. Clients track orders at /orders.

## Responsive
The header collapses into a menu button below 980px; layouts, tabs, chat and forms adapt from phones to wide screens.

---
# Version 3: what was added

## Settings (environment variables)
Set these before `python app.py` (or in your hosting panel). Everything is optional; the site works without them.

| Variable | What it does |
|---|---|
| `SECRET_KEY` | Signs login sessions. If you do not set it, a random key is created once in `private/secret.key`. |
| `SITE_URL` | Your public address, e.g. `https://techlabhub.co.ke`. Used in emails, the sitemap and M-Pesa callbacks. |
| `HTTPS=1` | Marks cookies secure and sends HSTS. Use it when the site is served over https. |
| `TRUST_PROXY=1` | Use when the site is behind nginx or a hosting proxy, so rate limits see the real visitor IP. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | Turns on email: password reset, email verification, order, payment and event notifications. Gmail: `smtp.gmail.com`, port 587, an app password. |
| `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY` | Turns on M-Pesa STK Push (Safaricom Daraja). |
| `MPESA_ENV=production` | Use the live Safaricom servers. Default is the sandbox. |
| `MPESA_TYPE=CustomerBuyGoodsOnline` | Only if you use a Till number. Then also set `MPESA_PARTYB` to the till. Default is Paybill. |
| `MPESA_MOCK=1` | Test mode: payments succeed instantly with a fake receipt, no money moves. Good for trying the flow. |

M-Pesa needs `SITE_URL` to be a public https address so Safaricom can reach `/api/mpesa/callback/<secret>`. On a local computer the page still confirms payments by asking M-Pesa directly after a few seconds.
Check the setup in **Admin > Tools**.

## Security
Forms and requests are CSRF protected, logins are rate limited (6 wrong tries per username or 12 per network in 15 minutes), sessions are renewed on login, security headers are sent, and file uploads are checked. "Forgot password?" and email verification work once SMTP is set (without SMTP, use **Admin > Users > Reset link** and send the link on WhatsApp). **Change the default admin password**, the admin page warns you until you do.
Backups: **Admin > Tools > Download full backup**, or run `python3 backup.py` from cron every night (keeps the newest 14 in `backups/`).

## Money
- Clients pay products and order stages with M-Pesa; every payment gets a receipt (`/invoice/payment/<id>`) and every order an invoice (`/invoice/order/<id>`), printable as PDF.
- **Admin > Orders**: set a quotation, press **Split quote 30 / 40 / 30** (deposit, build, delivery) or add your own stages. Mark cash or bank payments as paid by hand.
- Clients attach files to orders and follow progress at `/orders/<id>`. Clients, and you, get chat and email notifications. Each order with a phone number has a WhatsApp button for you.
- WhatsApp messages are links you tap (click-to-chat). Sending WhatsApp messages automatically needs the paid WhatsApp Business API, which is not included.

## Developers
Profiles (`/profile`, `/u/<name>`, `/developers`), a task board on every project they joined (`/projects/<id>/board`, admin can sync progress), replies and reactions in chat groups, instant live chat (server-sent events), events with seat limits, Google Calendar and .ics links, recordings and 24 hour / 1 hour reminders. Moderators (Admin > Users > Make moderator) can delete reviews, posts and replies.
For production run with threads, for example: `gunicorn -k gthread --workers 2 --threads 50 app:app`. The live updates keep one connection open per person.

## Products and growth
Changelog per version, demo video (YouTube/Vimeo link or upload), free downloads for logged-in users, **Notify me** (saved products, `/saved`), photo gallery arrows and swipe, a dashboard on the admin home (visits, orders, money, top products), CSV export of orders, users, payments and more, a blog and case studies (`/blog`, **Admin > Blog**), sitemap and robots, share previews and product structured data, Kiswahili (the SW button in the top bar; public pages and main buttons), and an installable app (Install app in the footer; needs https).

---
# Version 4: what was added

## Clients only see complete projects on sale
Client accounts see only complete projects that are for sale: the Incomplete, Free and Sold pages and tabs are hidden, and those project pages return "not found". A client can still open a product they already ordered, even after it is marked sold. Visitors, learners, developers and the admin see everything as before.

## New account type: Learner (upcoming developer)
Choose **Learner** when registering or logging in. Learners are developer-like: they see incomplete and free projects, see who is on a team, join projects, use Events, Groups and task boards, and can read the source code of **free** projects. Paid products' source code stays developer-only. Admin > Users can change anyone's type.

## Learn (for learners, developers and the admin)
- `/learn`: choose **Python**, **JavaScript** or **HTML & CSS**. 17 short lessons, each with a task. Press **Check my answer**: it is marked done only when the program prints the expected output (or the page contains the required HTML), and your progress is saved per language and overall.
- A code editor with syntax colours (`/learn/ide/<language>`): **Run**, **Stop**, **Reset**, **Save** (up to 50 projects per learner). Python runs with Pyodide and JavaScript in a Web Worker, **inside the learner's own browser** (never on your server). HTML & CSS shows a live preview. Runs are stopped after 10 seconds. The first Python run downloads the Python runner (a few MB, needs internet).
- `/learn/ideas`: 12 project ideas that open in the editor, plus **Give me an idea** from the AI.
- `/learn/tools`: editors, tutorials and references, plus a cheat sheet on each language page.
- **AI tutor** in every editor: Explain my code, Fix my error, Give me a hint, What next?, or ask anything. It teaches and hints rather than handing over answers.
- To add lessons or ideas, edit `learn_content.py`. Admin > **Learning** shows learner stats and lets you add tool/material links.

## Turn on the AI tutor
| Variable | What it does |
|---|---|
| `ANTHROPIC_API_KEY` | Your key from console.anthropic.com. Without it the editor works, and the AI buttons say it is not set up. |
| `ANTHROPIC_MODEL` | Optional. Default `claude-haiku-5-5` (fast and low cost). Use `claude-sonnet-5-5` for stronger answers. |

Each learner gets 40 AI questions per hour to keep costs predictable. You pay Anthropic for usage.

## Footer, partners and legal pages (Admin > Partners, Admin > Footer & legal)
- Partners: name, logo, website and description. Logos show in a strip above the footer and on /partners.
- Footer & legal: about text, copyright line ({year} = current year), address, extra footer links, cookie notice (on/off and wording), privacy policy (/privacy) and cookie policy (/cookies). Terms stay in Admin > Terms.
- The starter legal texts should be reviewed by a lawyer.

## AI tutor (Claude)
Admin > Learning > "AI tutor powered by Claude": paste your API key, choose the model and the hourly limit per learner, then Save. Use "Test connection" to check it. The ANTHROPIC_API_KEY environment variable still works as a fallback. The saved key lives in the database (and so in backups): keep both private.
