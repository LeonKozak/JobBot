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
| 3. Email tracker | Read rejections and interviews from Gmail (read-only) and update the status | Agents | Statuses update after my approval |
| 4. Fit check | "How well does this job fit me?" using my CV | RAG | Fit score with reasons and sources |
| 5. Notifier | Summary when I start my laptop | Automation | Runs on its own for a week |
| 6. MCP | The table as a tool for Claude Desktop | MCP | Claude Desktop can read my jobs |

Blocks 3–6 are ideas for later, in any order. A block only starts when the one before is
finished.

## Evals (Block 2)
- 14 made-up job ads in `evals/cases/`, each with the correct fields checked by me, plus 5 real
  ads in `data/eval_cases/` (private).
- Score: accuracy per field (e.g. company 100%, work mode 80%).
- Prompt injection: ads with hidden instructions ("ignore your instructions and…") must
  not change what's extracted.
- Later: compare two prompts, or the local model vs a cloud model, on accuracy and speed.

## Out of scope (for now)
Fetching ads from URLs, applying for jobs, sending emails, multiple users, cloud hosting.
