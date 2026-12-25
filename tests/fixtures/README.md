# Test fixtures

Payloads in the exact shape each job board API returns, with **synthetic text** (ADR-0005d).

Each board's fixtures were built from real responses recorded on 2026-12-10. Greenhouse's pay ranges were added from responses read on 2026-12-25. The keys, types, nesting, escaping and quirks are kept as recorded. Every company name, title, description, URL and id is invented, so no third-party posting text is committed. The recordings themselves aren't in the repo.

| Board | Endpoint the shape comes from | Quirks kept |
|---|---|---|
| [Greenhouse](greenhouse/) | `GET boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true&pay_transparency=true` | `content` is HTML-escaped once after JSON decoding; timestamps carry a US-Eastern offset; `offices` is a list, and an office's `location` can be null; `metadata`, `requisition_id` and `education` can be null or missing; `pay_input_ranges` is on every job but often empty, holds amounts in cents, mixes yearly and hourly ranges without saying which, and one job can have several currencies |
| [Lever](lever/) | `GET api.lever.co/v0/postings/{site}?mode=json` | The top level is a bare array; no company name; `createdAt` is epoch milliseconds; plain-text fields use non-breaking-space lines as paragraph breaks; `salaryRange` and `categories.commitment`/`department` are absent on some postings; `workplaceType` can be `unspecified`; `allLocations` can repeat `location` |
| [Ashby](ashby/) | `GET api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true` | No company name; `isRemote` is true on a hybrid job; `compensation` is present but empty (null summaries, empty lists) when pay isn't published; a component's `currencyCode` can be null or absent; equity percentages carry a float `maxValue`; `secondaryLocations` can repeat the primary `location`; `address` keys vary and can be empty strings |

When a board's real shape changes, re-record it, update the fixture's structure, and keep the text synthetic.
