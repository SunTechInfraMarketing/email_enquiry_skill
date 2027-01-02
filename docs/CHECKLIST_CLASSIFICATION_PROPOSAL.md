# Proposed checklist classification (provisional)

**This is a proposal for you to review. Nothing in the program uses it.** Today every customer item still counts as needed, and the checklist itself is unchanged. The reasons are general trade practice as we understand it, not facts from your workbook, which doesn't say what is optional.

| Class | What it would mean |
|---|---|
| **Mandatory** | We can't give a firm price or plan the work without it. An enquiry isn't complete until it is settled |
| **Conditional** | Mandatory, but only if the condition is true. Otherwise it isn't asked |
| **Optional** | May be asked, but doesn't hold up the quotation |
| **Internal-only** | Your team finds it out. It is never asked of the customer |

| Checklist | Mandatory | Conditional | Optional | Internal-only | Total |
|---|---|---|---|---|---|
| Piling work | 8 | 9 | 6 | 4 | 27 |
| Civil work | 4 | 4 | 7 | 0 | 15 |
| Hiring | 6 | 5 | 1 | 1 | 13 |
| **Total** | **18** | **18** | **14** | **5** | **55** |

## Piling work

| Item | ID | Proposed class | Needed only if | Reason |
|---|---|---|---|---|
| Location of project | `piling.location` | **Mandatory** |  | Sets transport of the rig, access and local ground. Nothing can be priced without it. |
| Monsoon period at the site | `piling.monsoon_period` | **Internal-only** |  | Your team can look it up from the location. |
| Soil report | `piling.soil_report` | **Mandatory** |  | The ground decides the piling method, speed and cost. Without it, only a budget price is possible. |
| Qualification criteria | `piling.qualification_criteria` | **Conditional** | It is a tender, or the customer asks for credentials or past work | Decides whether we can bid at all, but only where the customer sets criteria. |
| BOQ | `piling.boq` | **Conditional** | The email doesn't give the number of piles with their diameter and depth | Gives the quantities, but a few facts in the email can do the same. |
| Pile diameter and depth | `piling.diameter_depth` | **Mandatory** |  | Decides the rig, the concrete and the rate per metre. |
| Cut-off level | `piling.cut_off_level` | **Conditional** | There is a basement, or the piles end below ground level | Boring above the cut-off level is work that has to be paid for. |
| Time duration | `piling.duration` | **Mandatory** |  | Decides how many rigs are needed. |
| Mobilization | `piling.mobilisation` | **Internal-only** |  | Your team works it out from the location and rig. |
| Machinery and rigs required | `piling.machinery_rigs` | **Internal-only** |  | Your team chooses the rig. |
| Safe load capacity of pile | `piling.safe_load` | **Conditional** | We design the piles, or load tests are in our scope | Needed to design or test a pile, not to bore one to a given design. |
| DLP (defect liability period) | `piling.dlp` | **Optional** |  | A contract term. It can be settled before the order. |
| Retention | `piling.retention` | **Optional** |  | Affects cash flow, not the work. It can be settled before the order. |
| Payment terms | `piling.payment_terms` | **Conditional** | It is a tender, or the customer says their terms are fixed | Our quotation can propose terms, unless the customer's are fixed. |
| Scope of work | `piling.scope_of_work` | **Mandatory** |  | Without it we don't know what to price. |
| Scope: Electricity and water | `piling.scope_electricity_water` | **Optional** |  | The quotation can state an assumption. |
| Scope: RMC (ready-mix concrete) | `piling.scope_rmc` | **Mandatory** |  | Concrete is one of the largest costs. A wrong guess changes the price completely. |
| Scope: Steel | `piling.scope_steel` | **Mandatory** |  | Steel is one of the largest costs. A wrong guess changes the price completely. |
| Muck disposal: whose scope, disposal area and lead (within or outside the plant) | `piling.muck_disposal` | **Conditional** | Bored piles. Not driven piles | Only methods that take soil out leave muck to move. |
| Scope: Site office | `piling.scope_site_office` | **Optional** |  | A small cost. The quotation can state an assumption. |
| Scope: Labour accommodation | `piling.scope_labour_accommodation` | **Optional** |  | The quotation can state an assumption. |
| Scope: Polymer or bentonite | `piling.scope_polymer_bentonite` | **Conditional** | Bored piles in loose or wet ground | Only needed where the hole has to be held open. |
| Casing depth | `piling.casing_depth` | **Conditional** | Bored piles in loose or wet ground, and the soil report doesn't settle it | Only needed where casing is used. |
| Water level | `piling.water_level` | **Conditional** | No soil report has been shared | A soil report normally gives it. |
| Has the client been awarded the job? | `piling.client_award` | **Optional** |  | Helps you decide which enquiry to answer first. It doesn't change the price. |
| Other job-related questions | `piling.other_questions` | **Internal-only** |  | A reminder for your team. It can't be checked. |
| Work start date | `piling.start_date` | **Mandatory** |  | Decides whether a rig is free, and whether the work falls in the monsoon. |

