"""Builds generated.json: scenarios put together from short phrases, each with a known answer.

Run:  python evaluation/generate.py
The output is the same every time. Use these for tuning; handwritten.json is the fairer test.
"""
import json
import random
from pathlib import Path

F, C, M = "found", "conditional", "missing"
# item (without the checklist) -> [(sentence, expected status)]
COMMON = {
    "duration": [("The work has to be completed within {n} months.", F), ("Time for completion: {d} days.", F), ("Duration will be approximately {n} months.", C), ("Completion period will be informed later.", M), ("How many months will you need to complete the job?", M), ("Our offer validity requirement is {d} days.", M)],
    "payment_terms": [("Payment will be made within {d} days of RA bill.", F), ("Payment terms: 10% advance and balance against monthly RA bills.", F), ("Kindly mention your payment terms.", M), ("Payment terms to be discussed later.", M)],
    "client_award": [("We have been awarded this project.", F), ("This is at tender stage.", F), ("We have received the LOI for this job.", F), ("The award of work will be confirmed in due course.", M)],
    "start_date": [("Work will commence from 15 February 2027.", F), ("Start date: 01/03/2027.", F), ("Work is expected to start in March 2027.", C), ("Start date will be intimated after approval.", M), ("Last date of bid submission is 20 January 2027.", M)],
    "scope_site_office": [("Site office will be arranged by you.", F), ("Site office is in our scope.", F), ("Please confirm if you need a site office.", M)],
    "scope_labour_accommodation": [("Labour accommodation by contractor.", F), ("We will provide labour camp.", F), ("Is labour accommodation required?", M)],
    "scope_electricity_water": [("Electricity and water will be provided by us free of cost.", F), ("Power and water in contractor's scope.", F), ("Water and electricity availability will be confirmed later.", M)],
}
PILING = {**COMMON,
    "diameter_depth": [("Pile dia is {mm} mm and depth is {m} m.", F), ("{mm} mm diameter piles, {m} m deep.", F), ("Pile diameter will be about {mm} mm and length about {m} m.", C), ("Pile diameter and depth to be decided.", M), ("Casing dia 650 mm with 6 m length.", None)],
    "cut_off_level": [("Cut-off level: 1.5 m below GL.", F), ("Cut off level will be confirmed after drawings.", M)],
    "safe_load": [("Safe load capacity is {t} MT per pile.", F), ("Design load on pile: {t} tons.", F), ("Load test is to be done by you.", M)],
    "dlp": [("DLP is 12 months.", F), ("Defect liability period shall be 1 year.", F)],
    "retention": [("Retention of 5% will be deducted.", F), ("Retention money: 10%.", F), ("Please confirm your acceptance of retention.", M)],
    "scope_rmc": [("RMC will be supplied by us.", F), ("RMC in your scope.", F)],
    "scope_steel": [("Steel will be free issue.", F), ("Reinforcement steel by contractor.", F), ("Our steel plant is next to the site.", M)],
    "muck_disposal": [("Muck disposal within plant premises by contractor.", F), ("Muck disposal is in your scope.", "unclear")],
    "scope_polymer_bentonite": [("Bentonite is in your scope.", F), ("Polymer will be supplied by us.", F)],
    "water_level": [("Ground water table is at 3 m depth.", F), ("Water level at site is not known.", M)],
    "qualification_criteria": [("Qualification criteria: minimum turnover of Rs. 10 crore.", F)],
}
CIVIL = {**COMMON,
    "emd": [("EMD: Rs. 2,00,000.", F), ("EMD is not applicable.", F), ("EMD amount will be advised shortly.", M)],
    "site_visit": [("Site visit is scheduled on 10 January 2027.", F), ("Please let us know when you can do a site visit.", M)],
    "clarity_meeting": [("Pre-bid meeting on 12 January 2027.", F), ("We will inform the meeting date.", M)],
}
HIRING = {
    "payment_terms": COMMON["payment_terms"],
    "hire_period": [("Hire period is {n} months.", F), ("Required for about {n} months.", C), ("Hire period will be confirmed later.", M)],
    "shift": [("Machine will work in single shift.", F), ("Double shift operation.", F), ("Can you work in double shift?", M)],
    "mob_demob_charges": [("Mobilization and demobilization charges will be paid by us.", F), ("Transportation charges to your account.", F), ("What are the mobilization charges?", M)],
    "food": [("Food for operators will be provided by us.", F), ("Operator food in your scope.", F)],
    "working_days": [("26 working days per month.", F), ("Working days per month will be confirmed.", M)],
    "ppe": [("PPE shall be provided by you.", F), ("PPE is mandatory at site.", M)],
    "fuel_criteria": [("Diesel will be supplied by us.", F), ("Fuel in your scope.", F), ("Please advise your fuel consumption.", M)],
    "accommodation_travel": [("Accommodation and travel of operators by us.", F)],
}
PLACES = ["Vapi", "Nellore", "Jalandhar", "Durgapur", "Hubli", "Ujjain", "Rourkela", "Karnal", "Salem", "Guntur"]
OPEN = {"piling": "Please quote for bored piling work.", "civil": "Kindly send your quotation for civil work of an industrial shed.", "hiring": "We need one {x} ton crane on hire."}
TABLE = {"piling": PILING, "civil": CIVIL, "hiring": HIRING}


def build(rng: random.Random, number: int, kind: str) -> dict:
    lines, items = [OPEN[kind].format(x=rng.choice([25, 50, 80]))], {}
    if kind == "hiring":
        items["hiring.machinery_required"] = {"found": "m1"}
    if rng.random() < 0.7:
        place = rng.choice(PLACES)
        lines.append(rng.choice([f"The site is at {place}.", f"Location: {place}.", f"Project location is {place}."]))
        items[f"{kind}.location"] = {"found": "m1"}
    table = TABLE[kind]
    for name in rng.sample(list(table), rng.randint(3, min(9, len(table)))):
        sentence, want = rng.choice(table[name])
        sentence = sentence.format(n=rng.choice([3, 4, 6, 8]), d=rng.choice([30, 45, 90]), mm=rng.choice([500, 600, 800, 1000]), m=rng.choice([12, 18, 25, 30]), t=rng.choice([60, 120, 200]))
        lines.append(sentence)
        if want is None:
            items["piling.casing_depth"] = {"found": "m1"}
        elif want != M:
            items[f"{kind}.{name}"] = {"found": "m1"} if want == F else {"state": want}
    body = lines[:1] + rng.sample(lines[1:], len(lines) - 1)
    text = "Dear Sir,\n\n" + ("\n" if rng.random() < 0.5 else " ").join(body) + "\n\nRegards,\nSuresh Patil"
    return {"id": f"g{number:03}", "tags": [kind], "subject": f"Enquiry {number}", "messages": [text], "gold": {"is_enquiry": True, "checklists": [kind], "items": items}}


def main() -> None:
    rng = random.Random(20270102)
    scenarios = [build(rng, n, kind) for n, kind in enumerate(["piling"] * 36 + ["civil"] * 20 + ["hiring"] * 24, 1)]
    out = {"about": "Made by evaluation/generate.py. All details are invented.", "scenarios": scenarios}
    Path(__file__).with_name("generated.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(scenarios)} scenarios written")


if __name__ == "__main__":
    main()
