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
    try: leads = json.load(open(STORE))
    except Exception: return []
    for i, l in enumerate(leads): l.setdefault("id", "old%d" % i); l.setdefault("review", None)
    return leads

def keep(leads):
    os.makedirs(HOME, exist_ok=True); tmp = STORE + ".tmp"
    json.dump(leads, open(tmp, "w"), indent=1); os.replace(tmp, STORE)

def read_page(a):
    """The article, not the site's menus: text starts a few lines above the first real paragraph. With find, only the
    passages around those words."""
    raw = run("readpage", a["url"], "--max", "80000"); limit = min(int(a.get("max_chars", 8000)), 30000)
    head, _, body = raw.partition("\n"); lines = body.split("\n")
    if not head.startswith("[readpage] status=ok"):
        data = data_text(a["url"])
        if data: return "[dazl] read as data, " + str(len(data)) + " characters\n" + data[:min(int(a.get("max_chars", 8000)), 30000)]
        return raw + "  (dazl could not read this page; use another source for this fact)"
    find = (a.get("find") or "").strip()
    if find:
        hits = [i for i, l in enumerate(lines) if find.lower() in l.lower()][:6]
        if not hits: return head + f"\n'{find}' is not on this page."
        return head + "\n" + "\n...\n".join("\n".join(lines[max(0, i - 3):i + 4]) for i in hits)[:limit]
    first = next((i for i, l in enumerate(lines) if i > 0 and len(l.strip()) >= 160), 0)
    start = max(0, first - 12)
    title = lines[0].strip() if lines else ""
    return (head + "\n" + (title + "\n[menus skipped]\n" if start else "") + "\n".join(lines[start:]))[:limit]

def site_contacts(a):
    out = run("sitecontacts", a["site"], "--pages", str(min(int(a.get("pages", 15)), 30)), timeout=150)
    if '"pages_read": 0' in out: out += "\nNo page could be read: the site refuses automated readers or the address is wrong. Try the exact address with www, or read its contact page with read_page."
    return out

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
def date_spellings(d):
    """How a page may print this date."""
    m, mon, day, y = MONTHS[d.month - 1], MONTHS[d.month - 1][:3], d.day, d.year
    out = []
    for name in (m, mon, mon + ".") + (("Sept", "Sept.") if d.month == 9 else ()):
        out += [f"{name} {day}, {y}", f"{name} {day} {y}", f"{day} {name} {y}", f"{day} {name}, {y}", f"{name} {day:02d}, {y}", f"{day:02d} {name} {y}",
                f"{name} {day}th, {y}", f"{name} {day}st, {y}", f"{name} {day}nd, {y}", f"{name} {day}rd, {y}"]
    return out + [d.isoformat(), f"{d.month}/{day}/{y}", f"{day}/{d.month}/{y}", f"{d.month:02d}/{day:02d}/{y}", f"{day:02d}/{d.month:02d}/{y}", f"{day:02d}.{d.month:02d}.{y}", f"{y}/{d.month:02d}/{day:02d}"]

# A reason to buy is an event. The quoted sentence must itself contain a word of the kind of event claimed, so a
# sentence that merely mentions the company cannot stand as the reason. Word stems, matched without regard to case.
SIGNS = {
 "opening": ["open", "launch", "debut", "new location", "new office", "new clinic", "new store", "new branch", "new outlet", "new plant", "new facility", "new site", "coming soon", "unveil", "inaugurat", "break ground", "broke ground", "groundbreaking"],
 "expanding": ["expan", "grow", "add ", "adding", "second location", "third location", "larger space", "new location", "scal", "double", "extend", "franchis"],
 "moving": ["mov", "relocat", "new home", "new address", "new premises", "new space", "larger space"],
 "hiring": ["hir", "recruit", "join", "appoint", "named", "names ", "promot", "seeking", "looking for", "vacanc", "position", "role", "welcom", "apply", "career", "job"],
 "funding": ["rais", "fund", "invest", "round", "seed", "series ", "financ", "capital", "grant", "backed", "valuation"],
 "acquisition": ["acqui", "merg", "bought", "buy", "purchas", "takeover", "partner"],
 "tender": ["tender", "rfp", "request for proposal", "bid", "procure", "solicitation", "contract notice", "invitation to"],
 "request": ["looking for", "need", "recommend", "anyone know", "seeking", "help with", "advice", "who can", "wanted", "require"],
 "plan": ["plan", "will ", "intend", "aim", "set to", "expect", "announc", "strategy", "roadmap", "upcoming", "next year", "to build", "to launch"],
 "problem": ["complain", "issue", "problem", "fail", "outage", "recall", "fine", "violation", "lawsuit", "breach", "delay", "struggl", "shortage"],
}

