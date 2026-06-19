# Source Registry

This registry records literature, structure, dataset, model, and external service providers that Chem Compute may integrate. It records provider metadata and secret references only. It must never store API keys, tokens, passwords, private keys, HPC credentials, or copied `.env` values.

| Provider ID | Name | Kind | Capabilities | Auth scheme | Secret env vars | Selected option | License/terms note | Status |
|---|---|---|---|---|---|---|---|---|
| provider.crossref | Crossref | literature_metadata | literature_search, citation_metadata | optional_api_key | CHEM_COMPUTE_CROSSREF_MAILTO | official API adapter candidate | Check Crossref etiquette, terms, and metadata license before production ingestion. | candidate |
| provider.openalex | OpenAlex | literature_metadata | literature_search, citation_metadata | optional_api_key | CHEM_COMPUTE_OPENALEX_EMAIL | official API adapter candidate | Check OpenAlex terms and polite usage guidance before production ingestion. | candidate |
| provider.semantic-scholar | Semantic Scholar | literature_metadata | literature_search, citation_metadata | optional_api_key | CHEM_COMPUTE_SEMANTIC_SCHOLAR_API_KEY | official API adapter candidate | Check Semantic Scholar API terms and rate limits before production ingestion. | candidate |
| provider.materials-project | Materials Project | structure_database | structure_search, structure_retrieval | api_key | CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY | official API adapter candidate | Check Materials Project API terms before production use. | candidate |
| provider.pubchem | PubChem | molecule_database | molecule_search, structure_retrieval | none | none | official API adapter candidate | Check NCBI/PubChem usage policy before production ingestion. | candidate |
| provider.rcsb-pdb | RCSB PDB | structure_database | structure_search, structure_retrieval | none | none | official API adapter candidate | Check RCSB PDB usage and citation policy before production ingestion. | candidate |

## Rules

- Store only secret references such as environment variable names.
- Record old project providers as candidates after inventory, then compare them against official APIs, maintained OSS clients, existing Chem Compute abstractions, and narrow new implementations.
- Do not scrape providers when an official API or downloadable dataset is available and suitable.
- Do not treat provider availability as evidence quality. Evidence level and claim eligibility are governed separately.
- Provider adapters must support dry-run or fixture replay tests before real network ingestion is enabled.
