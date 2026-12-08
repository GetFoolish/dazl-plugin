---
name: find-leads
description: Find sales leads for a business - companies with a dated, public reason to buy now, each checked by dazl against the live page. Use when the person asks for leads, prospects, customers, who to sell to, or who to contact.
---

# Find leads with dazl

You do the research with your own web search. dazl's tools do the checking and keep the leads. A lead exists only
once `save_lead` accepts it; never present one that was refused or never saved.

1. Get the request: what they sell and where they want customers. If either is missing, ask once.
2. Decide who buys this, in two sentences. Say it to the person before you search.
3. Search for dated public signs from the last 45 days that the timing is right: a hire, an opening, a funding round,
   a move, a tender, a stated plan, a complaint. Aim for the number they asked for (default 5); look at three times
   as many.
4. For each candidate, call `read_page` on the page carrying the sign. Copy the quote exactly from what it returns.
   Take the date from the page text. No date, or older than 45 days: drop it.
5. Every condition in the request (place, size, trade) must be shown by something you read. Otherwise drop it.
6. Call `site_contacts` on the company's own website for a published email. Never guess or build an address.
   For a named person's address you found published, `check_email` says whether the mailbox exists.
7. Call `save_lead`. dazl re-reads the page and refuses the lead if the company or the quote is not on it. If it is
   refused, fix it from the page or drop it; do not argue with the check.
8. Finish with `my_leads` and show the person the saved leads: company, the dated reason in their words, the page,
   the email and how it was confirmed, and a two-sentence opener that refers to the reason. Say how many candidates
   you dropped and why. Offer `export_leads` for a spreadsheet.

Do not send anything to a lead. Writing to them is the person's decision.
