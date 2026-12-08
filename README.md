# dazl for Claude

Leads you can check. Your own Claude does the research; dazl re-reads every page and keeps a lead only when the
company, the exact quote and a date from the last 45 days are really there. An email is kept only when it is
published on the page you cite or its own mail server confirms the mailbox. Nothing is guessed.

## Install (Claude Code)

```
/plugin marketplace add GetFoolish/dazl-plugin
/plugin install dazl@dazl
```

Then ask: `Find me 5 leads. I sell <what you sell> in <where>.`

Needs Python 3.9 or later. dazl's tools call no AI model and send your leads nowhere: they are kept in
`~/.dazl/leads.json` on your own computer. Ask for "export my leads" to get a spreadsheet.

## What the tools do

| Tool | Does |
|---|---|
| `read_page` | Reads a public page, as dazl will check it |
| `site_contacts` | Lists the emails and phone numbers a company's own site publishes |
| `check_email` | Asks the address's mail server whether the mailbox exists, sending nothing |
| `save_lead` | Re-reads the evidence and keeps the lead, or refuses it and says why |
| `save_record` | Keeps a dated public record (permit, licence, tender) once its address, wording and date are found on the record itself |
| `my_leads`, `export_leads` | Your kept leads, and a CSV of them |

dazl does not contact anyone. Writing to a lead is your decision.
