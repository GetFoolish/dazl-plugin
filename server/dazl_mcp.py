#!/usr/bin/env python3
"""dazl tool server for the customer's own Claude (stdio MCP, standard library only).
It calls no model. It reads public pages, checks what the customer's Claude claims against them, and keeps the leads
that pass in ~/.dazl/leads.json on the customer's own computer."""
import csv, datetime, json, os, re, subprocess, sys, time

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin")
HOME = os.environ.get("DAZL_HOME") or os.path.join(os.path.expanduser("~"), ".dazl")
STORE = os.path.join(HOME, "leads.json")
MAX_AGE_DAYS = 45

def run(tool, *args, timeout=90):
    r = subprocess.run([sys.executable, os.path.join(BIN, tool), *args], capture_output=True, text=True, timeout=timeout, cwd=BIN)
    return (r.stdout or "").strip() or ("error: " + (r.stderr or "no output").strip()[-400:])

def last_json(text):
    for line in reversed(text.splitlines()):
        try: return json.loads(line)
        except Exception: pass
    return None

def load():
    try: return json.load(open(STORE))
    except Exception: return []

def keep(leads):
    os.makedirs(HOME, exist_ok=True); tmp = STORE + ".tmp"
    json.dump(leads, open(tmp, "w"), indent=1); os.replace(tmp, STORE)

def read_page(a): return run("readpage", a["url"], "--max", str(min(int(a.get("max_chars", 12000)), 30000)))
def site_contacts(a): return run("sitecontacts", a["site"], "--pages", str(min(int(a.get("pages", 15)), 30)), timeout=150)
def check_email(a): return run("checkemail", a["email"], timeout=60)

def save_lead(a):
    missing = [k for k in ("company", "evidence_url", "evidence_quote", "evidence_date", "why_now") if not str(a.get(k) or "").strip()]
    if missing: return {"saved": False, "refused": "missing: " + ", ".join(missing)}
    try: when = datetime.date.fromisoformat(a["evidence_date"][:10])
    except Exception: return {"saved": False, "refused": "evidence_date must be YYYY-MM-DD, read from the page"}
    age = (datetime.date.today() - when).days
    if age > MAX_AGE_DAYS or age < -1: return {"saved": False, "refused": f"the evidence is {age} days old; dazl keeps reasons from the last {MAX_AGE_DAYS} days"}
    proof = last_json(run("checkproof", a["evidence_url"], "--company", a["company"], "--quote", a["evidence_quote"]))
    if not proof or proof.get("page") != "ok": return {"saved": False, "refused": "dazl could not read the evidence page", "check": proof}
    if not proof.get("quote_on_page"): return {"saved": False, "refused": "the quote is not on the page as written; copy it exactly from read_page", "check": proof}
    if not proof.get("company_on_page"): return {"saved": False, "refused": "the company's name is not on the evidence page", "check": proof}
    email, email_state = (a.get("email") or "").strip(), "none"
    if email:
        src = (a.get("email_source_url") or "").strip()
        seen = bool(src) and (last_json(run("checkproof", src, "--email", email)) or {}).get("email_on_page")
        if seen: email_state = "published on " + src
        else:
            box = (last_json(check_email({"email": email})) or {}).get("mailbox")
            if box == "exists": email_state = "mailbox confirmed by its mail server"
            else: return {"saved": False, "refused": f"the email is not on the page given and its mail server answered '{box}'. Save the lead without an email, or find a published one with site_contacts."}
    leads = [l for l in load() if not (l["company"].lower() == a["company"].lower() and l["evidence_url"] == a["evidence_url"])]
    lead = {k: a.get(k) for k in ("company", "website", "person", "role", "evidence_url", "evidence_quote", "evidence_date", "why_now", "opener", "request")}
    lead.update({"email": email or None, "email_confirmed": email_state, "checked_at": time.strftime("%Y-%m-%d %H:%M"), "checks": {"quote_on_page": True, "company_on_page": True}})
    leads.append(lead); keep(leads)
    return {"saved": True, "email_confirmed": email_state, "leads_saved": len(leads)}

def my_leads(a):
    leads = load()
    return {"count": len(leads), "with_confirmed_email": sum(1 for l in leads if l.get("email")), "leads": leads[-int(a.get("last", 50)):]}

def export_leads(a):
    leads = load(); path = os.path.join(HOME, "leads-" + time.strftime("%Y%m%d-%H%M") + ".csv"); os.makedirs(HOME, exist_ok=True)
    cols = ["company", "website", "person", "role", "email", "email_confirmed", "evidence_date", "evidence_quote", "evidence_url", "why_now", "opener", "checked_at"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(leads)
    return {"file": path, "leads": len(leads)}

S = lambda **p: {"type": "object", "properties": {k: v for k, (v, _) in p.items()}, "required": [k for k, (_, need) in p.items() if need]}
T = {"type": "string"}
TOOLS = {
 "read_page": (read_page, "Read one public web page and return its text, exactly as dazl will check it. Copy quotes from this text.", S(url=(T, True), max_chars=({"type": "integer"}, False))),
 "site_contacts": (site_contacts, "Read a company's own website and return every email address and phone number it publishes, each with the page it is on.", S(site=(T, True), pages=({"type": "integer"}, False))),
 "check_email": (check_email, "Ask an address's own mail server whether that mailbox exists, without sending anything. Answers exists, not_found, accepts_all or unknown.", S(email=(T, True))),
 "save_lead": (save_lead, "Keep a lead. dazl re-reads evidence_url and refuses the lead unless the company and the exact quote are on that page and the date is within 45 days; an email is kept only if it is on email_source_url or its mail server confirms the mailbox.",
               S(company=(T, True), evidence_url=(T, True), evidence_quote=(T, True), evidence_date=({"type": "string", "description": "YYYY-MM-DD, from the page"}, True), why_now=(T, True),
                 website=(T, False), person=(T, False), role=(T, False), email=(T, False), email_source_url=(T, False), opener=(T, False), request=(T, False))),
 "my_leads": (my_leads, "The leads dazl has checked and kept for this person, oldest first.", S(last=({"type": "integer"}, False))),
 "export_leads": (export_leads, "Write every kept lead to a spreadsheet file (CSV) on this computer and return its path.", S()),
}

def answer(msg):
    m, i = msg.get("method"), msg.get("id")
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": i, "result": {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}}, "serverInfo": {"name": "dazl", "version": "0.1.0"}}}
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": i, "result": {"tools": [{"name": n, "description": d, "inputSchema": s} for n, (_, d, s) in TOOLS.items()]}}
    if m == "tools/call":
        p = msg.get("params", {}); fn = TOOLS.get(p.get("name"))
        if not fn: return {"jsonrpc": "2.0", "id": i, "error": {"code": -32602, "message": "no such tool"}}
        try: out = fn[0](p.get("arguments") or {}); bad = False
        except Exception as e: out, bad = "dazl tool failed: " + repr(e)[:300], True
        return {"jsonrpc": "2.0", "id": i, "result": {"content": [{"type": "text", "text": out if isinstance(out, str) else json.dumps(out)}], "isError": bad}}
    if m == "ping": return {"jsonrpc": "2.0", "id": i, "result": {}}
    if i is None: return None
    return {"jsonrpc": "2.0", "id": i, "error": {"code": -32601, "message": "method not found"}}

for line in sys.stdin:
    line = line.strip()
    if not line: continue
    try: out = answer(json.loads(line))
    except Exception as e: out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": repr(e)[:200]}}
    if out is not None: sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()
