# 9-Agent AI Hub

Unified multi-agent AI workspace combining seven mutually exclusive `Specialized Agent` workflows and three cross-cutting `Capability Toggle` modifiers in a single conversational interface.

## Language

### Conversation & Agents

**Specialized Agent**:
A primary, mutually exclusive agent persona selected for a `Thread` (General, Weather, Email Report, Google Sheets, Food Vision, Image Gen, or Coding).
_Avoid_: Sub-bot, tool persona, agent mode

**Capability Toggle**:
A cross-cutting feature modifier activated per `Turn` across any `Specialized Agent` (Web Search, RAG, or Voice).
_Avoid_: Plugin, add-on, secondary agent

**Thread**:
A persistent conversation owned by a `Visitor Identity` and permanently bound to one `Specialized Agent`, while allowing per-`Turn` `Model Profile` and `Capability Toggle` changes.
_Avoid_: Chat log, session history, conversation

**Turn**:
A single user-and-assistant exchange inside a `Thread`, carrying the user's input, active `Capability Toggle`s, staged `Attachment`s, selected `Model Profile`, and structured assistant output.
_Avoid_: Prompt-completion pair, message exchange, call

**Run**:
A tracked execution attempt of an interactive `Turn` or asynchronous background job, serving as the unit of token accounting, cost calculation, and execution status.
_Avoid_: AgentRun, execution blob, task log

**Run Context**:
An ephemeral, read-only execution envelope supplied to a single `Run`, holding resolved identity, active capabilities, and short-lived credentials without persisting across turns.
_Avoid_: Global context, mutable state, session bag

### Content & Workspace

**Attachment**:
A user-uploaded binary input (image, audio clip, or document) staged for consumption by one or more `Turn`s.
_Avoid_: File payload, upload blob, RAG document

**RAG Document**:
An uploaded document parsed, chunked, and indexed into a `Vector Store Provider` for grounded retrieval across `Turn`s.
_Avoid_: Knowledge attachment, uploaded context, PDF blob

**Artifact**:
A structured, rich output produced during a `Turn` (such as a spreadsheet preview, document citation, or generated code) and displayed alongside the conversation.
_Avoid_: Side panel item, canvas data

**Workspace Sheet**:
A per-owner structured spreadsheet workspace backing the Google Sheets `Specialized Agent`, operating either against a private connected drive or a `Guest Sandbox` copy.
_Avoid_: Spreadsheet cache, user table

**Workspace Credential**:
A delegated third-party workspace authorization held separately from `Visitor Identity` so connected tools (such as email or spreadsheets) can act on an owner's behalf.
_Avoid_: Login token, session credential, user identity

### Identity, Access & Spend

**Visitor Identity**:
The unified ownership key for a user's `Thread`s, workspace state, and spend, representing either an anonymous guest visitor or a signed-in account and supporting guest-to-account merge.
_Avoid_: Anonymous session, user profile, visitor cookie

**Guest Sandbox**:
A restricted, time-bounded execution mode for unauthenticated visitors that enforces usage quotas and simulates external side effects without personal `Workspace Credential`s.
_Avoid_: Demo mode, mock agent

**Budget Cap**:
A hard per-owner and global daily or monthly spend ceiling enforced in canonical billing currency before a `Run` begins, exempting zero-cost local models.
_Avoid_: Soft warning, turn limit, spend alert

**Thread Summary**:
A derived sidebar overview of a `Thread` carrying its preview metadata, counts, and search representation separately from the full turn history.
_Avoid_: Sidebar cache, thread card

**Daily Cost Rollup**:
A daily aggregate of canonical spend, token volume, and `Run` count tracked per `Visitor Identity` and globally for fast quota checks.
_Avoid_: Usage cache, billing log

### Models & Providers

**LLM Provider**:
A pluggable language-model runtime (cloud or local) selected through the provider abstraction to power agent reasoning and generation.
_Avoid_: Model client, model backend

**Model Profile**:
A selectable model belonging to an `LLM Provider`, annotated with its runtime tier (cloud or local) and declared capabilities such as tools, vision, speed, or reasoning.
_Avoid_: Model string, model config

**Vector Store Provider**:
A pluggable similarity-search engine responsible for storing and querying indexed `RAG Document` chunks.
_Avoid_: Embedding store, vector index

**Multimodal Provider**:
A pluggable service engine powering image understanding and image synthesis outside text-only `LLM Provider` calls.
_Avoid_: Vision client, image backend
