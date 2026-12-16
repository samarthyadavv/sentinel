# Changelog

## v0.1.0 · 2026-12-16

Ask a question about a document and expand the citation to check the exact passage behind the answer.

- Added a [captioned walkthrough](docs/demo.mp4) using synthetic data.
- Added a [repeatable microbenchmark](scripts/benchmark.py) and documented local test results.
- 18 tests passed on PostgreSQL 16 with pgvector and Redis. Statement coverage was 74%. All three mock retrieval checks passed.
