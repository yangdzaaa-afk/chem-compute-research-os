# Integrated source policy

The current minimal release keeps the runtime self-contained and standard-library-only. Research repositories were downloaded and audited for direct reuse, but their parsers generally require NumPy, pymatgen, parsevasp, ASE, AiiDA, or workflow services. Those dependencies would violate the low-memory calculation-brain boundary, so their source is represented by provenance and rewritten behavior rather than hidden imports.

If a future change directly fuses a source file or function, copy it into an explicit `integrated/` path and add, in the same file, the upstream project, exact commit, source path, license, copyright, dependency audit, and local modifications. Add a fixture test that exercises the fused function without launching VASP or another project CLI. GPL or unclear-license code requires a separate compatibility decision and stays out of the default package.