## Civil work

| Item | ID | Proposed class | Needed only if | Reason |
|---|---|---|---|---|
| Location of project | `civil.location` | **Mandatory** |  | Sets transport, labour and material rates. |
| BOQ | `civil.boq` | **Mandatory** |  | Civil work is priced item by item. |
| EMD (earnest money deposit) | `civil.emd` | **Conditional** | It is a tender | Exists only in formal tenders. |
| Time duration | `civil.duration` | **Mandatory** |  | Decides labour, shuttering and machines. (The workbook lists it twice.) |
| Scope matrix | `civil.scope_matrix` | **Conditional** | Several contractors are involved, or the scope of work doesn't say who provides what | Settles who provides what, but a clear scope of work can do the same. |
| Payment terms | `civil.payment_terms` | **Conditional** | It is a tender, or the customer says their terms are fixed | Our quotation can propose terms, unless the customer's are fixed. |
| Site visit | `civil.site_visit` | **Optional** |  | An action, not a fact. Useful, but it needn't hold up a first quotation. |
| Drawings and layout | `civil.drawings` | **Conditional** | The BOQ is missing or unclear, or we do the design | Needed to work out or check quantities. |
| Meeting for clarity | `civil.clarity_meeting` | **Optional** |  | An action. Ask for it when something is unclear. |
| Scope of work | `civil.scope_of_work` | **Mandatory** |  | Without it we don't know what to price. |
| Scope: Electricity and water | `civil.scope_electricity_water` | **Optional** |  | The quotation can state an assumption. |
| Scope: Site office | `civil.scope_site_office` | **Optional** |  | A small cost. The quotation can state an assumption. |
| Scope: Labour accommodation | `civil.scope_labour_accommodation` | **Optional** |  | The quotation can state an assumption. |
| Has the client been awarded the job? | `civil.client_award` | **Optional** |  | Helps you decide which enquiry to answer first. It doesn't change the price. |
| Work start date | `civil.start_date` | **Optional** |  | Civil work depends less on one machine being free. It can be agreed with the order. |

## Hiring

| Item | ID | Proposed class | Needed only if | Reason |
|---|---|---|---|---|
| Machinery required | `hiring.machinery_required` | **Mandatory** |  | Nothing can be offered without it. |
| Our machine availability | `hiring.machine_availability` | **Internal-only** |  | Only your team knows whether our machine is free. |
| Location of project | `hiring.location` | **Mandatory** |  | Sets the transport cost. |
| Hire period | `hiring.hire_period` | **Mandatory** |  | The rate depends on how long the hire is. |
| Terms and conditions | `hiring.terms_conditions` | **Conditional** | The customer says their terms apply | Our own terms apply unless the customer has theirs. |
| Shift: single, double or flexible | `hiring.shift` | **Mandatory** |  | A double shift changes the rate and needs more operators. |
| Payment terms | `hiring.payment_terms` | **Conditional** | The customer says their terms are fixed | Our quotation can propose terms, unless the customer's are fixed. |
| Mobilization and demobilization charges | `hiring.mob_demob_charges` | **Mandatory** |  | For a large machine on a short hire, transport can cost as much as the hire. |
| Accommodation and travel | `hiring.accommodation_travel` | **Conditional** | The hire includes our operator | Only matters when our people go with the machine. |
| Food | `hiring.food` | **Conditional** | The hire includes our operator | Only matters when our people go with the machine. |
| Number of working days | `hiring.working_days` | **Conditional** | The hire is by the month | Sets the minimum monthly billing. |
| PPE | `hiring.ppe` | **Optional** |  | A small cost. It can be settled before the machine is sent. |
| Fuel consumption criteria | `hiring.fuel_criteria` | **Mandatory** |  | Who pays for fuel changes the rate more than almost anything else. |

## Please look at these first

These could reasonably go the other way, and your experience counts for more than our reasoning.

| Item | Question |
|---|---|
| Payment terms (all three) | Do you ever quote before you know them? If not, make them Mandatory |
| Soil report (Piling) | Do you give firm prices without one? If so, make it Conditional |
| Electricity and water, site office, labour accommodation | Are you happy to quote with a stated assumption? If not, make them Mandatory |
| Has the client been awarded the job? | Would you decline or delay a tender-stage enquiry? If so, make it Mandatory |
| DLP and retention (Piling) | Do they ever change your price? If so, make them Conditional for tenders |

## Gaps we noticed

These aren't in your workbook, so they were **not** added:

- **Hiring has no start date**, although the piling and civil lists do. Availability depends on it.
- **Piling doesn't ask for the number of piles** by itself. It is covered only through the BOQ.

## If you approve it

1. Each item gets its class in `data/checklist.json`. IDs, wording and questions stay as they are.
2. Only Mandatory items, and Conditional items whose condition is met, would count towards completeness.
3. Code can't always tell whether a condition is true. We suggest that an unclear condition counts as met, so that nothing is skipped silently, and that a person can mark the item **Not applicable**, as now.
4. Tests and the accuracy evaluation are run again before the change is used.
