# AI Engineering Topics Covered in This Codebase

A survey of the AI-engineering concepts and techniques implemented across this project, with pointers to the files that demonstrate each.

## 1. Core LLM interaction patterns
- **Plain chat completions** via an OpenAI-compatible client pointed at a local Ollama server — [app/services/llm_service.py](app/services/llm_service.py)
- **Multi-turn memory** with a sliding context window — `chat_with_memory()`, same file
- **Guaranteed structured outputs** (JSON schema via `response_format=`) — `extract_ticket()`
- **Native tool/function calling** (decide → execute → synthesize loop) — `chat_with_tools()`, `chat_unified()`

## 2. Retrieval-Augmented Generation (RAG)
- **Basic RAG pipeline**: chunk → embed → store → retrieve → rerank → answer — [app/services/rag_service.py](app/services/rag_service.py)
- **Advanced hybrid RAG**: dense + sparse (BM25-style) vectors, RRF fusion, parent/child chunk hierarchy, cross-encoder reranking — [app/services/rag_service_parent.py](app/services/rag_service_parent.py)
- **PDF ingestion** (PyMuPDF/`fitz` text extraction) feeding both pipelines

## 3. Agentic workflows
- **ReAct-style tool-using agent** via LangGraph + MCP — [app/services/agent_service.py](app/services/agent_service.py)
- **Raw LangGraph mechanics**: `StateGraph`, nodes, conditional edges, reducers (`add_messages`) — [app/services/langgraph_example.py](app/services/langgraph_example.py)
- **Human-in-the-loop**: `interrupt()` / `Command(resume=...)` and checkpointing — same file

## 4. Model Context Protocol (MCP)
- **Standalone MCP tool server** (FastMCP, SSE transport) — [app/mcp_server.py](app/mcp_server.py)
- **MCP client** consuming remote tools dynamically — `app/services/agent_service.py`

## 5. Multilingual & voice
- **Speech-to-text** (Faster-Whisper) — [app/services/voice_transalation.py](app/services/voice_transalation.py), [app/services/universal_voice_rag.py](app/services/universal_voice_rag.py)
- **Machine translation** (NLLB-200) for any-language round-tripping
- **Text-to-speech** (edge-tts) with per-language voice selection
- **Language auto-detection** (`langdetect`)

## 6. Local / open-weights model inference
- **Direct `transformers` inference** off local weights, with 4-bit quantization (`bitsandbytes`) and CUDA/CPU device handling — [app/real_hf.py](app/real_hf.py)
- **Custom Ollama model** built from a raw GGUF + `Modelfile` (fixed system prompt/temperature baked in) — [custom_model/Modelfile](custom_model/Modelfile)

## 7. Evaluation / LLM-as-judge
- **Automated RAG evaluation** using an LLM judge scoring faithfulness + relevancy against a golden dataset — [eval_suite.py](eval_suite.py)
- **Structured-output / routing-accuracy benchmark** comparing model variants — [eval_router.py](eval_router.py)

## 8. Safety / guardrails
- **Prompt-injection pattern blocking** and **PII redaction** before hitting the LLM — [app/services/guadrails.py](app/services/guadrails.py)

## 9. Surrounding product engineering
Not AI-specific, but part of shipping this as a real system:
- FastAPI service layer across all the above capabilities
- SQLite persistence (ops data + chat history)
- Dummy/static auth for the unified chat console
- Docker packaging
- A hand-built web console (`static/`) unifying every capability above into one ChatGPT-style frontend

---

**Summary:** 9 major topic areas, roughly 18 distinct techniques, spanning the full stack from raw local-model inference up through agentic tool use, RAG, multilingual voice, evaluation, and safety.
