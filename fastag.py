"""FASTag toll plaza simulator (stdlib only).

Run:  python fastag.py          interactive menu
      python fastag.py --demo   scripted demo
"""
import sqlite3
import sys
import uuid
from datetime import datetime, timedelta

DB = "fastag.db"
MIN_BALANCE = 0          # tag is rejected if balance < toll
RETURN_WINDOW_H = 24     # return-journey discount window
RETURN_DISCOUNT = 0.5    # 50% off on return within window

# vehicle class -> (description, one-way toll in INR)
RATES = {
    "CAR": ("Car / Jeep / Van", 85),
    "LCV": ("Light commercial vehicle", 140),
    "BUS": ("Bus / Truck (2 axle)", 290),
    "TRUCK3": ("3-axle commercial", 315),
    "HCM": ("Heavy construction machinery", 455),
    "OSV": ("Oversized vehicle (7+ axle)", 555),
}


def connect():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS tags(
        tag_id TEXT PRIMARY KEY, plate TEXT UNIQUE, owner TEXT,
        vclass TEXT, balance REAL, blacklisted INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS txns(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, tag_id TEXT,
        plaza TEXT, kind TEXT, amount REAL, balance_after REAL, note TEXT);
    """)
    return con


def log(con, tag, plaza, kind, amount, bal, note=""):
    con.execute("INSERT INTO txns(ts,tag_id,plaza,kind,amount,balance_after,note)"
                " VALUES(?,?,?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), tag, plaza, kind, amount, bal, note))
    con.commit()


def issue_tag(con, plate, owner, vclass, opening=0.0):
    vclass = vclass.upper()
    if vclass not in RATES:
        raise ValueError(f"Unknown vehicle class {vclass}. Choose from {list(RATES)}")
    plate = plate.upper().replace(" ", "")
    tag_id = "TAG" + uuid.uuid4().hex[:10].upper()
    try:
        con.execute("INSERT INTO tags(tag_id,plate,owner,vclass,balance) VALUES(?,?,?,?,?)",
                    (tag_id, plate, owner, vclass, opening))
    except sqlite3.IntegrityError:
        raise ValueError(f"A tag already exists for {plate}")
    log(con, tag_id, "-", "ISSUE", opening, opening, f"{owner} {vclass}")
    return tag_id


def recharge(con, tag_id, amount):
    if amount <= 0:
        raise ValueError("Recharge amount must be positive")
    t = get_tag(con, tag_id)
    new = t["balance"] + amount
    con.execute("UPDATE tags SET balance=? WHERE tag_id=?", (new, tag_id))
    log(con, tag_id, "-", "RECHARGE", amount, new)
    return new


def get_tag(con, tag_id):
    t = con.execute("SELECT * FROM tags WHERE tag_id=? OR plate=?",
                    (tag_id, tag_id.upper().replace(" ", ""))).fetchone()
    if not t:
        raise ValueError(f"No tag found for '{tag_id}'")
    return t


def toll_for(con, tag, plaza):
    """Base toll, with return-journey discount if a toll was paid here recently."""
    base = RATES[tag["vclass"]][1]
    since = (datetime.now() - timedelta(hours=RETURN_WINDOW_H)).isoformat(timespec="seconds")
    last = con.execute("SELECT note FROM txns WHERE tag_id=? AND plaza=? AND kind='TOLL' AND ts>=?"
                       " ORDER BY id DESC LIMIT 1", (tag["tag_id"], plaza, since)).fetchone()
    # discount only if the latest recent toll here was a full-price (outbound) trip
    if last and last["note"] != "return journey":
        return base * RETURN_DISCOUNT, "return journey"
    return base, ""


def pass_vehicle(con, plaza, tag_id, detected_class=None):
    """Simulate a vehicle reaching the barrier. Returns (open_barrier, message)."""
    try:
        tag = get_tag(con, tag_id)
    except ValueError as e:
        return False, f"BARRIER CLOSED - {e}. Divert to cash lane."
    if tag["blacklisted"]:
        return False, f"BARRIER CLOSED - tag {tag['tag_id']} is blacklisted."
    if detected_class and detected_class.upper() != tag["vclass"]:
        log(con, tag["tag_id"], plaza, "MISMATCH", 0, tag["balance"],
            f"tag={tag['vclass']} lane={detected_class.upper()}")
        return False, (f"BARRIER CLOSED - class mismatch (tag {tag['vclass']}, "
                       f"detected {detected_class.upper()}). Manual check.")
    amount, note = toll_for(con, tag, plaza)
    if tag["balance"] - amount < MIN_BALANCE:
        log(con, tag["tag_id"], plaza, "DECLINED", amount, tag["balance"], "low balance")
        return False, (f"BARRIER CLOSED - insufficient balance "
                       f"(Rs {tag['balance']:.2f}, toll Rs {amount:.2f}). Please recharge.")
    new = tag["balance"] - amount
    con.execute("UPDATE tags SET balance=? WHERE tag_id=?", (new, tag["tag_id"]))
    log(con, tag["tag_id"], plaza, "TOLL", amount, new, note)
    msg = f"BARRIER OPEN - {tag['plate']} charged Rs {amount:.2f}"
    msg += f" ({note})" if note else ""
    msg += f". Balance Rs {new:.2f}"
    if new < 100:
        msg += "  [LOW BALANCE ALERT]"
    return True, msg


def statement(con, tag_id, n=10):
    t = get_tag(con, tag_id)
    rows = con.execute("SELECT * FROM txns WHERE tag_id=? ORDER BY id DESC LIMIT ?",
                       (t["tag_id"], n)).fetchall()
    print(f"\nStatement for {t['plate']} ({t['owner']}) - {t['tag_id']}  Balance Rs {t['balance']:.2f}")
    for r in rows:
        print(f"  {r['ts']}  {r['kind']:<9} {r['plaza']:<12} Rs {r['amount']:>7.2f}  "
              f"bal {r['balance_after']:>8.2f}  {r['note'] or ''}")


def plaza_report(con):
    rows = con.execute("SELECT plaza, COUNT(*) n, SUM(amount) tot FROM txns "
                       "WHERE kind='TOLL' GROUP BY plaza").fetchall()
    print("\nPlaza collection report")
    for r in rows:
        print(f"  {r['plaza']:<14} vehicles {r['n']:<4} collected Rs {r['tot']:.2f}")
    if not rows:
        print("  (no tolls collected yet)")


def demo(con):
    plaza = "NH48-Kherki"
    print("Rates:", {k: v[1] for k, v in RATES.items()})
    car = issue_tag(con, "DL 8C AB 1234", "Asha", "CAR", 200)
    trk = issue_tag(con, "HR 55 XY 9876", "Ravi Transport", "BUS", 250)
    print("\n-- Car passes, then returns (discount) --")
    print(pass_vehicle(con, plaza, car)[1])
    print(pass_vehicle(con, plaza, car)[1])
    print("\n-- Car out of funds --")
    print(pass_vehicle(con, plaza, car)[1])
    recharge(con, car, 500)
    print(pass_vehicle(con, "NH44-Panipat", car)[1])
    print("\n-- Truck in wrong (car) lane, then correct, then blacklisted --")
    print(pass_vehicle(con, plaza, trk, detected_class="CAR")[1])
    print(pass_vehicle(con, plaza, trk, detected_class="BUS")[1])
    con.execute("UPDATE tags SET blacklisted=1 WHERE tag_id=?", (trk,))
    print(pass_vehicle(con, plaza, trk)[1])
    print(pass_vehicle(con, plaza, "UNKNOWN123")[1])
    statement(con, car)
    plaza_report(con)


def menu(con):
    plaza = input("Plaza name [NH48-Kherki]: ").strip() or "NH48-Kherki"
    while True:
        print("\n1 Issue tag  2 Recharge  3 Pass vehicle  4 Statement  "
              "5 Blacklist/unblacklist  6 Plaza report  7 Rates  0 Exit")
        c = input("> ").strip()
        try:
            if c == "1":
                print("Tag ID:", issue_tag(con, input("Plate: "), input("Owner: "),
                                           input(f"Class {list(RATES)}: "),
                                           float(input("Opening balance: ") or 0)))
            elif c == "2":
                print("New balance: Rs %.2f" % recharge(con, input("Tag ID or plate: "),
                                                         float(input("Amount: "))))
            elif c == "3":
                print(pass_vehicle(con, plaza, input("Tag ID or plate: "))[1])
            elif c == "4":
                statement(con, input("Tag ID or plate: "))
            elif c == "5":
                t = get_tag(con, input("Tag ID or plate: "))
                con.execute("UPDATE tags SET blacklisted=? WHERE tag_id=?",
                            (0 if t["blacklisted"] else 1, t["tag_id"]))
                print("Blacklisted" if not t["blacklisted"] else "Unblacklisted")
            elif c == "6":
                plaza_report(con)
            elif c == "7":
                for k, (d, r) in RATES.items():
                    print(f"  {k:<7} {d:<32} Rs {r}")
            elif c == "0":
                break
        except (ValueError, EOFError) as e:
            print("Error:", e)


if __name__ == "__main__":
    if "--demo" in sys.argv:
        DB = ":memory:"
        demo(connect())
    else:
        menu(connect())
