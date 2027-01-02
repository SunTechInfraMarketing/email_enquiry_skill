# Checklist reconciliation

Written by `tools/compare_workbook.py` from the original `Email Check List.xlsx`. Don't edit it by hand.

The workbook has **56 entries**. 19 are preserved word for word apart from capitals and punctuation, 36 have changed wording, 1 repeats another entry, and **0 are missing**. They make 55 checklist items.

"Modified" is about wording only. The exact original text is kept with each item in `data/checklist.json`.

## Piling work: 27 entries

| No. | Cell | Original text | Workbook column | Our ID | Our wording | Used as | Status | What changed |
|---|---|---|---|---|---|---|---|---|
| 1 | B3 | Location of Project | Check if available | `piling.location` | Location of project | Customer question | Preserved |  |
| 2 | D4 | Monsoon Period | Find out | `piling.monsoon_period` | Monsoon period at the site | Internal check | Modified | "at the site" added |
| 3 | B5 | Soil Report | Check if available | `piling.soil_report` | Soil report | Customer question | Preserved |  |
| 4 | B6 | Qualificaion Criteria | Check if available | `piling.qualification_criteria` | Qualification criteria | Customer question | Modified | Spelling |
| 5 | B7 | BOQ Available | Check if available | `piling.boq` | BOQ | Customer question | Modified | "Available" left out |
| 6 | B8 | Dia Depth | Check if available | `piling.diameter_depth` | Pile diameter and depth | Customer question | Modified | Written out: diameter and depth of the pile |
| 7 | B9 | Cut off Level | Check if available | `piling.cut_off_level` | Cut-off level | Customer question | Preserved |  |
| 8 | B10 | Time Duration | Check if available | `piling.duration` | Time duration | Customer question | Preserved |  |
| 9 | D11 | Mobilazition | Find out | `piling.mobilisation` | Mobilization | Internal check | Modified | Spelling |
| 10 | D12 | Machineries/Rigs Requiments | Find out | `piling.machinery_rigs` | Machinery and rigs required | Internal check | Modified | Spelling |
| 11 | B13 | Safe Load Capacity | Check if available | `piling.safe_load` | Safe load capacity of pile | Customer question | Modified | "of pile" added |
| 12 | B14 | DLP | Check if available | `piling.dlp` | DLP (defect liability period) | Customer question | Modified | Abbreviation explained |
| 13 | B15 | Retantion | Check if available | `piling.retention` | Retention | Customer question | Modified | Spelling |
| 14 | B16 | Paymant Terms | Check if available | `piling.payment_terms` | Payment terms | Customer question | Modified | Spelling |
| 15 | B17 | Scope of work | Check if available | `piling.scope_of_work` | Scope of work | Customer question | Preserved |  |
| 15.a | B18 | Electricy and water | Check if available | `piling.scope_electricity_water` | Scope: Electricity and water | Customer question | Modified | Spelling, and "Scope:" added because it is 15.a under Scope of work |
| 15.b | B19 | RMC | Check if available | `piling.scope_rmc` | Scope: RMC (ready-mix concrete) | Customer question | Modified | Abbreviation explained, and "Scope:" added (15.b) |
| 15.c | B20 | Steel | Check if available | `piling.scope_steel` | Scope: Steel | Customer question | Modified | "Scope:" added (15.c) |
| 15.d | B21 | Muck Disposal Scope and area with lead (within plant/out of plan) | Check if available | `piling.muck_disposal` | Muck disposal: whose scope, disposal area and lead (within or outside the plant) | Customer question | Modified | Reworded. "out of plan" means "outside the plant" (confirmed) |
| 15.d | B22 | Site Office | Check if available | `piling.scope_site_office` | Scope: Site office | Customer question | Modified | "Scope:" added (15.d) |
| 15.e | B23 | Labour Accomodation | Check if available | `piling.scope_labour_accommodation` | Scope: Labour accommodation | Customer question | Modified | Spelling, and "Scope:" added (15.e) |
| 15.f | B24 | Polymer/Bentonite | Check if available | `piling.scope_polymer_bentonite` | Scope: Polymer or bentonite | Customer question | Modified | "Scope:" added (15.f) |
| 15.g | B25 | Casing Depth | Check if available | `piling.casing_depth` | Casing depth | Customer question | Preserved |  |
| 15.h | B26 | Water Lelvel | Check if available | `piling.water_level` | Water level | Customer question | Modified | Spelling |
| 15.i | B27 | Have client got the job? | Check if available | `piling.client_award` | Has the client been awarded the job? | Customer question | Modified | Reworded, same meaning |
| 15.i | D27 | Other Job Related Questions | Find out | `piling.other_questions` | Other job-related questions | Internal check | Preserved |  |
| 15.j | B28 | Work Start Date | Check if available | `piling.start_date` | Work start date | Customer question | Preserved |  |

