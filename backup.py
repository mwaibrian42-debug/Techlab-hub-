"""Stand-alone backup. Run it from cron, for example every night:
    0 2 * * *  cd /path/to/techlab && python3 backup.py
Writes backups/techlab-YYYYmmdd-HHMM.zip (database + uploads + private files) and keeps the newest 14."""
import os, sqlite3, time, zipfile
BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "backups")
os.makedirs(OUT, exist_ok=True)
stamp = time.strftime("%Y%m%d-%H%M")
snap, target = os.path.join(OUT, "_snap.db"), os.path.join(OUT, f"techlab-{stamp}.zip")
src, dst = sqlite3.connect(os.path.join(BASE, "techlab.db")), sqlite3.connect(snap)
src.backup(dst); dst.close(); src.close()
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(snap, "techlab.db")
    for rel in ("static/uploads", "private/source", "private/orders", "private/downloads"):
        folder = os.path.join(BASE, rel)
        for root, _, files in os.walk(folder):
            for fn in files:
                p = os.path.join(root, fn)
                z.write(p, os.path.relpath(p, BASE))
os.remove(snap)
for old in sorted(f for f in os.listdir(OUT) if f.endswith(".zip"))[:-14]:
    os.remove(os.path.join(OUT, old))
print("Backup written:", target)
