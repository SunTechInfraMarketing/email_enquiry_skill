# Checklist notes

Duplicates and unclear items in the source checklist. Nothing was deleted or merged. Please correct anything that isn't what you meant.

**Source.** The original workbook `Email Check List.xlsx`. [The reconciliation](CHECKLIST_RECONCILIATION.md) lists every one of its entries with our ID and what changed in the wording. None is missing.

To compare a newer version of the workbook:

```
.venv\Scripts\python tools\compare_workbook.py "path\to\Email Check List.xlsx"
```

It reports every entry that is new, changed or gone.

## Counts

| Checklist | Asked of the customer | For our team | Total |
|---|---|---|---|
| Piling work | 23 | 4 | 27 |
| Civil work | 15 | 0 | 15 |
| Hiring | 12 | 1 | 13 |

Your team finds out: monsoon period, mobilization, machinery and rigs, other job-related questions (all piling), and our own machine availability (hiring).

## Confirmed

| In the workbook | What it means |
|---|---|
| "Time Duration" is in the civil section twice, as no. 4 and no. 6 | One item |
| "our Avalablity" (Hiring) is in the customer's column | A check for our own team. It is never asked |
| "PEE" (Hiring) | PPE, personal protective equipment |
| "within plant/out of plan" (Piling, muck disposal) | Within or outside the plant |

## Points to confirm

| Items | What is unclear | What we did |
|---|---|---|
| **Which items are optional?** | The source doesn't say | Every customer item has to be settled before an enquiry counts as complete. [A proposal](CHECKLIST_CLASSIFICATION_PROPOSAL.md) is ready for your review |
| Mobilization | For our team in Piling, asked of the customer in Hiring | Followed the source |
| Machinery | For our team in Piling, asked of the customer in Hiring | Followed the source |
| Number of working days (Hiring) | Days in a month, or days in total? | Asked as days per month. **Hire period** covers the total |
| Qualification criteria (Piling) | Whose criteria? | Asked as the customer's criteria for contractors |
| Site visit, Meeting for clarity (Civil) | These are actions, not facts | Found only if the customer gives a date, a contact or a clear statement |
| Other job-related questions (Piling) | It can't be checked | Stays as a reminder for the team |

## Overlaps

| Items | What we did |
|---|---|
| **Scope of work** and the separate scope items, such as steel, RMC and site office | Kept all. The scope items are asked as one combined question |
| **Scope matrix** and the other scope items (Civil) | Kept all. A scope matrix could answer the others |
| **Terms and conditions** and **Payment terms** (Hiring) | Kept both |
| Location, BOQ, duration, payment terms, client award and start date are on more than one list | Each list keeps its own. If an email covers two lists, a shared question is asked once |

## One line, several answers

These count as found only when every part is answered: **Pile diameter and depth**, **Muck disposal** (whose scope, disposal area and lead), **Accommodation and travel**, **Mobilization and demobilization charges**, and **Electricity and water**.