## Civil work: 16 entries

| No. | Cell | Original text | Workbook column | Our ID | Our wording | Used as | Status | What changed |
|---|---|---|---|---|---|---|---|---|
| 1 | B32 | Location | Check if available | `civil.location` | Location of project | Customer question | Modified | "of project" added |
| 2 | B33 | BOQ | Check if available | `civil.boq` | BOQ | Customer question | Preserved |  |
| 3 | B34 | EMD | Check if available | `civil.emd` | EMD (earnest money deposit) | Customer question | Modified | Abbreviation explained |
| 4 | B35 | Time Duration | Check if available | `civil.duration` | Time duration | Customer question | Preserved |  |
| 5 | B36 | Scope Matrix | Check if available | `civil.scope_matrix` | Scope matrix | Customer question | Preserved |  |
| 6 | B37 | Time Duration | Check if available | `civil.duration` | Time duration | Customer question | Duplicate | Same item as B35. Kept as one question |
| 7 | B38 | Payment Terms | Check if available | `civil.payment_terms` | Payment terms | Customer question | Preserved |  |
| 8 | B39 | Site Visit | Check if available | `civil.site_visit` | Site visit | Customer question | Preserved |  |
| 9 | B40 | Drawing and LAyout | Check if available | `civil.drawings` | Drawings and layout | Customer question | Modified | Plural |
| 10 | B41 | Meeting For Clarity | Check if available | `civil.clarity_meeting` | Meeting for clarity | Customer question | Preserved |  |
| 11 | B42 | Scope of work | Check if available | `civil.scope_of_work` | Scope of work | Customer question | Preserved |  |
| 11.a | B43 | Electricy and water | Check if available | `civil.scope_electricity_water` | Scope: Electricity and water | Customer question | Modified | Spelling, and "Scope:" added (11.a) |
| 11.b | B44 | Site Office | Check if available | `civil.scope_site_office` | Scope: Site office | Customer question | Modified | "Scope:" added (11.b) |
| 11.c | B45 | Labour Accomodation | Check if available | `civil.scope_labour_accommodation` | Scope: Labour accommodation | Customer question | Modified | Spelling, and "Scope:" added (11.c) |
| 11.d | B46 | Have client got the job? | Check if available | `civil.client_award` | Has the client been awarded the job? | Customer question | Modified | Reworded, same meaning |
| 11.e | B47 | Work Start Date | Check if available | `civil.start_date` | Work start date | Customer question | Preserved |  |

## Hiring: 13 entries

| No. | Cell | Original text | Workbook column | Our ID | Our wording | Used as | Status | What changed |
|---|---|---|---|---|---|---|---|---|
| 1 | B50 | What machiny is required | Check if available | `hiring.machinery_required` | Machinery required | Customer question | Modified | Reworded, same meaning |
| 2 | B51 | our Avalablity | Check if available | `hiring.machine_availability` | Our machine availability | Internal check | Modified | Spelling, and "machine" added |
| 3 | B52 | Location | Check if available | `hiring.location` | Location of project | Customer question | Modified | "of project" added |
| 4 | B53 | Time Period | Check if available | `hiring.hire_period` | Hire period | Customer question | Modified | Reworded: the period of hire |
| 5 | B54 | Terms & Conditon | Check if available | `hiring.terms_conditions` | Terms and conditions | Customer question | Modified | Spelling |
| 6 | B55 | Shift - Double / Single / Flexible | Check if available | `hiring.shift` | Shift: single, double or flexible | Customer question | Modified | Order changed |
| 7 | B56 | Payment Terms | Check if available | `hiring.payment_terms` | Payment terms | Customer question | Preserved |  |
| 8 | B57 | Mob and Demob charges | Check if available | `hiring.mob_demob_charges` | Mobilization and demobilization charges | Customer question | Modified | Abbreviations written out |
| 9 | B58 | Accommodation and travel | Check if available | `hiring.accommodation_travel` | Accommodation and travel | Customer question | Preserved |  |
| 10 | B59 | Food | Check if available | `hiring.food` | Food | Customer question | Preserved |  |
| 11 | B60 | How many days of working | Check if available | `hiring.working_days` | Number of working days | Customer question | Modified | Reworded, same meaning |
| 12 | B61 | PEE | Check if available | `hiring.ppe` | PPE | Customer question | Modified | Means PPE, personal protective equipment (confirmed) |
| 13 | B62 | Fule Consumption Creteria | Check if available | `hiring.fuel_criteria` | Fuel consumption criteria | Customer question | Modified | Spelling |

