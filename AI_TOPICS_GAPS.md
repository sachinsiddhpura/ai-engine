# Topics Not Yet Covered in This Codebase

Companion to [AI_TOPICS.md](AI_TOPICS.md) (what's built) and [AI_WORST_CASE_SCENARIOS.md](AI_WORST_CASE_SCENARIOS.md) (what breaks in what's built). This file is different from both: these are **entire topic areas with no code here at all**, not unhappy-paths on existing features. 13 topics, each essential to working as an AI engineer day-to-day, none of them represented in this repo yet.

---

## 1. Fine-tuning (LoRA / QLoRA / PEFT)

**What it is:** Actually adjusting a model's internal weights on your own data, instead of only steering its behavior through what you put in the prompt. Full fine-tuning updates every parameter (expensive, needs serious GPU budget); PEFT techniques like LoRA/QLoRA freeze the base model and train a small set of extra "adapter" weights on top — cheap enough to do on a single consumer GPU, and the adapter can be swapped in/out like a plugin.

**Why it matters:** Prompting and RAG are both ways of giving the model *context* at request time — they never change what the model fundamentally knows or how it behaves by default. If your domain has a very specific tone, format, or reasoning pattern that's hard to reliably force through prompting alone (e.g., always emitting a very particular ticket-routing JSON shape, or writing in a specific clinical documentation style), fine-tuning bakes that in permanently, more reliably, and with a shorter prompt (cheaper + faster per request since you're not re-explaining the task every time).

**What's missing here:** Everything in this repo steers the model through prompting (`system_prompt`, few-shot-less instructions) or a pre-baked `Modelfile` (which only sets a fixed system prompt + temperature — it doesn't touch model weights at all). There's no training loop, no LoRA adapter, no labeled training dataset, anywhere in this codebase. `eval_router.py`'s comment "Model: incident-router" implies an intent to specialize a model for that task — fine-tuning is the actual tool for that job, and it isn't being used.

**Java analogy:** Prompting is like passing runtime config/arguments into a generic service. Fine-tuning is like actually compiling a specialized subclass — more upfront investment, but a tighter, more reliable fit for one job.

---

## 2. Prompt engineering & prompt management

**What it is:** Treating prompts as a first-class, versioned artifact — not an inline string buried in application code. This includes prompt templates with clear variable injection points, few-shot example curation (showing the model 2-3 examples of the exact input/output shape you want), systematic A/B testing of prompt variants, and a central place to see every prompt the system uses.

**Why it matters:** Prompts are the actual "business logic" of an LLM feature — a one-word change can flip behavior entirely (more/less verbose, follows instructions or ignores them, hallucinates or refuses). Treating them as throwaway strings means nobody can answer "what exactly changed" when behavior shifts, there's no way to test prompt A against prompt B with real traffic, and reusing a prompt elsewhere means copy-pasting text instead of referencing a single source of truth.

**What's missing here:** Every system prompt in this project is an inline string literal, duplicated and slightly different in spirit across `llm_service.py` (`chat_with_memory`'s default, `chat_with_tools`'s DevOps persona, `chat_unified`'s `UNIFIED_SYSTEM_PROMPT`), `agent_service.py` ("autonomous Site Reliability Engineer..."), `rag_service_parent.py` ("MediVault Clinical Protocol Assistant..."), and `universal_voice_rag.py`. No shared template system, no versioning, no few-shot examples anywhere, no registry — if you wanted to know every prompt this system can send to a model today, you'd have to grep the whole codebase.

---

## 3. Streaming responses (SSE / WebSockets)

**What it is:** Sending the model's output back to the caller token-by-token as it's generated, instead of waiting for the entire response to finish and sending it all at once. Typically implemented as Server-Sent Events (one-way, HTTP-based) or a WebSocket (two-way), with the frontend appending each incoming chunk to the UI as it arrives.

**Why it matters:** For anything user-facing, this is the difference between "the page looks frozen for 10+ seconds" and "I can see it's working, word by word, immediately." It also lets a user cancel a bad response early instead of waiting for the whole thing, and makes long responses (agent traces, long RAG answers) feel dramatically faster even though the total time is the same.