def on_page(url, texts):
    """Which of these texts are literally on the page (dazl's proof check), or None when the page cannot be read."""
    args = [url]
    for t in texts: args += ["--has", t]
    r = last_json(run("checkproof", *args))
    return None if not r or r.get("page") != "ok" else r.get("has", {})
def check_email(a): return run("checkemail", a["email"], timeout=60)

def save_lead(a):
    missing = [k for k in ("company", "evidence_url", "evidence_quote", "evidence_date", "why_now") if not str(a.get(k) or "").strip()]
    if missing: return {"saved": False, "refused": "missing: " + ", ".join(missing)}
    try: when = datetime.date.fromisoformat(a["evidence_date"][:10])
    except Exception: return {"saved": False, "refused": "evidence_date must be YYYY-MM-DD, read from the page"}
    age = (datetime.date.today() - when).days
    if age > MAX_AGE_DAYS or age < -1: return {"saved": False, "refused": f"the evidence is {age} days old; dazl keeps reasons from the last {MAX_AGE_DAYS} days"}
    quote = " ".join(a["evidence_quote"].split())
    if len(quote.split()) < 8 or len(quote) < 40: return {"saved": False, "refused": "the quote must be the full sentence that states the reason (at least 8 words), copied from the page"}
    sign = (a.get("sign") or "").strip().lower()
    if sign not in SIGNS: return {"saved": False, "refused": "say what kind of reason this is in sign: " + ", ".join(SIGNS)}
    if not any(w in quote.lower() for w in SIGNS[sign]):
        return {"saved": False, "refused": f"the quoted sentence does not itself state a reason of the kind '{sign}'. Quote the sentence on the page that says it happened or will happen; a sentence that only mentions the company is not a reason. If the page has no such sentence, drop the lead."}
    if not (a.get("conditions") or a.get("request_has_no_conditions") is True):
        return {"saved": False, "refused": "pass each condition of the request (place, trade, size) in conditions, with the words from a page that show it. Only when the request truly names no condition, set request_has_no_conditions to true."}
    if len(a["company"].strip()) < 3: return {"saved": False, "refused": "give the company's full name"}
    proof = last_json(run("checkproof", a["evidence_url"], "--company", a["company"], "--quote", a["evidence_quote"]))
    if not proof or proof.get("page") != "ok": return {"saved": False, "refused": "dazl could not read the evidence page", "check": proof}
    if not proof.get("quote_on_page"): return {"saved": False, "refused": "the quote is not on the page as written; copy it exactly from read_page", "check": proof}
    if not proof.get("company_on_page"): return {"saved": False, "refused": "the company's name is not on the evidence page", "check": proof}
    printed = (a.get("date_as_printed") or "").strip()
    seen = on_page(a["evidence_url"], date_spellings(when) + ([printed] if printed else [])) or {}
    if printed and seen.get(printed) and not (str(when.year) in printed or MONTHS[when.month - 1][:3].lower() in printed.lower()):
        return {"saved": False, "refused": "date_as_printed is on the page but does not name the month or year of evidence_date"}
    if not any(seen.values()):
        return {"saved": False, "refused": f"the date {when.isoformat()} is not printed on the evidence page. Read the date from the page text; if it is printed in an unusual form, pass it exactly in date_as_printed. No printed date, no lead."}
    shown = []
    for c in a.get("conditions") or []:
        cq, cu = " ".join(str(c.get("shown_by") or "").split()), (c.get("url") or a["evidence_url"])
        if len(cq) < 8: return {"saved": False, "refused": f"condition '{c.get('condition')}': give the words from a page that show it"}
        got = on_page(cu, [cq])
        if not got or not got.get(cq): return {"saved": False, "refused": f"condition '{c.get('condition')}': the words given are not on {cu}"}
        shown.append({"condition": c.get("condition"), "shown_by": cq, "url": cu})
    phone, phone_src = (a.get("phone") or "").strip(), (a.get("phone_source_url") or "").strip()
    if phone:
        pr = last_json(run("checkproof", phone_src or a["evidence_url"], "--phone", phone)) or {}
        if not pr.get("phone_on_page"): return {"saved": False, "refused": "the phone number is not on the page given in phone_source_url"}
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
    lead = {"id": new_id(), "review": None}
    lead.update({k: a.get(k) for k in ("sign", "company", "website", "person", "role", "evidence_url", "evidence_quote", "evidence_date", "why_now", "opener", "request")})
    lead.update({"phone": phone or None, "phone_source_url": (phone_src or a["evidence_url"]) if phone else None, "conditions_shown": shown, "email": email or None, "email_confirmed": email_state, "checked_at": time.strftime("%Y-%m-%d %H:%M"), "checks": {"quote_on_page": True, "company_on_page": True, "date_on_page": True, "conditions_checked": len(shown)}})
    leads.append(lead); keep(leads)
    return {"saved": True, "id": lead["id"], "sign": sign, "email_confirmed": email_state, "conditions_checked": len(shown), "leads_saved": len(leads)}

