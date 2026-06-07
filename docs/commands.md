# Command Reference

Run `monarch --help` for the main command groups, or `monarch <group> --help` for grouped
workflows. Legacy flat commands such as `monarch plan-reviews` still work, but the grouped
commands are easier to scan.

---

## Data

| Command | Description |
|---|---|
| `monarch init` | Run the setup wizard for credentials, taxonomy, profile, and doctor checks |
| `monarch pull` / `monarch data pull` | Pull transaction data from Monarch via the unofficial API |
| `monarch import [CSV]` / `monarch data import [CSV]` | Import and normalize a Monarch transaction CSV export |
| `monarch run [CSV]` / `monarch data run [CSV]` | Import if needed, then analyze and report. With no CSV, uses existing pulled/imported data |
| `monarch data analyze` | Analyze normalized transactions for review and rule opportunities |
| `monarch data report` | Render Markdown and CSV reports from the latest analysis |
| `monarch data recurring` | Detect recurring subscriptions, bills, transfers, and price drift |
| `monarch data income-overlay` | Classify transactions into salary, reimbursement, transfer, investment, or spending |
| `monarch data backup` | Back up data/ and reports/ before destructive operations |
| `monarch doctor` / `monarch data doctor` | Check local setup and artifact availability |

---

## Reviews

| Command | Description |
|---|---|
| `monarch review plan` | Plan category updates for Needs-Review transactions |
| `monarch review apply` | Apply the latest review plan to Monarch; supports `--dry-run` |
| `monarch review clear-plan` | Plan clearing Needs-Review on trusted categories |
| `monarch review clear-apply` | Apply the clear-review plan; supports `--dry-run` |
| `monarch review llm` | Run an LLM-assisted categorization pass |
| `monarch review llm-apply` | Apply the latest LLM review plan; supports `--dry-run` |

---

## Cleanup

| Command | Description |
|---|---|
| `monarch cleanup plan` | Generate taxonomy migration and merchant-consistency candidates |
| `monarch cleanup review` | Interactively accept, reject, or skip cleanup candidates |
| `monarch cleanup apply` | Apply the latest cleanup plan to Monarch; supports `--dry-run` |

---

## Rules

| Command | Description |
|---|---|
| `monarch rules suggest` | Analyze transaction history and suggest automation rules |
| `monarch rules apply` | Apply enabled rules from the latest suggestions; supports `--dry-run` |
| `monarch rules push <id>` | Push a single local rule suggestion into Monarch; supports `--dry-run` |
| `monarch rules list` | List all rules currently stored in Monarch |
| `monarch rules delete <id>` | Delete a rule from Monarch by ID; supports `--dry-run` |

---

## Portfolio

| Command | Description |
|---|---|
| `monarch portfolio` | Fetch and display portfolio holdings and allocation |

---

## Retirement

| Command | Description |
|---|---|
| `monarch init-profile` | Write a starter `profile.yaml` to the current directory |
| `monarch retire` | Generate a personalized retirement simulation HTML from `profile.yaml` |

See the [Retirement Simulator](retirement-simulator.md) guide for full details.

---

## Shared Expenses

| Command | Description |
|---|---|
| `monarch settle-up --month YYYY-MM` | Sum `Shared`-tagged transactions by account owner for a month and report who owes whom (50/50 split) |

Read-only. Attributes each shared transaction to the **owner of its account**
(`monarch pull` captures account ownership from Monarch's API). Reads
`data/normalized/latest/bundle.json` and writes a terminal summary plus an
itemized report to `data/shared/latest/` (`settle-up.json`, `report.md`,
`report.csv`). Refunds net out; transactions whose account has no owner — e.g.
CSV imports, which don't carry account ownership — are bucketed as Unknown with
a warning. Use `--tag` to match a tag other than `Shared`.