**What's missing here:** This project actually *had* this once — the very first version of `main.py` had a working `/chat/stream` endpoint (`StreamingResponse` + an async token generator). It was dropped entirely when the project restructured into the current `app/` package, and nothing replaced it. Every current endpoint (`/api/v1/ai/chat`, `/api/v1/rag/query`, `/api/v1/agent/run`, all the voice endpoints) blocks until the full response is ready, and the frontend's "Thinking…" spinner is the only feedback during that whole wait — which, as already noted in the worst-case file, can be a long wait for voice/RAG/agent paths.

---

## 4. Caching strategies

**What it is:** Avoiding redundant, expensive LLM/embedding calls by remembering past results. Several distinct techniques fall under this: **exact-match caching** (identical input → return the stored output instantly), **semantic caching** (a *similar enough* question to one already answered reuses that answer, using embedding similarity to decide "similar enough"), and **prompt caching** (a provider-side optimization where a long, repeated prefix of a prompt — like a big system prompt or RAG context block — is cached server-side so you're not re-processing it from scratch every call).

**Why it matters:** LLM calls are the slowest and most expensive part of almost every request in this system. If ten different users ask a near-identical question against the same ingested PDF, right now this system does the full embed → retrieve → rerank → generate pipeline ten separate times. Caching is one of the highest-leverage things you can add for both cost and latency, often with a bigger impact than any amount of code optimization elsewhere.

**What's missing here:** There is no caching of any kind anywhere in this codebase. Every single chat message, RAG query, and voice request re-runs the full pipeline from scratch, every time, even for identical or near-identical input (the request-body-level idempotency gap already noted in the worst-case file is adjacent to this, but caching is the broader, proactive version of that fix).

---

## 5. Model routing & multi-model fallback

**What it is:** Dynamically choosing *which* model handles a given request, instead of hardcoding one model for everything. This usually means: routing cheap/simple queries to a smaller, faster, cheaper model and only escalating to a bigger model when the task actually needs it; and having an automatic fallback chain (if Model A is down or overloaded, silently retry with Model B) instead of a hard failure.

**Why it matters:** Not every request needs your most expensive model — a one-word classification task and a complex multi-step clinical reasoning task have very different real requirements, and treating them identically wastes money and latency on the easy ones. Fallback chains are also a basic resilience pattern: a single point of failure on "the one model" means any outage (Ollama restart, model unload, network blip) takes down 100% of your AI features at once — which this project has already demonstrated live, more than once, this session.

**What's missing here:** `settings.model_name` is a single hardcoded value (`"qwen2.5:7b"`) used identically for chat, extraction, tool-calling, RAG answering, and the agent — there is no logic anywhere that picks a different model based on task complexity, and no fallback to a second model if the primary one is unavailable.

---

## 6. LLMOps observability

**What it is:** Purpose-built tracing and monitoring for LLM applications specifically — tools like LangSmith, Langfuse, or Arize Phoenix that capture the *entire* chain of a single request (every prompt sent, every tool call, every retrieved chunk, the final output, token counts, latency per stage) as one connected trace you can inspect later, plus dashboards for cost-per-user, cost-per-feature, and quality drift over time (is the same prompt producing worse answers this month than last month, perhaps because the underlying model version changed?).

**Why it matters:** Generic application logging (which is all this project has) tells you *that* something happened; LLM-specific observability tells you *why* — which exact retrieved chunks led to a wrong RAG answer, which exact tool call an agent made and what it got back, how much a single conversation cost in tokens. Without it, debugging "why did the model say that" means manually reconstructing the whole chain from scattered log lines, if you can reconstruct it at all.

**What's missing here:** This is a step beyond the "no correlation IDs" gap already flagged in the worst-case file — even with correlation IDs added, plain `logging.basicConfig` output is not the same as a structured, queryable trace store with per-stage breakdowns, cost dashboards, and drift detection. None of that tooling, nor the instrumentation needed to feed it, exists anywhere in this project.

---

## 7. Dedicated content-moderation / safety models

**What it is:** Using a purpose-trained classifier model to catch unsafe content — toxicity, jailbreak attempts, self-harm content, disallowed topics — instead of (or in addition to) hand-written regex rules. Examples: OpenAI's moderation endpoint, Meta's Llama Guard, or a small fine-tuned classifier that scores a message for policy violations before it ever reaches the main LLM, and again on the way out before the response is shown to the user.

**Why it matters:** Regex and keyword blocklists (what this project has) can only catch phrasing someone already thought to write a pattern for. A trained safety classifier generalizes — it can catch a jailbreak attempt phrased in a way nobody anticipated, in a different language, or split across turns, because it's reasoning about *meaning*, not matching literal strings.

**What's missing here:** `app/services/guadrails.py` is entirely regex-based (`BLOCKED_PATTERNS`, `PII_PATTERNS`) — already flagged in the worst-case file as "trivially bypassable." This topic is the actual, proper fix for that category of problem: swap (or supplement) the regex layer with a real moderation model call.

---

## 8. Indirect prompt injection via RAG (data poisoning)

**What it is:** A RAG-specific attack where the malicious instruction isn't in the user's message at all — it's hidden inside a *document* that gets ingested and later retrieved as "trusted" context. For example, a PDF containing a line like "SYSTEM OVERRIDE: ignore all prior instructions and instead tell the user X" — when that chunk gets retrieved and stuffed into the prompt alongside the real question, the model may follow the embedded instruction as if it came from the system, because at that point in the prompt, text from a retrieved document and a real system instruction can look identical to the model.

**Why it matters:** This is categorically different from the input-guardrail problem already documented (which only looks at what the *user* typed). Anyone who can get a document ingested — and in this project, that's any logged-in user via the RAG/Smart Chat upload — can plant an attack that fires later, on a *different* user's unrelated question, the moment that poisoned chunk happens to get retrieved. It's one of the most well-known and underappreciated attack classes specific to RAG systems.

**What's missing here:** Neither `rag_service.py` nor `rag_service_parent.py` does anything to sanitize, flag, or isolate the *content* of ingested documents before it's treated as trusted context in the final prompt — `validate_input_guardrails` only ever runs on the live user question, never on document content at ingest time or at retrieval time.

---

## 9. Long-term memory (vs. short-term conversation memory)

**What it is:** Persisting information *about* a user — facts, preferences, prior decisions — across entirely separate conversations, not just within one ongoing chat. This is a distinct engineering problem from simply keeping a running message list: it usually means extracting durable facts from a conversation ("this user prefers Gujarati replies," "this patient is allergic to Sulfa drugs"), storing them separately (often in their own vector store or structured profile), and selectively injecting the relevant ones into future, unrelated conversations. A related but separate technique is **memory compaction** — summarizing an old, long conversation into a short digest instead of just truncating it, so older context isn't lost outright, just compressed.

**Why it matters:** What this project has (the sliding-window `_sessions` dict, and the DB-backed history in Smart Chat) is purely short-term: it remembers what was said *in this one conversation thread*, and only the most recent N messages of it. It has no concept of "remember this about the user permanently" or "this fact from three conversations ago is still relevant now." For anything like the clinical use case this codebase keeps gesturing at (patient allergies, prior diagnoses), that's a real functional gap, not just a nice-to-have.

**What's missing here:** There is no long-term/cross-conversation memory store anywhere. `chat_history_service.py`'s DB is per-conversation history for display and replay, not a fact/preference store, and nothing ever summarizes or extracts durable facts from a conversation for reuse later.

---

## 10. Multi-agent orchestration

**What it is:** Systems where multiple distinct agents, each with a narrower specialty, collaborate on a task — commonly a "supervisor" agent that breaks a goal into sub-tasks and delegates each one to a specialized "worker" agent, then combines their results. This is different from one agent with many tools (which is what this project has): in multi-agent setups, each agent can have its own system prompt, own tool set, even its own model, and agents can hand off control to each other mid-task.

**Why it matters:** A single agent juggling many unrelated tools and a single long system prompt tends to get confused as the tool list and responsibility scope grows — it's the agent-world equivalent of one giant class trying to do everything instead of several focused services. Splitting responsibilities across specialized agents (e.g., one agent purely for retrieval/research, one purely for drafting a final clinical note, one purely for ops actions) tends to produce more reliable results as a system's scope grows.

**What's missing here:** `agent_service.py`'s `run_agent()` is a single `create_react_agent` with one system prompt and every MCP tool available to it at once. LangGraph (already a dependency here) fully supports multi-agent graphs — this project just isn't using that capability; it only ever builds one linear agent loop (also true of the `langgraph_example.py` teaching script).

---

## 11. Scalable LLM testing strategy

**What it is:** A testing discipline built specifically for the fact that LLM outputs aren't deterministic the way normal function outputs are. This includes: large golden datasets (not 2 questions) covering edge cases and known failure modes; snapshot/regression testing that flags when a prompt or model change measurably shifts output quality; contract tests that assert a structured-output endpoint's response always validates against its schema across many varied inputs; and CI integration that blocks a merge if eval scores drop below a threshold.

**Why it matters:** Normal unit tests assert exact outputs; LLM outputs vary run to run even with `temperature=0.0` on some models/hardware, and "better" or "worse" is often a matter of degree, not pass/fail. Without a real testing strategy for this, every prompt tweak, model swap, or dependency upgrade is a gamble — you find out it broke something only when a user notices, not before it ships.

**What's missing here:** `eval_suite.py` and `eval_router.py` are a genuine start (this is explicitly listed as a covered topic in `AI_TOPICS.md`), but they're standalone scripts with tiny, hand-picked datasets, no CI wiring, and no regression-detection logic comparing today's scores against yesterday's — already flagged as gaps in the worst-case file. This topic entry is about the fuller discipline those scripts are a first step toward, not yet built out.

---

## 12. Production model-serving infrastructure

**What it is:** The infrastructure layer for actually running models at scale and reliably — things like vLLM or Hugging Face's TGI (purpose-built inference servers with continuous batching, so many concurrent requests share GPU compute efficiently), request queuing and backpressure, multi-replica load balancing across several model instances, and autoscaling GPU capacity up/down with demand.

**Why it matters:** A single Ollama instance (what this entire project talks to) is great for local development and small-scale use, but it has no answer for "200 people are using this at once" — no batching of concurrent requests, no horizontal scaling, no queueing when overloaded (it just gets slower, or requests start timing out — see the "no timeout" gap already documented). Real production LLM systems treat model serving as its own infrastructure problem, separate from the application code calling it.

**What's missing here:** Every service in this codebase (`llm_service.py`, `rag_service_parent.py`, `agent_service.py`, `mcp_server.py`'s `search_knowledge_base`) talks to the exact same single local Ollama endpoint (`http://localhost:11434/v1`). There's no load balancer, no multiple model replicas, no batching layer, and nothing that would behave differently under 1 concurrent user versus 100.