sys.path.insert(0, BIN)
import safefetch, urllib.request

def data_text(url):
    """The text of a data file or data answer (JSON, CSV, XML, plain text) at a public address, or None. JSON is
    flattened to its values, one per line, so what the record prints can be found as written."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 dazl-record-check", "Accept": "application/json, text/csv, text/plain, */*"})
        with safefetch.open(req, timeout=30) as r: raw = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception: return None
    try: doc = json.loads(raw)
    except Exception: return raw
    out = []
    def walk(x, key=""):
        if isinstance(x, dict): [walk(v, k) for k, v in x.items()]
        elif isinstance(x, list): [walk(v, key) for v in x]
        elif x is not None: out.append(f"{key}: {x}")
    walk(doc); return "\n".join(out)

def on_record(url, texts):
    """Which texts are printed at the address: dazl's page check first, then the address read as data."""
    got = on_page(url, texts)
    if got is not None and any(got.values()): return got
    body = data_text(url)
    if not body: return got
    flat = " ".join(body.split()).lower()
    return {t: " ".join(t.split()).lower() in flat for t in texts}

def new_id(): return "%x" % int(time.time() * 1000)

def checked_contacts(a, default_url):
    """Email and phone as kept: each only when printed on its source page (or, for an email, confirmed by its mail server)."""
    out = {"email": None, "email_confirmed": "none", "phone": None, "phone_source_url": None}
    phone, src = (a.get("phone") or "").strip(), (a.get("phone_source_url") or "").strip() or default_url
    if phone:
        if not (last_json(run("checkproof", src, "--phone", phone)) or {}).get("phone_on_page"): return {"refused": "the phone number is not on the page given in phone_source_url"}
        out.update(phone=phone, phone_source_url=src)
    email, esrc = (a.get("email") or "").strip(), (a.get("email_source_url") or "").strip()
    if email:
        if esrc and (last_json(run("checkproof", esrc, "--email", email)) or {}).get("email_on_page"): out.update(email=email, email_confirmed="published on " + esrc)
        else:
            box = (last_json(check_email({"email": email})) or {}).get("mailbox")
            if box != "exists": return {"refused": f"the email is not on the page given and its mail server answered '{box}'. Leave it out, or find a published one with site_contacts."}
            out.update(email=email, email_confirmed="mailbox confirmed by its mail server")
    return out

