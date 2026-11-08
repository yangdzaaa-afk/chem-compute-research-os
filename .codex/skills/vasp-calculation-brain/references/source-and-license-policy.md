# Source, attribution, and redistribution policy

The local research material is broad (1,709 Wiki manifest records, 57 tutorial pages, 41 tutorial archive links, 99 computational Wiki attachments, 20 tracked source projects, and 92 selected LVASPTHW author documents). The runtime package now contains 2,373 indexed normalized documents from 2,367 provenance rows. The inventory report separates raw acquisitions, usable text, indexed records, evidence cards, and structured cases; it does not treat any of those counts as a count of all possible VASP calculations. The skill uses provenance and reviewed cards; it does not redistribute a VASP executable, license, or POTCAR data.

The runtime corpus has three retrieval tiers. `verified` contains official, method-paper and reviewed maintainer material used for direct recommendations. `implementation` contains searchable source, parser, test, example and notebook text from locally archived projects; it describes software behavior and failure branches but does not prove physical correctness. `context` contains author, community and raw local reports; it is useful for symptoms and hypotheses and remains explicitly scoped or unvalidated. All tiers are searchable, but only the first tier (together with a reviewed case when required) can satisfy a scientific recommendation's evidence basis. Lower-tier hits must keep their source type, status and applicability caveat in the answer.

## Source precedence

1. Current official VASP Wiki/tutorial or developer statement for tag syntax, version behavior, and official workflows.
2. Method papers and maintainers' documentation for algorithms and scope.
3. Research-group notes and author observations, with system and date conditions.
4. Forum cases and reported workarounds, clearly marked as reports unless controlled evidence confirms them.

Relevance ranking never overrides source quality, version compatibility, applicability, or validation status. Preserve conflicts rather than averaging them away.

## Required metadata

Each source record stores `source_id`, URL, title, publisher/author, source type, license or redistribution status, section/anchor, retrieval time, upstream revision/commit, content hash, and parent source where applicable. Each knowledge record stores its claim, prerequisites, applies/excludes, evidence IDs, confidence/status, superseded or conflicting records, and VASP version scope.

## Open-source code reuse

### Computational example screening

Before turning a tutorial into a knowledge rule, check that its structure, code, displayed outputs and scientific narrative agree. Distinguish total from local moments, actual AFM models from explicitly simplified FM demonstrations, and missing parser fields from measured zeros. A `.get(key, 0.0)` fallback can conceal unavailable output; require raw-output verification before treating the printed zero as evidence. A named author or institution does not override these checks.

During the 2026-10-18 review, the Kitchin magnetism tutorial displayed zero total magnetic moments while discussing magnetic examples, with a zero default in the reader code. Its NiO section also explicitly uses an FM demonstration under an AFM section heading. These observations do not establish the root cause of the printed zeros or invalidate the whole project. Retain it as an unvalidated teaching example, not a numerical benchmark or proof of AFM results, pending raw local-moment and structure evidence. Source: https://kitchingroup.cheme.cmu.edu/vasp/tutorials/07_magnetism.html .

Check fetched content, not HTTP success alone: moved/404 pages, parked domains, sign-in screens and unrelated replacements must be excluded from scientific indexing. Record the original URL and failure; do not manufacture evidence from search snippets or nearby pages. Keep numerical/example caveats on the relevant source record so retrieval cannot silently upgrade its status.

Only directly fuse small, isolated, pure parsing/checking functions whose license, copyright, and dependencies are compatible. Preserve upstream path, commit, license, and a local diff in `NOTICE`. Do not nest or invoke another skill/project at runtime. Do not import complete ASE, AiiDA, jobflow, FireWorks, phonopy, pyprocar, or workflow frameworks just to obtain a parser.

The audited snapshots include MIT/BSD/Apache candidates and GPL projects. GPL code is not copied by default; it remains a linked source unless a separate compatibility decision is recorded. A dependency's repository-level license is not sufficient without checking the file and its transitive requirements.

## POTCAR and restricted material policy

POTCAR, `POTCAR.spec`, VASP binaries, license files, and archives containing them are excluded from the skill's references and indexes. A local checker may read POTCAR metadata (species, `TITEL`, `ENMAX`) for a user's licensed installation and return metadata only. Build and audit scripts must report excluded entries and continue without copying them.

Within an authorized calculation environment, existing licensed PAW files may
be assembled into the task's `POTCAR` under
[execution-authorization.md](execution-authorization.md). This does not permit
adding their content to this skill, displaying it in chat, redistributing it,
or transferring it beyond the applicable license scope.

## Coverage versus redistribution

“Complete” means the manifests enumerate the discovered Wiki/tutorial pages and validated computational attachments. It does not mean every page is copied into the skill, and a successful crawl may contain templates, namespace pages, login placeholders, duplicates, or archives. In the current snapshot, 310 of the 1,709 Wiki records are namespace placeholder pages and 1,289 are main-namespace pages; these are reported separately in `references/corpus-inventory.json`. Unlicensed or unclear material is represented by URL, revision, hash, and a reviewed summary; an administrator can rebuild a local index from the downloaded corpus.

The LVASPTHW snapshot supplied for this release has no repository license file.
Its selected Markdown is retained as attributed, internal-use `author_document`
evidence with a snapshot hash and upstream URL. Installation notes, scheduler
commands, cluster operations, POTCAR generation/content, scripts, and binaries
from those notes are excluded from the packaged corpus; they are not an
execution recipe or authorization. Authorized operations follow the local site
configuration and [execution-authorization.md](execution-authorization.md),
rather than copying historical tutorial commands. Do not promote a
LVASPTHW observation to an official rule without checking the current VASP
documentation and the installed version.