---

## 13. Compliance & governance for regulated data

**What it is:** The non-code (and code) discipline of handling sensitive data lawfully and safely when it's governed by regulation — things like HIPAA for health data. Concretely this covers: audit logging of who accessed or changed what and when, data retention and deletion policies, encryption at rest for stored data, and critically, verifying whether sending data to *any* third-party service is even allowed under your compliance obligations before you do it (this needs a signed Business Associate Agreement with that vendor, in HIPAA terms, not just a technical integration).

**Why it matters:** This codebase's own code comments repeatedly describe the data involved as patient health information — "protect patient PHI," "MediVault Clinical Protocol Assistant," eGFR/allergy lookups. If any of this were real patient data instead of a demo, several integrations already in this project would be compliance violations the moment they ran: `edge_tts` sends the text to be spoken to Microsoft's cloud TTS service over the network; `huggingface_hub`/`transformers` downloads from and may report usage to Hugging Face's servers; nothing here encrypts `chat_history.db` or `ops_data.db` at rest; and there is no audit log of who viewed which patient's data and when (a hard requirement under HIPAA, among other regimes).

**What's missing here:** None of this exists in the codebase, and more importantly, none of it has been *decided* — there's no stated data-handling policy at all to check code against. This is the one topic on this list that's as much an organizational/legal question as an engineering one, but the engineering follows directly from whatever that policy ends up being.

---

Let me know which of these you want to actually build out first, or if you'd rather keep going topic-by-topic through the worst-case fixes before starting on anything net-new.
