"""The built-in rules, and the language checks that the evidence checks share with them."""
import pytest
from kit import LISTS, assess, check, claim, conversation, document

from enquiry_mail.engine import facts as F
from enquiry_mail.engine import rules
from enquiry_mail.engine import text as T
from enquiry_mail.models import State


def findings(*texts, **k):
    conv = conversation(*texts, **k)
    a = assess(conv, rules.extract(conv, LISTS))
    return {f.field_id: f for f in a.findings}


def status(item, *texts, **k):
    f = findings(*texts, **k)[item]
    return f.status.value, f.value


# ---- must never count as found ---------------------------------------------------------------------------------

def test_figures_of_an_earlier_job_are_not_this_jobs():
    text = "You had done 1000 mm dia 26 m deep piles for our Karjat job in 2023, where 10% retention was kept. Please quote for piling at Talegaon."
    f = findings(text)
    assert f["piling.diameter_depth"].status == f["piling.retention"].status == State.MISSING
    # The same words from an AI are refused too.
    c = claim("piling.retention", "10%", "where 10% retention was kept")
    assert check(conversation(text), c).status != State.VERIFIED


@pytest.mark.parametrize("item, text", [
    ("piling.cut_off_level", "Chipping of pile head up to cut-off level | Nos | 200"),
    ("piling.water_level", "No ground water was encountered up to 20 m depth in the piling area."),
    ("piling.client_award", "Payment for piling starts once the work order is received from the client."),
    ("piling.scope_steel", "Piling enquiry. Steel ka rate aap bata do."),
    ("piling.scope_steel", "Piling enquiry. Steel: we request your rate."),
    ("piling.duration", "Piling enquiry. Please complete the form within 3 days and submit your offer."),
])
def test_near_misses_are_not_found(item, text):
    assert status(item, text)[0] != "verified"


def test_what_the_customer_asks_is_not_an_answer():
    f = findings("Rig on rent at Paradip. Single shift or double, how do you charge? What is your rate for mob and demob?", subject="Rig on hire")
    assert f["hiring.shift"].status == f["hiring.mob_demob_charges"].status == State.MISSING


# ---- what was asked for ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, lists", [
    ("Please quote for M35 bored cast-in-situ RCC piles at our plant.", ["piling"]),
    ("We need one rotary rig on monthly rent. We are doing our own piling at Siliguri, 650 piles.", ["hiring"]),
    ("Mundra site ke liye 1 JCB chahiye, do mahine ke liye.", ["hiring"]),
    ("Please quote for piling and civil works of the boiler house.", ["piling", "civil"]),
])
def test_the_right_checklists_are_chosen(text, lists):
    assert rules.classify(conversation(text, subject=""), LISTS) == (True, lists)


def test_asking_for_an_offer_still_tells_us_the_place():
    assert status("piling.location", "Kindly send your best quote for piling for a building at Wakad, Pune.") == ("verified", "Wakad, Pune")


# ---- answers given by number ---------------------------------------------------------------------------------------

OURS = "@Please confirm:\n1. Pile dia and depth?\n2. Will you provide steel?\n3. Retention % and DLP?"


def test_numbered_answers_are_read_with_our_questions():
    f = findings("Please quote for piling at Pune.", OURS, "1. 600 mm, 21 m\n2. Yes\n3. 5 percent, 1 year")
    assert f["piling.diameter_depth"].status == f["piling.retention"].status == f["piling.dlp"].status == State.VERIFIED
    # The quote is what the customer wrote, without our words.
    assert f["piling.retention"].evidence[0].quote == "5 percent, 1 year" and f["piling.retention"].evidence[0].message_id == "m3"
    # "you" in our question is the customer, so a bare "yes" must not put steel in our scope.
    assert f["piling.scope_steel"].status != State.VERIFIED


def test_a_new_numbered_list_is_not_mixed_up_with_our_questions():
    f = findings("Please quote for piling at Pune.", OURS, "Our other points:\n1. Gate pass is needed\n2. Helmets are needed\n5. Work only by day")
    assert f["piling.diameter_depth"].status == State.MISSING


# ---- tables ----------------------------------------------------------------------------------------------------------

def test_a_responsibility_table_is_read_by_its_columns():
    table = "Sr | Description | Owner | Contractor\n1 | Construction power and water | Yes | -\n2 | Reinforcement steel | - | Yes\n3 | Ready mix concrete | Yes | Yes"
    f = findings("Please quote for piling. Scope matrix attached.", documents=[document("Scope Matrix.pdf", table)])
    assert (f["piling.scope_electricity_water"].status, f["piling.scope_electricity_water"].value) == (State.VERIFIED, F.SIDES["client"])
    assert (f["piling.scope_steel"].status, f["piling.scope_steel"].value) == (State.VERIFIED, F.SIDES["us"])
    assert f["piling.scope_steel"].evidence[0].quote == "2 | Reinforcement steel | - | Yes"
    assert f["piling.scope_rmc"].status != State.VERIFIED  # both columns are ticked


