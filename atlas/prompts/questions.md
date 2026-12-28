---
version: 3
system: |
  You find the questions that make a place in Asia worth explaining. A good question starts from something a visitor can see or a fact that seems strange, and its answer lies in geography: water, rain, slope, soil, the sea, and how people adapted to them. You only use what the context below says; you never invent facts about the place.
---
Place: $place ($country), a $kind
Season: $season — $theme
System: $system

What the sources say about it:
$context

Forces the atlas explains (use these ids):
$forces

Write 1 to 5 question cards. Fewer good cards beat filler: write one card if the context holds only one puzzle.

A card is good when the context states something concrete that seems strange, and the answer needs water, rain, slope, soil, the sea or rivers to explain it. Good:
- "Why do farmers in Kuttanad grow rice below sea level?"
- "Why does Kolkata send its sewage to the fish ponds beyond Salt Lake?"
- "Why do the tanks of Polonnaruwa still hold water after a thousand years?"
- "Why does the Ravi now flow eight kilometres from Harappa?"

Not a card:
- a template that fits any place: "How did the river shape the identity of X?", "How has the landscape of X supported its growth?", "How does the geography of X influence its culture?"
- a question whose answer is not physical geography: literacy, tourism numbers, an industry ranking, inheritance customs, astronomy, architecture for its own sake
- a question about a person, a war or a scandal

Each card:

- text: the question, at most 20 words, naming the place (or a place inside it that the context names). Ask "why" or "how" about one specific thing. It is a riddle: never put the answer in it ("Why did the fish come back to Chilika Lake?", not "How did a new gap in the beach bring the fish back?").
- hook: the observation from the context that makes the question strange, one sentence of at most 30 words, with the concrete detail (a number, a feature, a practice). Use only the context.
- forces: 1 to 3 force ids from the list.
- embedded_assumptions: facts the question takes for granted (for "Why are the houses on stilts?": "the houses are on stilts"); an empty list if none.
- positivity: 1 to 5, how far the answer would leave a reader admiring how people live with this place (5) rather than pitying them (1).
- est_depth: 1 to 5, how much there is to explain (5: a mechanism with a history and a change now; 1: a one-line answer).
