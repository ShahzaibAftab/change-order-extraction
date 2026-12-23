"""Generate a labelled synthetic set of change orders for calibration.

Each document is rendered from known ground truth, so labels are exact.
Variation covers layout (form, contract-sum sentences, letter, email, terse
note), surface forms of every field, missing fields, distractor amounts and
dates, OCR-style label damage, PDF vs text, and planted inconsistencies.

    python scripts/generate_synthetic.py --n 60 --seed 7 --out data/synthetic

This set is used to FIT the confidence calibration. The hand-written set in
samples/ is held out and used to TEST it.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

PROJECTS = [
    "Northgate Elementary School Addition", "Pine Hollow Water Treatment Plant Upgrade",
    "Marina Bay Parking Structure", "St. Brendan Parish Hall Renovation", "Copper Canyon Fire Station No. 4",
    "Elm Street Affordable Housing", "Redwood County Courthouse Annex", "Bayfront Hotel Tower B",
    "Lincoln Tech Campus Building 3", "Silver Lake Aquatic Center", "Granite Falls Public Works Yard",
    "Mesa Verde Senior Apartments", "Harborview Medical Clinic Fit-Out", "Old Mill Lofts Adaptive Reuse",
    "Kingsbridge Library Branch", "Fairview Distribution Center", "Westlake Transit Hub",
    "Oak Park Middle School HVAC Replacement", "Sunrise Ridge Community Center", "Two Rivers Bridge Rehabilitation",
]
OWNERS = [
    "Northgate Unified School District", "City of Pine Hollow", "Marina Bay Port Authority", "Diocese of Wexford",
    "Copper Canyon Fire District", "Elm Street Housing Partners LP", "Redwood County", "Bayfront Hospitality Group",
    "Lincoln Technical College", "Silver Lake Parks & Recreation", "City of Granite Falls", "Mesa Verde Living, Inc.",
]
CONTRACTORS = ["Ironwood Builders, Inc.", "Bluestone Construction Co.", "Cascade General Contractors",
               "Meridian Build Group", "Hartley & Sons Construction", "Summit Peak Contracting"]
ARCHITECTS = ["Lumen Architecture", "Field & Frame Design", "Ortega Lin Architects", "Northpoint Studio"]
PEOPLE = ["Maria Chen", "David Okonkwo", "Sarah Lindqvist", "James Whitaker", "Aisha Rahman", "Tom Brennan",
          "Keiko Tanaka", "Carlos Mendes", "Rachel Goldberg", "Samuel Adeyemi"]

SCOPES = [
    ("Add two (2) exterior bollard lights at the north entry walk", ["bollard", "light"]),
    ("Replace damaged storm drain inlet discovered during excavation at Grid D/4", ["storm drain", "inlet"]),
    ("Upgrade restroom partitions from powder-coated steel to solid phenolic", ["partition", "phenolic"]),
    ("Delete the rooftop solar-ready conduit package", ["solar", "conduit"]),
    ("Furnish and install additional fire-rated access doors in the corridor ceiling", ["access door", "fire"]),
    ("Remove and dispose of unforeseen buried concrete footings at the east parking area", ["footing", "concrete"]),
    ("Revise casework in Classroom 112 to add ADA-compliant sink base", ["casework", "sink"]),
    ("Substitute LED high-bay fixtures for the specified metal halide fixtures in the warehouse", ["led", "fixture"]),
    ("Add card reader access control at four (4) exterior doors", ["card reader", "access control"]),
    ("Reduce the scope of exterior painting to the south and east elevations only", ["painting", "elevation"]),
    ("Relocate the main electrical panel MDP-1 to accommodate the revised mechanical room layout", ["panel", "relocat"]),
    ("Provide additional rock excavation at the elevator pit", ["rock", "excavation"]),
    ("Install upgraded vinyl plank flooring in corridors in lieu of VCT", ["vinyl", "corridor"]),
    ("Delete the decorative metal canopy at the service entrance", ["canopy", "delete"]),
    ("Add backflow preventer and hot box at the irrigation service", ["backflow", "irrigation"]),
    ("Extend the fire sprinkler system into the new storage mezzanine", ["sprinkler", "mezzanine"]),
]

NUM_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
             10: "ten", 12: "twelve", 14: "fourteen", 15: "fifteen", 20: "twenty", 21: "twenty-one", 30: "thirty"}


class Doc:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.ocr = rng.random() < 0.2
        self.lines: list[str] = []

    def label(self, text: str) -> str:
        if not self.ocr:
            return text
        swaps = {"o": "0", "O": "0", "l": "1", "I": "l", "i": "1"}
        out = []
        for ch in text:
            out.append(swaps[ch] if ch in swaps and self.rng.random() < 0.35 else ch)
        return "".join(out)

    def add(self, *lines: str) -> None:
        self.lines.extend(lines)


def money(v: float, style: str) -> str:
    a = abs(v)
    body = f"{a:,.2f}"
    if v >= 0:
        return {"plain": f"${body}", "usd": f"USD {body}", "nocents": f"${a:,.0f}" if a == int(a) else f"${body}"}.get(style, f"${body}")
    return {"paren": f"(${body})", "minus": f"-${body}", "cr": f"${body} CR"}.get(style, f"(${body})")


def fmt_date(d: date, rng: random.Random) -> str:
    style = rng.choice(["us", "us", "iso", "long", "long", "dmy", "abbr"])
    if style == "us":
        return f"{d.month:02d}/{d.day:02d}/{d.year}" if rng.random() < 0.6 else f"{d.month}/{d.day}/{d.year}"
    if style == "iso":
        return d.isoformat()
    if style == "long":
        return d.strftime("%B ") + str(d.day) + d.strftime(", %Y")
    if style == "dmy":
        return f"{d.day} {d.strftime('%B %Y')}"
    sfx = "th" if 11 <= d.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d.day % 10, "th")
    return d.strftime("%b. ") + f"{d.day}{sfx}, {d.year}"


def make_truth(rng: random.Random) -> dict:
    project = rng.choice(PROJECTS)
    owner = rng.choice(OWNERS)
    co = rng.randint(1, 38)
    d = date(2023, 1, 1) + timedelta(days=rng.randint(0, 1050))
    scope, kws = rng.choice(SCOPES)
    negative = scope.startswith(("Delete", "Reduce")) or rng.random() < 0.08
    if rng.random() < 0.08:
        amount = 0.0
    else:
        amount = round(rng.choice([rng.uniform(400, 9000), rng.uniform(9000, 60000), rng.uniform(60000, 240000)]), rng.choice([0, 2]))
        amount = -amount if negative else amount
    r = rng.random()
    days = None if r < 0.2 else 0 if r < 0.5 else (-rng.choice([2, 3, 5]) if negative and r < 0.6 else rng.choice([1, 2, 3, 4, 5, 7, 10, 14, 15, 21, 30]))
    status = rng.choice(["approved", "approved", "approved", "pending", "rejected", None])
    req_kind = rng.choice(["owner", "owner", "architect", "person", "contractor"])
    if req_kind == "owner":
        req, req_any = f"Owner ({owner})", [f"Owner ({owner})", owner, "Owner"]
    elif req_kind == "architect":
        a = rng.choice(ARCHITECTS)
        req, req_any = f"Architect - {a}", [f"Architect - {a}", a, "Architect"]
    elif req_kind == "person":
        p = rng.choice(PEOPLE)
        req, req_any = f"{p}, {owner}", [f"{p}, {owner}", p, owner]
    else:
        c = rng.choice(CONTRACTORS)
        req, req_any = c, [c]
    contract = rng.choice([
        f"{rng.choice(['CN', 'GC', 'K', 'C'])}-{d.year - rng.randint(0, 2)}-{rng.randint(10, 999):03d}",
        f"{str(d.year)[2:]}-{rng.randint(100, 9999)}",
        f"{''.join(w[0] for w in project.split()[:3]).upper()}-{rng.randint(1000, 9999)}",
    ])
    truth = {
        "project_name": project, "contract_number": contract, "change_order_number": str(co), "date": d,
        "requested_by": req, "description": scope, "amount": amount, "schedule_impact_days": days,
        "approval_status": status, "_owner": owner, "_req_any": req_any, "_kws": kws,
    }
    for f in ("project_name", "contract_number", "date", "requested_by"):
        if rng.random() < 0.12:
            truth[f] = None
    return truth


def co_label(n: str, rng: random.Random) -> str:
    return rng.choice([f"{int(n):03d}", n, f"CO-{int(n):03d}", f"#{n}"])


def schedule_text(days: int | None, rng: random.Random, doc: Doc) -> str | None:
    if days is None:
        return rng.choice([None, None, f"{doc.label('Schedule Impact')}: TBD - to be determined after review"])
    if days == 0:
        return rng.choice(["No change in Contract Time.", f"{doc.label('Schedule Impact')}: None",
                           "The Contract Time will be unchanged.", f"{doc.label('Contract Time')}: no change"])
    n = abs(days)
    words = NUM_WORDS.get(n)
    if days > 0:
        opts = [f"{doc.label('Contract Time')}: +{n} calendar days", f"{doc.label('Time Extension')}: {n} days",
                f"The Contract Time will be increased by {n} days.", f"Schedule impact: {n} working days"]
        if words:
            opts.append(f"The Contract Time will be increased by {words} ({n}) days.")
        if n % 7 == 0 and rng.random() < 0.6:  # same duration stated in weeks
            w = n // 7
            return rng.choice([f"The Contract Time will be extended by {NUM_WORDS.get(w, w)} ({w}) week{'s' if w > 1 else ''}.",
                               f"{doc.label('Time Extension')}: {w} week{'s' if w > 1 else ''}"])
        return rng.choice(opts)
    return rng.choice([f"The Contract Time will be decreased by {n} days.", f"{doc.label('Schedule Impact')}: -{n} days"])


def status_lines(status: str | None, t: dict, rng: random.Random, doc: Doc) -> list[str]:
    owner = t["_owner"]
    who = rng.choice(PEOPLE)
    signed = t["date"] or date(2024, 6, 1)
    sd = (signed + timedelta(days=rng.randint(1, 9))).strftime("%m/%d/%Y")
    if status == "approved":
        return rng.choice([
            [f"{doc.label('Status')}: Approved"],
            ["", "APPROVED", ""],
            [f"Approved by Owner: /s/ {who}, {owner}   Date: {sd}"],
            [f"{doc.label('Status')}: APPROVED - proceed with work"],
        ])
    if status == "pending":
        return rng.choice([
            [f"{doc.label('Status')}: Pending Owner Approval"],
            [f"{doc.label('Status')}: Submitted for review"],
            ["Owner Approval: ______________________  Date: ________", "(Awaiting owner signature)"],
        ])
    if status == "rejected":
        return rng.choice([
            [f"{doc.label('Status')}: REJECTED"],
            [f"Decision: Denied by {owner} - work is within the base contract scope."],
        ])
    return ["Owner: ______________________  Date: ________", "Contractor: __________________  Date: ________"]


def amount_block(t: dict, rng: random.Random, doc: Doc, planted: dict) -> list[str]:
    amt = t["amount"]
    out: list[str] = []
    neg_style = rng.choice(["paren", "minus", "cr"])
    pos_style = rng.choice(["plain", "plain", "usd"])
    fmt = (lambda v: money(v, neg_style if v < 0 else pos_style))
    if amt != 0 and (planted.get("line_items") or rng.random() < 0.4):
        # line items
        n = rng.randint(2, 4)
        cuts = sorted(rng.uniform(0.1, 0.9) for _ in range(n - 1))
        parts = [b - a for a, b in zip([0] + cuts, cuts + [1])]
        items = [round(amt * p, 2) for p in parts]
        items[-1] = round(amt - sum(items[:-1]), 2)
        if planted.get("line_items"):
            items[0] = round(items[0] + rng.choice([90, 360, 900]) * (1 if amt > 0 else -1), 2)
            planted["applied"] = True
        names = ["Labor", "Material", "Equipment", "Subcontractor", "Overhead & profit"]
        for name, v in zip(rng.sample(names, n), items):
            out.append(f"  {name:<40}{fmt(v):>16}")
        out.append(f"  {'':<40}{'-' * 16}")
        out.append(f"  {doc.label('TOTAL CHANGE ORDER AMOUNT'):<40}{fmt(amt):>16}")
    elif amt == 0:
        out.append(rng.choice([f"{doc.label('Contract Sum')}: No change", "The Contract Sum will be unchanged by this Change Order.",
                               f"{doc.label('Change Order Amount')}: $0.00"]))
    else:
        label = rng.choice(["Change Order Amount", "Amount of this Change Order", "Total Credit" if amt < 0 else "Total Add",
                            "Net Change"])
        out.append(f"{doc.label(label)}: {fmt(amt)}")
    if planted.get("sums") or rng.random() < 0.45:
        before = round(rng.uniform(4, 40) * 100_000 + rng.randint(0, 99) * 100, 2)
        after = round(before + amt, 2)
        if planted.get("sums"):
            after = round(after + rng.choice([1000, 10000, -500]), 2)
            planted["applied"] = True
        out += [
            "",
            f"The original Contract Sum was {money(round(before * 0.97, 2), 'plain')}",
            f"Net change by previously authorized Change Orders {money(round(before - before * 0.97, 2), 'plain')}",
            f"The Contract Sum prior to this Change Order was {money(before, 'plain')}",
            f"The new Contract Sum including this Change Order will be {money(after, 'plain')}",
        ]
    return out


def render_form(t: dict, rng: random.Random, doc: Doc, planted: dict) -> None:
    title = rng.choice(["CHANGE ORDER", "CHANGE ORDER", "CONTRACT CHANGE ORDER", "CHANGE ORDER REQUEST"])
    doc.add(rng.choice(CONTRACTORS).upper(), title, "")
    left = []
    if t["project_name"]:
        left.append((doc.label("Project"), t["project_name"]))
    left.append((doc.label(rng.choice(["Change Order No.", "Change Order #", "C.O. No."])), co_label(t["change_order_number"], rng)))
    if t["contract_number"]:
        left.append((doc.label(rng.choice(["Contract No.", "Contract #", "Contract Number"])), t["contract_number"]))
    if t["date"]:
        left.append((doc.label(rng.choice(["Date", "Date Issued", "Date"])), fmt_date(t["date"], rng)))
    if rng.random() < 0.3:
        left.append((doc.label("Contract Date"), fmt_date(date(2022, 5, 1) + timedelta(days=rng.randint(0, 300)), rng)))
    if t["requested_by"]:
        left.append((doc.label(rng.choice(["Requested By", "Initiated By"])), t["requested_by"]))
    rng.shuffle(left)
    for k, v in left:
        doc.add(f"{k + ':':<22}{v}")
    doc.add("", doc.label(rng.choice(["Description of Change:", "Description:", "Scope of Change:"])), t["description"] + ".", "")
    doc.add(*amount_block(t, rng, doc, planted))
    s = schedule_text(t["schedule_impact_days"], rng, doc)
    if s:
        doc.add("", s)
    doc.add("", *status_lines(t["approval_status"], t, rng, doc))


def render_letter(t: dict, rng: random.Random, doc: Doc, planted: dict) -> None:
    contractor = rng.choice(CONTRACTORS)
    doc.add(contractor.upper(), f"{rng.randint(100, 9999)} Industrial Way, Suite {rng.randint(1, 500)}", "")
    if t["date"]:
        doc.add(fmt_date(t["date"], rng), "")
    doc.add(f"{t['_owner']}", "Attn: Facilities Director", "")
    re_line = f"Re: {t['project_name']}" if t["project_name"] else "Re: Change Order"
    doc.add(re_line)
    if t["contract_number"]:
        doc.add(f"    Contract No. {t['contract_number']}")
    doc.add(f"    Change Order No. {t['change_order_number']}", "")
    req = f"As requested by {t['requested_by']}, " if t["requested_by"] else ""
    amt = t["amount"]
    if amt > 0:
        a = rng.choice([f"This Change Order adds {money(amt, 'plain')} to the Contract Sum.",
                        f"The cost of this change is {money(amt, 'plain')}."])
    elif amt < 0:
        a = rng.choice([f"This Change Order provides a credit of {money(-amt, 'plain')} to the Owner.",
                        f"This change reduces the Contract Sum by {money(-amt, 'plain')}."])
    else:
        a = "This change is at no cost to the Owner."
    doc.add(f"{req}this letter documents Change Order No. {t['change_order_number']}: {t['description'][0].lower() + t['description'][1:]}.", "", a)
    if rng.random() < 0.5:
        prior = round(rng.uniform(1, 9) * 1_000_000, 2)
        doc.add(f"For reference, the original contract amount was {money(prior, 'plain')} and retainage remains at 5%.")
    s = schedule_text(t["schedule_impact_days"], rng, doc)
    if s:
        doc.add("", s)
    doc.add("", "Sincerely,", f"{rng.choice(PEOPLE)}, Project Manager", "", *status_lines(t["approval_status"], t, rng, doc))


def render_email(t: dict, rng: random.Random, doc: Doc, planted: dict) -> None:
    sender = rng.choice(PEOPLE)
    d = t["date"]
    doc.add(f"From: {sender} <{sender.split()[0].lower()}@example.com>")
    if d:
        doc.add(f"Sent: {d.strftime('%A')}, {d.strftime('%B')} {d.day}, {d.year} {rng.randint(8, 17)}:{rng.randint(0, 59):02d}")
    subj = f"Subject: CO #{t['change_order_number']}"
    if t["project_name"]:
        subj += f" - {t['project_name']}"
    doc.add(subj, "")
    body = []
    if t["approval_status"] == "approved":
        body.append("Approved - please proceed.")
    elif t["approval_status"] == "rejected":
        body.append("We have reviewed the request and it is rejected.")
    elif t["approval_status"] == "pending":
        body.append("This is pending owner review; do not proceed yet.")
    body.append(f"Scope: {t['description']}.")
    amt = t["amount"]
    hedge = ""
    if amt > 0 and rng.random() < 0.35:
        hedge = rng.choice(["approximately ", "est. ", "not to exceed "])
        planted.update(estimate=True, applied=True)
    body.append(f"Price: {hedge}{money(amt, rng.choice(['paren', 'minus'])) if amt < 0 else money(amt, 'plain')}{' (credit)' if amt < 0 else ''}.")
    if t["contract_number"]:
        body.append(f"Contract #: {t['contract_number']}")
    if t["requested_by"]:
        body.append(f"Requested by: {t['requested_by']}")
    s = schedule_text(t["schedule_impact_days"], rng, doc)
    if s:
        body.append(s)
    doc.add(*body, "", f"-- {sender}")


def render_note(t: dict, rng: random.Random, doc: Doc, planted: dict) -> None:
    amt = t["amount"]
    price = money(amt, "minus") if amt < 0 else money(amt, "nocents")
    if amt > 0 and rng.random() < 0.35:
        price = rng.choice(["approx. ", "about ", "NTE "]) + price
        planted.update(estimate=True, applied=True)
    parts = [f"CO {t['change_order_number']}"]
    if t["project_name"]:
        parts.append(t["project_name"])
    if t["date"]:
        parts.append(f"dated {fmt_date(t['date'], rng)}")
    doc.add(" / ".join(parts))
    doc.add(f"{t['description']} - {price}")
    if t["requested_by"]:
        doc.add(f"req by: {t['requested_by']}")
    if t["contract_number"]:
        doc.add(f"contract {t['contract_number']}")
    s = schedule_text(t["schedule_impact_days"], rng, doc)
    if s:
        doc.add(s)
    if t["approval_status"]:
        doc.add(f"status: {t['approval_status']}")


RENDERERS = {"form": render_form, "form2": render_form, "letter": render_letter, "email": render_email, "note": render_note}


def write_pdf(lines: list[str], path: Path) -> None:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=LETTER, invariant=1)
    y = 750
    for line in lines:
        if y < 50:
            c.showPage()
            y = 750
        c.setFont("Courier", 8.5)
        c.drawString(40, y, line)
        y -= 12
    c.showPage()
    c.save()


def gold_for(t: dict, kind: str) -> dict:
    f = {k: t[k] for k in ("project_name", "contract_number", "change_order_number", "amount", "schedule_impact_days", "approval_status")}
    f["date"] = t["date"].isoformat() if t["date"] else None
    f["requested_by"] = {"any_of": t["_req_any"]} if t["requested_by"] else None
    f["description"] = {"keywords": t["_kws"]}
    if kind == "letter" and t["approval_status"] is None:
        f["approval_status"] = {"any_of": [None, "pending"]}
    return f


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="data/synthetic")
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    (out / "docs").mkdir(parents=True)
    (out / "expected").mkdir(parents=True)
    kinds = list(RENDERERS)
    for i in range(args.n):
        rng = random.Random(args.seed * 1000 + i)
        t = make_truth(rng)
        kind = kinds[i % len(kinds)]
        planted = {}
        if kind.startswith("form") and rng.random() < 0.35:
            planted[rng.choice(["line_items", "sums"])] = True
        doc = Doc(rng)
        RENDERERS[kind](t, rng, doc, planted)
        stem = f"syn_{i:03d}_{kind.rstrip('2')}"
        as_pdf = rng.random() < 0.3
        if as_pdf:
            write_pdf(doc.lines, out / "docs" / f"{stem}.pdf")
        else:
            (out / "docs" / f"{stem}.txt").write_text("\n".join(doc.lines) + "\n")
        applied = planted.pop("applied", False)
        gold = {
            "note": f"synthetic {kind.rstrip('2')}{' (OCR-damaged labels)' if doc.ocr else ''}"
                    f"{' planted inconsistency: ' + ','.join(planted) if applied else ''}",
            "fields": gold_for(t, kind),
            "expect_needs_review": True if applied else None,
        }
        (out / "expected" / f"{stem}.json").write_text(json.dumps(gold, indent=2, default=str) + "\n")
    print(f"wrote {args.n} documents to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