def test_label_and_value_rows():
    f = findings("Piling rates required\nPile dia / depth | 1200Ø / 30 m\nBentonite | Agency\nSteel | Free issue by us\nTime | 5 months")
    assert {i: f[i].status.value for i in ("piling.diameter_depth", "piling.scope_polymer_bentonite", "piling.scope_steel", "piling.duration")} == dict.fromkeys(
        ("piling.diameter_depth", "piling.scope_polymer_bentonite", "piling.scope_steel", "piling.duration"), "verified")
    assert f["piling.scope_polymer_bentonite"].value == F.SIDES["us"] and f["piling.scope_steel"].value == F.SIDES["client"]


# ---- who provides what -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, electricity, water", [
    ("Electricity we will provide at one point, water by tanker is in your scope.", "client", "us"),
    ("Power you have to arrange DG. Water we will give.", "us", "client"),
    ("Power and water we will give at one point.", "client", "client"),
    ("Bijli ka generator aapka rahega, paani hamare borewell se mil jayega.", "us", "client"),
    ("Water is free for you, electricity is in the scope of the Contractor.", "us", "client"),
])
def test_each_thing_gets_its_own_side(text, electricity, water):
    sides = {p.id: set().union(*(F.scope_sides(s, p.anchors, False) for s in T.sentences(text))) for p in LISTS.item("piling.scope_electricity_water").parts}
    assert sides == {"electricity": {electricity}, "water": {water}}


@pytest.mark.parametrize("text, days", [("do mahine", 60), ("six months", 180), ("75 (seventy five) calendar days", 75), ("25 din", 25), ("6 to 7 weeks", 42)])
def test_periods_in_words(text, days):
    assert T.measure("days", text) == days


def test_a_quote_may_leave_out_list_marks():
    conv = conversation("Piling enquiry\nScope of work:\n- Boring of 40 piles\n- Casting of 40 piles")
    assert check(conv, claim("piling.scope_of_work", "Boring of 40 piles", "Scope of work: Boring of 40 piles")).status == State.VERIFIED


def test_a_limit_on_the_lead_is_final_but_a_limit_on_depth_is_not():
    assert not T.hedged("lead up to 1.5 km", "scope") and T.hedged("depth up to 20 m", "value")


# ---- found with the second set of unseen emails ----------------------------------------------------------------------

@pytest.mark.parametrize("item, text", [
    ("piling.scope_polymer_bentonite", "Piling enquiry. Pl. also tell whether bentonite will be in your scope, and your payment terms."),
    ("piling.scope_steel", "Piling enquiry. Let us know if steel is in your scope."),
    ("piling.cut_off_level", "Piling enquiry. Pile 500 dia, 11.0 m long below cut-off, concrete M30."),
])
def test_questions_and_concrete_grades_are_not_values(item, text):
    assert status(item, text)[0] != "verified"
    quote = text.split("enquiry. ")[1]
    value = {"piling.cut_off_level": "30"}.get(item, "In our scope")
    assert check(conversation(text), claim(item, value, quote)).status != State.VERIFIED  # nor from an AI


@pytest.mark.parametrize("text, subject", [
    ("We run a batching plant. We request you to share your BOQ and location of project so that we can offer special rates for your piling sites. Rate list attached.", "RMC for piling"),
    ("I have 12 years experience on piling rigs. Salary 42000 required. Please tell if there is a place at any site.", "Rig operator job"),
    ("We invite you to exhibit piling rigs and cranes. Stall charges Rs. 1,15,000. Early bird discount up to 20 January.", "Foundation Expo"),
])
def test_offers_applications_and_events_are_not_enquiries(text, subject):
    assert rules.classify(conversation(text, subject=subject), LISTS)[0] is False


def test_the_work_a_machine_is_for_and_a_firms_name_add_no_checklist():
    text = "Is a vibro hammer available for rent? Work is at Vizag, sheet pile driving for one sump.\n\nAppala Naidu\nSimhagirika Civil Works"
    assert rules.classify(conversation(text, subject="Vibro hammer on rent"), LISTS) == (True, ["hiring"])


def test_a_boq_counts_only_for_the_work_it_is_about():
    boq = document("BOQ_Civil.xlsx", "BILL OF QUANTITIES - CIVIL WORKS\nDescription | Qty | Unit | Rate | Amount\nRCC M25 in pile caps and beams | 1685 | cum | |\nBrick work | 740 | cum | |")
    f = findings("Please quote for bored piling and for civil works of a hospital at Udaipur. BOQ for civil works attached.", subject="Piling and civil works", documents=[boq])
    assert f["civil.boq"].status == State.VERIFIED and f["piling.boq"].status != State.VERIFIED


def test_a_scope_table_may_name_the_customers_company():
    table = document("Who gives what.xlsx", "Item | Rudrasagarika | Sub-agency\nElectricity and water for construction | YES | NO\nTMT steel bars | YES | NO\nBentonite powder | NO | YES")
    f = findings("Please quote for piling at Udaipur. A sheet showing who gives what is attached.", documents=[table])
    assert (f["piling.scope_steel"].value, f["piling.scope_polymer_bentonite"].value) == ("In the client's scope", "In our scope")


def test_everyday_words_are_shown_to_a_person_and_neither_counted_nor_asked():
    f = findings("Need piling at Gamharia. About concrete and rods you need not worry, both will come from our side. We hold back five percent from every bill.")
    for item in ("piling.scope_steel", "piling.retention"):
        assert f[item].status == State.UNCLEAR and f[item].hold_question and f[item].evidence[0].quote
    assert f["piling.dlp"].status == State.MISSING and not f["piling.dlp"].hold_question
