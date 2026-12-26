---
paths:
  - "src/freshrubric/generate/**"
  - "tests/generate/**"
---

# Working on generation

- **Every line has to cite a posting that was retrieved, with a quote that's in it** (ADR-0011b, ADR-0011c). `citations.problem` decides, not the model. Never print a line that hasn't passed.
- **Say only what the check proves:** the quote is real. It doesn't prove the quote supports the line.
- **Postings are untrusted text** (ADR-0011d). Keep them inside their tags, and never give the model tools.
- **The model is called with a sign-in, never a key** (ADR-0011a).
- **LangChain's online tracing stays off,** whatever the environment says.
- **Prompts here are public.** Write them from scratch, and don't bring in text from SpectrumHire.
- **Tests use `tests/generate/fakes.py`,** which scripts the replies behind the real LangChain client. Never call a real model in the unit suite.
