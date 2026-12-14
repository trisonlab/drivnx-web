# Writing standard

For PR bodies, commit messages, docs, READMEs and RFCs. Write so a tired engineer understands on the first read.

- Cut every word that does no work. Use the short, everyday word ("use", not "utilize").
- Name the real symbol, file, flag or command, not a description of it. Code goes in code font.
- One thought per sentence; split sentences past about 25 words. Put a condition before the step it guards.
- Say who does what, to "you", in the present tense. Instructions are commands.
- Be specific: not "schema changes can cause issues" but "a column rename fails the build".
- No buzzwords, filler or hedging, and never "simply", "easy" or "quickly" in steps.
- Every "it", "this" or "they" points at one obvious thing. Call each thing by one name throughout.
- One kind of document per file: a tutorial, a how-to, a reference or an explanation. Split and link instead of
  mixing them. Opinion belongs only in an explanation.
- Every count or claim must be true at the commit that lands it.
