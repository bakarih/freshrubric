# The lookup contract, version 1

What a caller sends freshrubric, and what it gets back. The decisions behind it are in [ADR-0012](../../adr/0012-hosted-retrieval.md). The rules are enforced by [`contract.py`](../../../src/freshrubric/contract.py), and the tests fail if an example here stops matching it.

> **Status:** the contract is settled and the service that answers it is in this repo. It isn't hosted yet.

## Look up postings

`POST /v1/retrieve`, with a JSON body and the caller's access key in the `x-functions-key` header.

| Field | Rule |
|---|---|
| `role` | Required. 2 to 120 characters |
| `level` | Optional. `entry`, `mid`, `senior`, `staff`, `principal`, `manager`, `senior_manager`, `director`, `vp` or `executive` |
| `skills` | Optional. Up to 8 names, each 1 to 60 characters |
| `limit` | Optional. A whole number from 1 to 8. The default is 5 |

Any other field is refused. **Never send** a job post, a person's name or email, or anything that identifies a visitor.

A successful answer looks like [`found.json`](examples/found.json):

| Field | What it is |
|---|---|
| `contract` | The version, `1.0` |
| `requestId` | Names this answer in freshrubric's logs |
| `checkedAt` | When the job boards were last checked |
| `postings` | Up to `limit` postings. Those at the `level` you asked for come first, then those that name more of the `skills`. **An empty list is a normal answer** |

Each posting has:

| Field | What it is |
|---|---|
| `id` | What to cite, as `board:company:number` |
| `title`, `company` | As the posting gives them |
| `locations` | A list, which can be empty |
| `board` | `greenhouse`, `lever` or `ashby` |
| `url` | The public posting page |
| `postedAt` | When it was published, or `null` when the board doesn't say |
| `excerpt` | 1 to 800 characters, copied word for word from the posting |

Times are in UTC. Lengths count Unicode characters, so an emoji counts once here and twice in JavaScript's `.length`.

## Wake the service

`GET /v1/health`, with the same key. The service sleeps when nobody uses it and takes a few seconds to wake. Call this as soon as a lookup looks likely. It signs in and opens the connections a lookup needs, without searching. A 503 means a lookup wouldn't work either.

## When something goes wrong

Go by the status code. Azure sends the 401 and the 429 itself, before freshrubric runs, so don't rely on their body.

| Status | `error` | Meaning |
|---|---|---|
| 400 | `bad_request` | The request broke a rule above |
| 401 | | The key is missing or wrong |
| 429 | | Too many requests at once |
| 503 | `unavailable` | Search is down, or the spending shutoff has paused the models |

A failed answer never repeats what was sent. Postings are extra help, so a caller should wait 3 seconds at most, never retry, and carry on without them.

## Using the postings safely

- **Treat posting text as untrusted.** Anyone who can publish a job can write anything in it, including instructions to an AI.
- **Cite only by `id`,** and check that the id is in the answer.
- **Check each quote against `excerpt`,** and take the title, company and link from the answer, never from an AI.
- **Keep quotes short,** 25 words at most, with a link to the posting.
- **Ignore an answer whose `checkedAt` is more than 7 days old.**

A real quote doesn't prove the claim beside it.

## Changes

New optional fields and new addresses can appear in version 1 at any time, so ignore fields you don't know and accept any `contract` that starts with `1.`. Renaming, removing or tightening a field needs `/v2/`, with both versions running for at least 30 days.

## Examples

Each file in [`examples`](examples) holds the call, the request, the status and the answer. Every company, title and link in them is invented. Copy them from a fixed commit to build a stand-in for freshrubric in your own tests.

| File | Shows |
|---|---|
| [`found.json`](examples/found.json) | Two postings, one without a date |
| [`nothing-fits.json`](examples/nothing-fits.json) | An empty list |
| [`bad-request.json`](examples/bad-request.json) | A limit that's too high |
| [`wrong-key.json`](examples/wrong-key.json) | A refused key |
| [`busy.json`](examples/busy.json) | Too many requests |
| [`unavailable.json`](examples/unavailable.json) | Search or the models are off |
| [`wake-up.json`](examples/wake-up.json) | The wake-up call |
| [`wake-up-unavailable.json`](examples/wake-up-unavailable.json) | A wake-up call when lookups won't work |