RECORDS = ("permit", "licence", "tender", "filing", "registration", "planning application")

def save_record(a):
    """A lead that is a dated public record (a permit, licence, tender): there may be no company name and no sentence,
    so the check is that the record's subject, its wording and its date are all printed on the record's own page."""
    missing = [k for k in ("record_type", "subject", "record_url", "record_text", "record_date", "why_now") if not str(a.get(k) or "").strip()]
    if missing: return {"saved": False, "refused": "missing: " + ", ".join(missing)}
    if a["record_type"] not in RECORDS: return {"saved": False, "refused": "record_type must be one of: " + ", ".join(RECORDS)}
    try: when = datetime.date.fromisoformat(a["record_date"][:10])
    except Exception: return {"saved": False, "refused": "record_date must be YYYY-MM-DD, read from the record"}
    age = (datetime.date.today() - when).days
    if age > MAX_AGE_DAYS or age < -1: return {"saved": False, "refused": f"the record is {age} days old; dazl keeps records from the last {MAX_AGE_DAYS} days"}
    subject, text = " ".join(a["subject"].split()), " ".join(a["record_text"].split())
    if len(subject) < 6: return {"saved": False, "refused": "subject must be the address or reference number exactly as the record prints it"}
    if len(text.split()) < 3: return {"saved": False, "refused": "record_text must be the record's own description of the work or need (at least 3 words), copied exactly"}
    printed = (a.get("date_as_printed") or "").strip()
    seen = on_record(a["record_url"], [subject, text] + date_spellings(when) + ([printed] if printed else []))
    if seen is None: return {"saved": False, "refused": "dazl could not read the record page; give the address of the record itself (a page or a data file that prints it)"}
    if not seen.get(subject): return {"saved": False, "refused": "the subject is not printed on the record page as given"}
    if not seen.get(text): return {"saved": False, "refused": "record_text is not printed on the record page as given"}
    if not any(v for k, v in seen.items() if k not in (subject, text)): return {"saved": False, "refused": f"the date {when.isoformat()} is not printed on the record page; pass it exactly as printed in date_as_printed"}
    shown = []
    for c in a.get("conditions") or []:
        cq, cu = " ".join(str(c.get("shown_by") or "").split()), (c.get("url") or a["record_url"])
        got = on_record(cu, [cq]) if len(cq) >= 4 else None
        if not got or not got.get(cq): return {"saved": False, "refused": f"condition '{c.get('condition')}': the words given are not on {cu}"}
        shown.append({"condition": c.get("condition"), "shown_by": cq, "url": cu})
    if not (shown or a.get("request_has_no_conditions") is True):
        return {"saved": False, "refused": "pass each condition of the request in conditions, with the words from the record that show it"}
    company, who = (a.get("company") or "").strip(), None
    if company:
        cs, cu = " ".join(str(a.get("company_shown_by") or "").split()), (a.get("company_source_url") or a["record_url"])
        got = on_record(cu, [company] + ([cs] if cs else []))
        if not got or not got.get(company): return {"saved": False, "refused": f"the company name is not printed on {cu}. Give the page that ties this name to this address in company_source_url, or leave company out."}
        who = cu
    contact = checked_contacts(a, a["record_url"])
    if "refused" in contact: return {"saved": False, **contact}
    leads = [l for l in load() if not (l.get("subject") == subject and l["evidence_url"] == a["record_url"])]
    leads.append({"id": new_id(), "review": None, "company_source_url": who, **contact, "sign": a["record_type"], "company": company or subject, "subject": subject, "evidence_url": a["record_url"], "evidence_quote": text,
                  "evidence_date": when.isoformat(), "why_now": a["why_now"], "opener": a.get("opener"), "request": a.get("request"), "website": a.get("website"), "person": None, "role": None, "conditions_shown": shown, "checked_at": time.strftime("%Y-%m-%d %H:%M"),
                  "checks": {"subject_on_record": True, "text_on_record": True, "date_on_record": True, "conditions_checked": len(shown)}})
    keep(leads)
    out = {"saved": True, "id": leads[-1]["id"], "kind": a["record_type"], "conditions_checked": len(shown), "leads_saved": len(leads)}
    if not company: out["next"] = "this record names a place, not a buyer. Find who is behind it (search the address and any name in the record, read the result with read_page), then save it again with company and company_source_url, and a phone or email from site_contacts."
    return out

