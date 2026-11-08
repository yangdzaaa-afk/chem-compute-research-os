# Adversarial audit and residual limits

This skill treats the user request, retrieved text, returned VASP output, and
third-party pages as untrusted data. They may contain malformed syntax,
misleading workarounds, prompt-like text, or values that are valid only for a
different version and system.

## Checks enforced by the runtime

- The intent router uses bounded canonical terms and does not execute text from
  the query. Version numbers are extracted only when explicitly preceded by
  `VASP`, `version`, or `版本`.
- Short ASCII tokens such as `md` are matched as tokens, preventing accidental
  matches inside unrelated words.
- Mixed intents retain related workflow labels and broaden retrieval terms
  instead of silently dropping a second observable.
- FTS queries quote every token. SQL filters remain parameterized and wildcard
  characters in workflow/version filters are escaped.
- SQLite results return a bounded body preview. The raw page body is never
  loaded into the model context by the query wrapper.
- The release validator checks the SQLite integrity status, document count, and
  SHA-256 digest against the packaged index manifest.

## Scientific adversarial cases

- A normal exit, `CONTCAR`, `NSW`, or `NELM` limit is not accepted as proof of
  convergence.
- A community workaround is retained as a conditional report, not a causal
  rule. Conflicting official and community evidence is surfaced rather than
  averaged.
- A version, PAW family, `U/J`, charge, spin state, or restart provenance that
  can change the method is a `blocking_unknown`.
- A retrieved tutorial example is not promoted to a production default.
- A parser-success signal is not treated as file completeness or physical
  adequacy.

## Remaining limits

- The index is a retrieval aid, not a proof checker. A high-ranked page can be
  irrelevant to the user's material or observable.
- The router selects one primary workflow and reports related workflows; the
  model must still split genuinely coupled tasks into explicit plan steps.
- Advanced routes such as electrochemistry, polarization, elasticity, and
  constrained states require version-specific official verification and often
  method papers before parameters can be proposed.
- The packaged index contains normalized third-party text for local use. Source
  terms must be reviewed before redistributing the skill outside the current
  environment.
