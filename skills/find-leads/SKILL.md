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
   Where to look, by kind of sign: openings and moves in local business and neighbourhood press, the company's own
   news page, building permits and licence applications; hiring on the company's careers page and job boards;
   funding and acquisitions in trade press and press-release wires; tenders on public procurement sites; requests
   for help in public forums and community groups. Search each kind separately, with the place and the month.
   Prefer the company's own page over a report about it. Skip directories, for-sale listings and anything undated.
4. For each candidate, call `read_page` on the page carrying the sign (use `find` to jump to the company's name).
   Copy the full sentence that states the reason, exactly. The quote must itself say what is happening (opening,
   hiring, raising, moving): a sentence that only mentions the company is not a reason. Take the date from the
   page text. No printed date, or older than 45 days: drop it.
5. Every condition in the request (place, size, trade) must be shown by words you read. Pass each one to `save_lead`
   in `conditions` with those words and their page. A condition you cannot show: drop the lead.
6. Call `site_contacts` on the company's own website for a published email or phone. Never guess or build an
   address. For a named person's address you found published, `check_email` says whether the mailbox exists.
7. Call `save_lead` with `sign` (the kind of reason) and `conditions`. dazl re-reads the pages and refuses the lead unless the company, the sentence, the date and
   each condition are printed there. If it is refused, fix it from the page or drop it; do not argue with the check.
   Public records are often the earliest sign, before any announcement: a building permit for a fit-out, a licence
   application, a tender. For trades, suppliers and local services, look there first (city open-data portals,
   permit and licence searches, procurement sites). Keep one with `save_record`: the address or reference, the
   record's own wording and its date, from the page or data file that prints them. Then say who to ask for at that
   address, or find the applicant and save a normal lead too.
8. A record names a place, not a buyer. For each saved record, find who is behind it: search the address and any
   name in the record, read the result, then `save_record` again with `company` and `company_source_url` (the
   page that ties the name to the address), and a phone or email from `site_contacts`. If you cannot find who,
   say so and give the address as the lead.
9. Hand the kept leads to the `lead-reviewer` agent (dazl's independent reviewer) and wait for it. Do not review
   them yourself and do not argue with its verdicts. If you cannot start the agent, say the leads are unreviewed.
10. Finish with `my_leads` and show the person the leads that passed review: company, the dated reason in their words, the page,
   the email and how it was confirmed, and a two-sentence opener that refers to the reason. Say how many candidates
   you dropped and why. Offer `export_leads` for a spreadsheet.

Do not send anything to a lead. Writing to them is the person's decision.