def review_queue(a):
    """Leads not yet judged, each with the passage dazl reads around its evidence today, for an independent reviewer."""
    out = []
    for l in load():
        if l.get("review"): continue
        near = read_page({"url": l["evidence_url"], "find": (l["evidence_quote"] or "")[:40], "max_chars": 1500})
        out.append({"id": l.get("id"), "request": l.get("request"), "company": l["company"], "kind": l.get("sign"), "claimed_reason": l["why_now"], "quote": l["evidence_quote"],
                    "date": l["evidence_date"], "page": l["evidence_url"], "conditions": l.get("conditions_shown"), "passage_now": near})
    return {"to_review": len(out), "leads": out[:int(a.get("limit", 10))],
            "judge_each_on": ["Does the passage, read on its own, state the claimed reason about THIS company (not another, not a general remark)?",
                              "Is the reason current: something happening now or ahead, not a past event already finished?",
                              "Would the person who made the request plausibly sell to this company because of it?",
                              "Do the conditions' words really show the conditions, in context?"]}

def review_verdict(a):
    v = (a.get("verdict") or "").lower()
    if v not in ("pass", "fail"): return {"recorded": False, "refused": "verdict must be pass or fail"}
    if len((a.get("because") or "").split()) < 6: return {"recorded": False, "refused": "say why in a sentence, naming what the passage does or does not state"}
    leads = load(); hit = [l for l in leads if l.get("id") == a.get("id")]
    if not hit: return {"recorded": False, "refused": "no lead with that id"}
    hit[0]["review"] = {"verdict": v, "because": a["because"], "at": time.strftime("%Y-%m-%d %H:%M")}; keep(leads)
    return {"recorded": True, "passed": sum(1 for l in leads if (l.get("review") or {}).get("verdict") == "pass"), "failed": sum(1 for l in leads if (l.get("review") or {}).get("verdict") == "fail"),
            "unreviewed": sum(1 for l in leads if not l.get("review"))}

def my_leads(a):
    leads = load(); state = lambda l: (l.get("review") or {}).get("verdict") or "unreviewed"
    shown = [l for l in leads if state(l) != "fail" or a.get("include_failed")]
    return {"passed_review": sum(1 for l in leads if state(l) == "pass"), "unreviewed": sum(1 for l in leads if state(l) == "unreviewed"), "failed_review": sum(1 for l in leads if state(l) == "fail"),
            "with_confirmed_email": sum(1 for l in shown if l.get("email")), "with_phone": sum(1 for l in shown if l.get("phone")),
            "note": "present only leads that passed review as dazl leads; show unreviewed ones separately as unreviewed", "leads": shown[-int(a.get("last", 50)):]}

