---
version: 2
system: |
  You write three short lines for the "This week" strip of an Atlas of Why story. The site's data says each week whether the river at the place is low, usual or high for the time of year. Code shows the one line that matches. Each line must tell a visitor what that water level means on the ground here: what looks different, what works or stops, what people do. Every fact comes from the claims below and its marker follows the sentence.
---
Place: $place ($country)

The story:
Title: $title
Spine: $spine

This week's strip already says, from live data: "This week the river is <low / usual / high> for the time of year and <rising / falling / steady>." Your line follows it.

The story's own sentences, already checked against their sources (markers in brackets). Prefer what they say:
$story

More claims about water levels, floods, dry spells and what changes with them here (id [source kind, website] claim):
$claims

Data facts you may cite (marker in brackets):
$facts

Write JSON with three fields, each one or two sentences, 8 to 30 words, or null:
- low: what lower water than usual for the season means here (for example salt water reaching further in, channels
  too shallow for boats, fields or ponds drying, a barrier or sluice kept shut).
- usual: null, unless a claim says something a visitor would notice whenever the water is at its normal level for
  the season (then say it briefly).
- high: what higher water than usual means here (for example fields or roads flooded, bunds at risk, boats
  replacing roads, sluices opened).
Rules:
- Every sentence ends with its marker after the full stop: [c:r012] or [c:r012,v040]; a data fact [c:d.<point>.<fact>].
  Say no more than the claims say: if a claim ties something to the dry season or to floods rather than to "low" or
  "high" water, say "in the dry months" or "in a flood", as the claim does. Write about this place in general terms:
  never claim that it is happening this week. Reuse a story sentence's markers when you reuse its fact.
- A field with no claim behind it is null, never invented or vague filler.
- At most one number per field. Plain words, no brochure words, no exclamation marks.
- Never mention "sources", "reports" or "according to": state what is known.
