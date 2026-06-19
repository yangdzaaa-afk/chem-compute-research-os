# Architecture Map

```text
User / Codex / API
  -> chem_compute_cli
      -> chem_compute_campaign
          -> chem_compute_core.workflow
          -> chem_compute_core.plugin_registry
          -> chem_compute_vasp
          -> chem_compute_gaussian
          -> chem_compute_md
          -> chem_compute_ml
          -> chem_compute_knowledge
      -> chem_compute_ops

chem_compute_core
  -> PostgreSQL adapter port
  -> MinIO/S3 adapter port
  -> Qdrant adapter port
  -> NATS adapter port
  -> Redis adapter port
  -> Runner ports

Engine plugins
  -> external executables only through Runner
  -> artifacts only through ArtifactStore
  -> events only through Provenance/EventBus
```

## Forbidden shortcuts

```text
engine -> database direct writes without core repository/service
engine -> another engine package
engine -> CLI business logic
engine -> scripts/tools
campaign -> raw VASP/Gaussian/MD command construction
knowledge -> unregistered raw files
CLI -> direct scientific computation
```