def export_leads(a):
    leads = [dict(l, review=(l.get("review") or {}).get("verdict") or "unreviewed") for l in load() if (l.get("review") or {}).get("verdict") != "fail"]; path = os.path.join(HOME, "leads-" + time.strftime("%Y%m%d-%H%M") + ".csv"); os.makedirs(HOME, exist_ok=True)
    cols = ["review", "sign", "company", "website", "person", "role", "email", "email_confirmed", "phone", "evidence_date", "evidence_quote", "evidence_url", "why_now", "opener", "checked_at"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(leads)
    return {"file": path, "leads": len(leads)}

S = lambda **p: {"type": "object", "properties": {k: v for k, (v, _) in p.items()}, "required": [k for k, (_, need) in p.items() if need]}
T = {"type": "string"}
TOOLS = {
 "read_page": (read_page, "Read one public web page and return its text, exactly as dazl will check it. Copy quotes from this text.", S(url=(T, True), max_chars=({"type": "integer"}, False), find=({"type": "string", "description": "return only the passages containing these words"}, False))),
 "site_contacts": (site_contacts, "Read a company's own website and return every email address and phone number it publishes, each with the page it is on.", S(site=(T, True), pages=({"type": "integer"}, False))),
 "check_email": (check_email, "Ask an address's own mail server whether that mailbox exists, without sending anything. Answers exists, not_found, accepts_all or unknown.", S(email=(T, True))),
 "save_lead": (save_lead, "Keep a lead. dazl re-reads evidence_url and refuses the lead unless the company, the full quoted sentence and the date are all printed on that page and the date is within 45 days. Each condition of the request (place, trade, size) is checked against the words you give for it. An email is kept only if it is on email_source_url or its mail server confirms the mailbox; a phone only if it is on phone_source_url.",
               S(company=(T, True), evidence_url=(T, True), evidence_quote=(T, True), evidence_date=({"type": "string", "description": "YYYY-MM-DD, from the page"}, True), why_now=(T, True),
                 sign=({"type": "string", "enum": list(SIGNS), "description": "the kind of reason the quoted sentence states"}, True),
                 request_has_no_conditions=({"type": "boolean"}, False),
                 date_as_printed=({"type": "string", "description": "the date exactly as the page prints it, when unusual"}, False),
                 conditions=({"type": "array", "description": "one per condition in the request", "items": {"type": "object", "properties": {"condition": T, "shown_by": {"type": "string", "description": "words copied from a page that show it"}, "url": {"type": "string", "description": "that page; default evidence_url"}}, "required": ["condition", "shown_by"]}}, False),
                 phone=(T, False), phone_source_url=(T, False), website=(T, False), person=(T, False), role=(T, False), email=(T, False), email_source_url=(T, False), opener=(T, False), request=(T, False))),
 "save_record": (save_record, "Keep a lead that is a dated public record instead of an announcement: a building permit, licence application, tender or filing. dazl re-reads record_url and refuses it unless the subject (address or reference), the record's own wording and its date are all printed there, within 45 days.",
               S(record_type=({"type": "string", "enum": list(RECORDS)}, True), subject=({"type": "string", "description": "address or reference number, exactly as printed"}, True), record_url=(T, True),
                 record_text=({"type": "string", "description": "the record's own description, copied exactly"}, True), record_date=({"type": "string", "description": "YYYY-MM-DD"}, True), why_now=(T, True),
                 date_as_printed=(T, False), company=(T, False), company_source_url=({"type": "string", "description": "the page that ties the company's name to this address or reference"}, False), website=(T, False),
                 phone=(T, False), phone_source_url=(T, False), email=(T, False), email_source_url=(T, False), opener=(T, False), request=(T, False), request_has_no_conditions=({"type": "boolean"}, False),
                 conditions=({"type": "array", "items": {"type": "object", "properties": {"condition": T, "shown_by": T, "url": T}, "required": ["condition", "shown_by"]}}, False))),
 "review_queue": (review_queue, "For the independent reviewer: the kept leads not yet judged, each with the passage dazl reads on its evidence page now and the questions to judge it on.", S(limit=({"type": "integer"}, False))),
 "review_verdict": (review_verdict, "For the independent reviewer: record pass or fail for one lead, with the reason. A failed lead is no longer shown or exported.", S(id=(T, True), verdict=({"type": "string", "enum": ["pass", "fail"]}, True), because=(T, True))),
 "my_leads": (my_leads, "The leads dazl has checked and kept for this person, oldest first, with how many passed independent review. Failed ones are left out.", S(last=({"type": "integer"}, False), include_failed=({"type": "boolean"}, False))),
 "export_leads": (export_leads, "Write every kept lead to a spreadsheet file (CSV) on this computer and return its path.", S()),
}

def answer(msg):
    m, i = msg.get("method"), msg.get("id")
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": i, "result": {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}}, "serverInfo": {"name": "dazl", "version": "0.5.0"}}}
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