## Duplicate, unclear or inconsistent entries

| Items | Kind | What we found, and what we did |
|---|---|---|
| `piling.scope_of_work`, `piling.scope_electricity_water`, `piling.scope_rmc`, `piling.scope_steel`, `piling.scope_site_office`, `piling.scope_labour_accommodation`, `piling.scope_polymer_bentonite` | Overlap | 'Scope of work' also covers the separate scope items. Both are kept; the scope items are asked as one combined question. |
| `civil.scope_matrix`, `civil.scope_of_work`, `civil.scope_electricity_water`, `civil.scope_site_office`, `civil.scope_labour_accommodation` | Overlap | A scope matrix would answer the other scope items. All are kept. |
| `hiring.hire_period`, `hiring.working_days` | Ambiguous | 'Number of working days' could mean days per month or total days. It is asked as days per month; 'Hire period' covers the total. |
| `hiring.terms_conditions`, `hiring.payment_terms` | Overlap | Payment terms are usually part of terms and conditions. Both are kept. |
| `piling.mobilisation`, `hiring.mob_demob_charges` | Inconsistent | Mobilization is an internal check for piling but a customer question for hiring. Both follow the source. |
| `piling.machinery_rigs`, `hiring.machinery_required` | Inconsistent | Machinery is an internal check for piling but a customer question for hiring. Both follow the source. |
| `piling.qualification_criteria` | Ambiguous | The source does not say whose criteria. It is asked as the customer's criteria for contractors. |
| `piling.diameter_depth`, `piling.muck_disposal`, `hiring.accommodation_travel`, `piling.scope_electricity_water`, `civil.scope_electricity_water` | Compound | One line in the source asks for two or more facts. Each part must be answered before the item counts as found. |
| `civil.site_visit`, `civil.clarity_meeting` | Ambiguous | These are actions rather than facts. They count as found only when the customer gives a date, a contact or a clear statement. |
| `piling.other_questions` | Not checkable | An open reminder for the team. It always stays 'Not checked'. |
| `piling.location`, `civil.location`, `hiring.location`, `piling.boq`, `civil.boq`, `piling.duration`, `civil.duration`, `piling.payment_terms`, `civil.payment_terms`, `hiring.payment_terms`, `piling.client_award`, `civil.client_award`, `piling.start_date`, `civil.start_date` | Repeated | The same item appears in more than one checklist. Each keeps its own ID, and a shared question is asked once. |
| `civil.duration` | Duplicate | 'Time Duration' is in the civil section twice (B35, no. 4, and B37, no. 6). Confirmed: both rows are this one item. |
| `hiring.machine_availability` | Inconsistent | The workbook has 'our Avalablity' in the column 'Check if available' (B51), not in 'Find out'. Confirmed: it is for our own team, so it is internal. |
| `piling.muck_disposal`, `piling.scope_site_office` | Numbering | Both rows are numbered 15.d in the workbook. |
| `piling.casing_depth`, `piling.water_level`, `piling.client_award`, `piling.start_date`, `civil.client_award`, `civil.start_date` | Grouping | The workbook numbers these under 'Scope of work' (15.g to 15.j, 11.d and 11.e), although they are not about who provides something. They are asked as separate questions. |
| `piling.client_award`, `piling.other_questions` | Shared row | Row 27 has a customer item in column B and a team item in column D. They are separate items. |

## Problems

None. Every workbook entry has an item, and every item has a workbook entry.
