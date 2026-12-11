# Test fixtures

Payloads in the exact shape each job board API returns, with **synthetic text** (ADR-0005d).

Each board's fixtures were built from real responses recorded on 2026-12-10. The keys, types, nesting, escaping and quirks are kept as recorded. Every company name, title, description, URL and id is invented, so no third-party posting text is committed. The recordings themselves aren't in the repo.

| Board | Endpoint the shape comes from | Quirks kept |
|---|---|---|
| [Greenhouse](greenhouse/) | `GET boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` | `content` is HTML-escaped once after JSON decoding; timestamps carry a US-Eastern offset; `offices` is a list, and an office's `location` can be null; `metadata`, `requisition_id` and `education` can be null or missing |

When a board's real shape changes, re-record it, update the fixture's structure, and keep the text synthetic.
