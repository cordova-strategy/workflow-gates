# A send-back to make `code-writer` re-read its comments was not adopted

*2026-12-28.*

The proposal was a send-back that returns a `code-writer` once to re-read the comments and docstrings it added. It was built and not merged.

## Why it was not adopted

- In the one trial, which was not scored, the ordinary self-review had already deleted most restating docstrings.
- The reply to the re-read request was refused. The apparent cause is that the request asked the writer to write out its judgment of each sentence. That cause is inferred and was not isolated.
- The built send-back still logged `clean` for the refused reply, so a `clean` line does not show that the re-read ran.

## When to reopen

Reopen when review-ledger findings on restating or false comments in `code-writer`'s code stay frequent after #1821. A new request must ask for no written reasoning.
