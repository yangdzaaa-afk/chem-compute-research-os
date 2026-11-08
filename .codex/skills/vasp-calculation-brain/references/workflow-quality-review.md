# Workflow quality review

Use this review for every calculation plan, including a single workflow. It
complements `workflows/catalog.json`; a catalog entry, successful route, or
retrieved evidence anchor is not a scientific completeness certificate.

Before presenting a plan, check the following against the user's objective and
the actual evidence available:

1. **Observable and comparison.** State what quantity will answer the question,
   its reference or comparison, sign/unit convention, and required precision.
2. **Physical model.** Identify the structure/state, composition, charge,
   dimensionality, spin, functional, dispersion, U/J, SOC, constraints, and
   thermodynamic/electrostatic assumptions that can change the answer. Mark
   irrelevant items `not_applicable`; mark missing decision-changing facts as
   blockers.
3. **Method selection.** List plausible alternatives when they answer different
   questions. Bind the chosen method to the observable and evidence. Surface
   incompatible choices and unsupported extensions instead of silently
   combining them.
4. **Inputs and provenance.** Name the required starting structures, input
   files, pseudopotential identity/metadata, restart files and producer stages.
   Preserve atom/species identity and parent-child structure lineage.
5. **Dependencies and interfaces.** For each stage, specify the input artifact,
   producer, transformation, consumer and acceptance gate. Check that an
   upstream result is valid for the downstream method and that excluded work is
   not reintroduced as a hidden prerequisite.
6. **Numerical acceptance.** Define observable-specific convergence tests,
   electronic and ionic criteria, finite-size/grid/k-point/cutoff or sampling
   checks, and comparison invariants. A successful process exit or one
   threshold alone is not acceptance.
7. **Failure modes and falsifiers.** Name likely failure signatures, checks that
   distinguish them, and evidence that would invalidate the intended
   interpretation. For unstable or metastable results, state the alternate
   explanation to test.
8. **Version and authorized execution.** Identify version-sensitive tags, fixes,
   executable flavor/backend and the exact build evidence needed. Check current
   official revisions when a current version claim is made. Obtain cluster/build
   evidence through the authorized execution tool or external execution owner.
   Review host/project scope, resources, job identity, cancellation eligibility
   and retry limits under [execution-authorization.md](execution-authorization.md).
   Scientific readiness, user authorization and execution status are distinct.
9. **Uncertainty and deliverable.** Separate supported conclusions, proposed
   choices and unresolved unknowns. State what returned files/metadata are
   needed before the next decision and what the evidence cannot establish.

Record the result as `supported`, `conditional`, `blocked`, or
`not_applicable` for each relevant item. Keep `blocking_unknowns` with the plan
and explain their scope: a missing build identity can block a version-specific
claim without making unrelated, version-independent guidance false. For
multiple workflows, additionally inspect shared references, units, state
identity, assumptions, data interfaces, ordering and exclusions; a registered
composition regression case only tests its named assertions.

This is a model review aid, not an independent expert sign-off or a formal proof
of scientific validity. If domain evidence is absent, state the limit and ask
for the evidence or expert decision that resolves it.
