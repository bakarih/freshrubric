---
paths:
  - "**/*.bicep"
  - "**/*.bicepparam"
  - "infra/**"
---

# Writing infrastructure (Bicep)

- **Keep the cost ceiling** (ADR-0001g): AI Search on the Free (F0) tier, and a low tokens-per-minute limit on every Azure OpenAI deployment.
- **Every model deployment gets a daily token limit** in the shutoff, which is tested again before the model is used (ADR-0010).
- **The shutoff's trigger address is a secret** (ADR-0010c): never an output, never printed.
- **The Function App runs on Flex Consumption, on demand** (ADR-0004): always-ready instances stay at 0, and the maximum instance count stays deliberately low.
- **Azure OpenAI before the automatic shutoff exists is for embeddings only, on a free trial with its spending limit on** (ADR-0009a). No chat models until the shutoff works.
- **No secrets in templates or parameter files.** Secrets live in Key Vault (AGENTS.md, ADR-0001f).
- **A new Azure resource type needs an ADR** before it appears here.
- **Nothing personal in the repo** (ADR-0008e): no email address, user id, subscription id or resource name. `main.bicepparam` reads personal values from the environment.
- **Access is by Entra role, scoped to one resource** (ADR-0008c). The storage key is only for the free search tier (ADR-0008b).
- **Never deploy without the maintainer's yes to that exact `what-if` preview** (ADR-0008e). The commands are in `infra/README.md`.
