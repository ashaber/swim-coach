# Research validator

Checks whether a source supports the claim that cites it. One claim, one source, one answer.
It helps sort the human review queue. It never clears an `UNREVIEWED` marker in `library/`; only a
person does that (`docs/research-workflow.md`).

This is a separate package because PR 3 needs a newer `anthropic` than the coach backend allows.

```
pip install -e "research/[dev]"
pytest tests/research -v
```

## Build plan

| PR | What it adds |
|---|---|
| 1 | Claim and verdict records, and the quote check |
| 2 | Fetching published abstracts by code, stored word for word outside git |
| 3 | The validator: one API call per claim, no tools. A failed call is never a verdict |
| 4 | The eval: 20 abstracts, each with a true and a flawed claim, to choose a model |
| 5 | Existing research: split library items into single claims with one source each and find an excerpt, so the validator can run on them |

Settled for later PRs:

- PR 3 tells the validator whether it has the abstract or the full text, and reports say "not found in
  abstract" rather than implying the claim is wrong.
- PR 3 sets effort and `max_tokens` explicitly. Both are part of the key for reusing saved results.
- PR 4 reports how often each model answers `unclear`, since that counts as catching a flawed claim.

## The quote check

An excerpt must appear in the stored source text as one unbroken run. Only typography may differ:
spacing, curly quotes and dash styles. It must not start or end inside a word or number, or leave
off a sign, a range or a comparison: "5% faster" is not a quote from "15% faster". It is strict, so a
rejected excerpt may just need a few more words.
