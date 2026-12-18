# JobBot: spec

## Goal
Paste a job description and get a clean row in my job tracker, filled in by a local AI
model and checked by me. Measure how accurate the model is.

## Why
I've applied for 60+ jobs and filled in my spreadsheet by hand every time. Copying company,
role, location and requirements out of each ad is slow, and my sheet got inconsistent
(typos, mixed formats, missing fields). I want the AI to do the copying and me to do the
checking.

## How it works
1. I run `python -m cli add` and paste a job description (plus the link, if I have one).
2. The local model returns the fields as JSON. pydantic checks it; if it's invalid, the
   program asks again (at most 2 retries).
3. The program shows me the fields. I type "y" to save, or "n" to cancel.
4. A new row is added to `data/jobs.xlsx`.
5. Later, I run `python -m cli check-email`. It finds replies in Gmail, and I type "y" to
   change a job's status (see "Email tracker (Block 3)").

## Design: a core plus blocks
- **Core** (`core/`): the `Job` model, the AI gateway (`llm.py`) and storage
  (`storage.py`). Built once.
- **Blocks** (`blocks/`): one folder per feature. Blocks only use the core, never each
  other, so each one can be added, changed or removed on its own.
- **Storage is hidden behind `storage.py`.** It starts as Excel (simple). If a later block
  needs history or faster lookups, the inside switches to SQLite and nothing else changes.

## Blocks
| Block | What | Shows | Done when |
| --- | --- | --- | --- |
| **1. Extract** | Paste a job description, check the fields, save a row | LLM, structured output, human approval | I can add a real job in under a minute |
| **2. Evals** | 14 made-up ads with correct answers → accuracy per field; injection tests | Evals | Accuracy table in the README |
| **v0.1: repo public** | | | |
| **3. Email tracker** | Read rejections and interviews from Gmail (read-only) and update the status | OAuth, LLM classification, human approval | Statuses update after my approval |
| 4. Fit check | "How well does this job fit me?" using my CV | RAG | Fit score with reasons and sources |
| 5. Notifier | Summary when I start my laptop | Automation | Runs on its own for a week |
| 6. MCP | The table as a tool for Claude Desktop | MCP | Claude Desktop can read my jobs |

Blocks 1–3 are done. Blocks 4–6 are ideas for later, in any order. A block only starts when the one before is
finished.

## Evals (Block 2)
- 14 made-up job ads in `evals/cases/`, each with the correct fields checked by me, plus 5 real
  ads in `data/eval_cases/` (private).
- Score: accuracy per field (e.g. company 100%, work mode 80%).
- Prompt injection: ads with hidden instructions ("ignore your instructions and…") must
  not change what's extracted.
- Later: compare two prompts, or the local model vs a cloud model, on accuracy and speed.

## Email tracker (Block 3)
A fixed series of steps, not an agent: the AI answers one question per email.

1. Get the emails received since the search date (30 days; the first run goes back further)
   that weren't checked before, oldest first.
2. Skip known job-alert senders (a private list in `data/job_alert_senders.txt`).
3. Keep emails that name a company or job title from the table, as whole words, and arrived on
   or after that job's `date_added`. Rejected jobs never match.
4. The local model picks one kind: rejection, interview, confirmation or other.
5. For a rejection or interview, I pick the job if several match, and type "y" to save.
6. Remember the email's ID, result and date in `data/checked_emails.json` (no email text).

- Login: Google OAuth with only the `gmail.readonly` permission.
- Evals: 21 made-up emails in `evals/email_cases/`, in English, 3 with hidden instructions.
- Known limit: a reply that names neither the company nor the exact job title is missed.

## Out of scope (for now)
Fetching ads from URLs, applying for jobs, sending emails, multiple users, cloud hosting.
