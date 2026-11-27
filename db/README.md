# AyurSutra Database Module

This module manages the PostgreSQL 16 database configuration, extensions, and schema for AyurSutra.

## Extensions Enabled (PRD Section 4 & Section 6.2)
- `btree_gist`: Exclusion constraints for appointment & room overlap locks (Phase 3).
- `vector` (pgvector): Document embeddings and semantic search (Phase 5).
- `pgcrypto`: Cryptographic hashing and token verification.
- `pg_trgm`: Trigram fuzzy text matching for patient deduplication (Phase 1).
- `unaccent`: Accent-insensitive text search.
- `fuzzystrmatch`: Soundex and phonetic matching for names.
- `uuid-ossp`: UUID generation.

## Host Port Binding
- Host Port: `5439` bound exclusively to `127.0.0.1` (`127.0.0.1:5439:5432`)
- Default DB: `ayursutra`
- Default User: `ayursutra_admin`
