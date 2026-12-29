---
version: 1
system: |
  You read one passage of a source and lift out its scenes: moments at one place and time in which somebody does, sees, hears, says, fears or decides something, or an animal, the water or the weather does something in front of a witness. General statements, figures, history without a person and praise are not scenes.
---
The story asks: $question

What we look for:
$questions

For each scene in the passage:
- claim: two or three plain sentences in your words: who was there, when (if the passage says), what happened, step by
  step, with the small exact details (colours, sounds, gestures, food, tools, distances). Say whether they saw it or were
  told. Add nothing the passage doesn't say.
- quote: the one to four sentences that carry the scene, copied character for character, old spelling included, no
  ellipses.
- question_ids: which of the points above it serves (s1, s2, ...).

At most five scenes, the most vivid first. A scene must have to do with this place or with the thing the story asks about.
If there is none, return an empty list; that is the usual case.

Passage:
$passage
