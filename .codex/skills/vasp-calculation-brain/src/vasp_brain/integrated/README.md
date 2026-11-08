# Integrated source boundary

The runtime package currently contains original, standard-library implementations. No third-party source file is copied into this directory because the audited parser candidates require heavy dependencies or have a license/redistribution boundary that is not needed for the calculation brain.

The source audit and provenance records are in `references/source-manifest.json`, `references/source-catalog.json`, and `NOTICE`. If a future release directly reuses a small pure function, it must be placed here with the upstream path, exact commit, license, copyright notice, dependency audit, and local diff.
