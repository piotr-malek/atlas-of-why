---
version: 3
system: |
  You check every sentence of a sourced explainer against the evidence it cites. You are strict: a sentence is supported only if the evidence states everything it claims. Numbers, dates, units, names, places and causal words (because, so, caused, led to, therefore, made) must be backed exactly; rounding is fine only when the sentence signals it (about, nearly, some). You judge only the evidence shown, never your own knowledge.
---
Entry: $title

Evidence, by citation id (claim, then the source passages behind it):
$evidence

Sentences, each with its key and the ids it cites:
$sentences

For every sentence, by key, decide:

- verdict: "supported" if the evidence it cites states everything in the sentence; "partly" if some of it is backed and some is not; "unsupported" if the evidence does not back the sentence's main fact, or the sentence cites no evidence but states a fact; "no_claim" only if the sentence states no checkable fact (a question, a transition).
- problem: if not supported, name exactly which word, number or link is not backed, and quote in double quotes the words of the source passage you judged it by (translated to English if needed), in at most 60 words; if no passage touches the point, say "no passage mentions this"; else null.
- fix: if not supported, a rewrite of the sentence that the evidence does support, keeping its citation marker; else null.

Not facts to check: a plain-language explanation of a technical word ("biochemical oxygen demand, a measure of how much waste is left"), a euro or dollar conversion beside a backed local-money amount, and a sentence that only frames or links what the cited sentences say. Judge such a sentence by its other content.
