# AI-AAI V2 — Source Brief for the 4-Page Annual Report Section

**Audience of this file:** the document-writing agent that will draft the final ~4-page summary.
**Reporting window:** November 2025 – November 2026 (SMSVC 2025/26 cycle).
**Committee / project:** Virtual Safety and Training PTC — **Project #19, "Large Language Models for Incident Investigation"** (AI-Assisted Accident Investigation, "AI-AAI").
**Authors on last year's report:** Kyle Toth, John Moreland, Rohit Kumar Reddy Kovvuri, Jay Polra, Dhwanil Chauhan, Qingyun Pu, Chenn Zhou (CIVS, Purdue University Northwest).

Everything below was derived from (a) the 2025 SMSVC annual reports (CC, EAF, IM, LDL, RF, S&T) and (b) the V2 codebase in `safety-chatbot/`. Items I could **not** verify from code are collected in section 8 — do not state them as fact in the report.

---

## 1. What the report section must do

The 4 pages replace/extend last year's Project #19 write-up (S&T 2025 report, pp. ~14–17). The story to tell is a three-step evolution since November 2025:

1. **V1 (what last year's report described):** a single monolithic web app.
2. **V2 agentic system:** the monolith was broken into specialised, cooperating AI agents.
3. **V2 Sandbox:** a hosted trial version anyone can use with their own data; nothing persists after they leave. Currently hosted on a CIVS server for consortium members to try.

The reader is a consortium member (steel-plant safety/EHS and technical staff). They care about: what it does for a safety manager, whether data stays on-prem, whether they can try it, what is next, and what it costs/needs to deploy. Tone: engineering-report, third person, past tense for work done, concrete, no marketing language.

---

### 1a. Decisions locked in by the project lead (override anything below that conflicts)

- **Terminology:** call it a **multi-agent pipeline**. Do not write "fully agentic".
- **Pilot:** the Cleveland-Cliffs pilot was **never launched**. State plainly that it did not take place and remains future work. Do not imply any field validation, user study, or feedback round.
- **Hosting link:** the lead will give the writer the URL of the hosted sandbox directly. Use it as supplied. Do not describe host hardware.
- **Root-cause analysis (RCA):** since July 2026 the team's main effort has moved to an **RCA pipeline**. It is large enough to be a **separate study under the same SMSVC safety umbrella**, with its **own brief and its own write-up**. It is **not built into AI-AAI V2 yet**; once developed it will be wired in as the next stage after report submission.
  - In *this* 4-page section, RCA gets **one short forward-looking paragraph (about 4-6 lines) in Conclusions or Future Work**, plus one sentence in the executive highlights. State only that it is under separate study and will be integrated later.
  - Do **not** describe RCA design, methods, results, or code here; none of it is in the V2 repo and it is covered by its own brief. Do not claim any RCA capability exists inside V2 today.
  - Suggested seed: *"Since mid-2026 the committee has concentrated on a root-cause-analysis pipeline that builds on the structured reports and similar-incident retrieval described here. Because of its scope it is reported as a separate study (see companion section) and will be integrated into AI-AAI once validated."* Adjust the cross-reference to match the companion section's actual title.

---

## 2. How the other reports present their work (style guide to imitate)

All six 2025 reports are authored by CIVS and follow the same house style:

- **Header block:** title, "SMSVC 2025 Annual Report", Project Technical Committee names, CIVS address/contact.
- **Standard section skeleton** (S&T uses it per project; the CFD reports use a fuller version):
  `Introduction / Methodology and Workflow Changes → Work Completed and Updates → Results and Findings → Conclusions and Impacts / Expected Outcomes → Planned Future Work`.
  CFD reports add *Project Outcomes*, *Contributions to Fundamental/Technical Knowledge*, *Applications and Potential Impacts*, *Future Work*.
- **Numbered sub-headings inside Methodology** (S&T #19 used 1–7: Architecture & Data, Conversational Interface, Extraction, UI/UX, Deployment, Testing & Validation, Reuse). Mirror that numbering so the reader can compare V1 → V2 side by side.
- **Bullets for outcomes and future work**, short prose paragraphs for rationale.
- **Figures are numbered and captioned** ("Figure 11 – LLM Incident Report Model"). S&T 2025 had 15 figures across ~23 pages; Project #19 had only 2 (an architecture diagram and a report-summary screenshot). For V2, plan **3–4 figures** (see section 7).
- **Impact framing:** reports close with numbered *expected impacts* (e.g. S&T #15: higher efficacy, faster iteration, audit readiness, scalability). Do the same.
- **Cross-committee reuse language:** S&T #19 stressed modular reuse ("narrative parsing could feed training simulators / hazard recognition"). Keep this; V2 makes it stronger (the vision agent is directly adjacent to Project #17).
- **Don't put credentials, internal IPs, DB passwords or the demo login in the report.**

### Baseline: what last year's Project #19 section said (so V2 can be contrasted precisely)

| Topic | 2025 report (V1) |
|---|---|
| Backend | Django web framework, relational DB, JSON-stored reports |
| Front end | HTML / JavaScript / Bootstrap; chat pane + sidebar of structured fields + dashboard |
| AI | LLM conversation; NER + keyword matching for extraction; "voice input in future versions" |
| Retrieval | RAG over a **FAISS** vector DB of historical reports |
| Operations | Session IDs for pause/resume, role-based dashboards (user/admin), flagging of incomplete reports, file upload |
| Deployment | Web app in CIVS local test environment; local-server or cloud options discussed |
| Validation | Mock datasets only; **field test at a Cleveland-Cliffs facility planned** |
| Stated future work | Cleveland-Cliffs pilot; user feedback; **voice input + image/video attachments**; **PDF/Word export**; expand retrieval DB; engage more members; **root-cause analytics dashboard**; training/onboarding material |
| S&T summary bullets | "Completed Don Daily Grant Reporting and proof of concept"; "finished proof of concept built into a local webserver format for testing" |

---

## 3. V2 technical facts (verified in code)

**Stack (README + `backend/config.py`, `.env`):** FastAPI backend, React + Vite + Tailwind front end, PostgreSQL 16 (Alembic migrations), Ollama running **`qwen3.5:9b`** locally (temperature 0.1, thinking disabled), **`nomic-embed-text`** embeddings (768-d) into **Qdrant** (cosine), **MinIO** S3-compatible object store for photos, **faster-whisper "base"** (CPU, int8) for speech-to-text. README states: *fully on-premise — no cloud, no external APIs*. JWT auth with roles `user`, `admin`, `coder`.

**What changed vs V1 (the "monolith → agents" story):**
- Django → FastAPI with one router per concern (`chat`, `reports`, `vision`, `historical`, `dashboard`, `notifications`, `transcribe`, `sandbox`, `users`, `unfinished`).
- FAISS → Qdrant (persistent, filterable by payload, so baseline vs sandbox scoping happens inside the vector query).
- Bootstrap → React SPA (Chat, Dashboard, Report review, Admin, Login pages; light/dark theme; mobile-responsive pass committed 2026-06-25).
- Hosted LLM-agnostic prompts → a local 9B model with all prompt logic in `backend/agents/`.
- NER/keyword extraction → LLM-based structured extraction (JSON-only extractor agent).

### 3.1 The agents (this is the heart of the "agentic" section)

Located in `backend/agents/`. Each is a narrow, single-purpose LLM role (or deterministic helper) coordinated by the FastAPI routers. Describe them as a table or pipeline.

| # | Agent | File | Job | When it runs |
|---|---|---|---|---|
| 1 | **Conversation (investigator) agent** | `smart_intake.py` (`CONVERSATION_PROMPT`) | Interviews the worker in natural language; asks at most **two** follow-ups per turn; never re-asks answered items; emits a `CONV_READY` signal when it believes everything is covered | Every chat turn |
| 2 | **Extractor agent** | `smart_intake.py` (`EXTRACTOR_PROMPT`) | Reads the whole conversation and returns **JSON only**: incident type (Personal Injury / Near Miss / Equipment Damage), a running 2–4 sentence narrative, and field values (never overwrites already-collected fields; infers shift from time; strict Yes/No for SIF) | Every chat turn, right after agent 1 |
| 3 | **Orchestration / readiness logic** | `smart_intake.py` (`process_message`) | Reconciles agents 1 and 2 with a **four-rule arbitration**: both ready → confirm; neither → continue; extractor ready but conversation not → keep going, force confirm after 3 turns; conversation ready but extractor missing fields → inject the missing-field list back into the interviewer. Also detects "that's all / nothing more" phrases and shows a confirmation summary | Every turn |
| 4 | **Flagging** | `flagging.py` | Flags a report for admin attention if ≥3 required fields are empty | On submit |
| 5 | **Similarity agent (RAG)** | `similarity.py`, `core/qdrant.py`, `core/embeddings.py` | Embeds the new report, retrieves top-5 similar past incidents from Qdrant (scoped to baseline + this user's sandbox); falls back to a weighted field-scoring search in PostgreSQL if the index is empty | On submit |
| 6 | **Corrective-action agent** | `corrective_actions.py` | Splits, normalises, de-duplicates and ranks corrective actions from similar past incidents; surfaces up to 5 as clickable suggestions to the worker | On submit |
| 7 | **Vision agent** | `vision_agent.py` | Multi-step image analysis with the local multimodal model: (1) image-quality gate, (2) scene analysis → observations typed `active_danger / contradiction / unreported_hazard / context` with severity, (3) priority selection → one natural question for the reporter, (4) field-suggestion prefill. Four trigger contexts: `cold_start`, `mid_intake`, `post_submission`, `admin_review`. If nothing is found it describes the scene so the user can confirm location etc. | When a photo is attached (during or after the report) |
| 8 | **Vision reasoning gate** | `vision_reasoning.py` | Background task after submission: decides whether a photo would materially help (severity ≥ medium or SIF case; deliberately conservative). If yes, opens a "vision thread" and notifies the reporter with what to photograph | After every submission |
| 9 | **Vision conversation agent** | `vision_conversation.py` | Handles the reporter's reply to the photo question; classifies resolution (`confirmed / corrected / escalated / dismissed / pending`); **amends the report fields** with an audit trail (old value, new value, reason, timestamp); records confirmed unreported hazards as *secondary flags* and notifies the supervisor | Photo thread |
| 10 | **Witness-summary agent** | `witness.py` | Merges the reporter's conversation and nominated witnesses' free-text accounts into one prose incident summary (with deterministic fallback so the endpoint never fails) | On witness submission / admin "regenerate" |
| 11 | **Safety-briefing generator** | `core/ollama.py: generate_safety_briefing` | Produces a shift-ready verbal briefing for supervisors from the full case file | Admin action |
| 12 | **Notifier** | `notifier.py` | In-app notifications: new report → admins; "needs more info" → reporter; witness nominated → witness; photo requested → reporter | Event-driven |
| 13 | **Speech-to-text** | `core/whisper.py`, `routers/transcribe.py` | On-device transcription of recorded voice (webm/mp4/wav/ogg/mp3/m4a, ≤25 MB) into the chat box | Mic button in chat |

Design notes worth one sentence each in the report:
- **Two-call split (interviewer vs extractor)** replaced the V1/early-V2 per-field state machine (`intake.py` + `extractor.py`, still in the repo as the "standard" mode) where the bot asked for one field at a time with widgets. Smart mode (the "✦ Smart Report" button, `?mode=smart`) lets the worker narrate freely and the system works out what is still missing. **Both modes are selectable from the same dashboard in the sandbox**, which doubles as a built-in A/B comparison for members (see section 8, item 10).
- Calls are made **sequentially** because Ollama cannot serve parallel calls to the same model on this hardware (comment in code).
- Conservative-by-design behaviour in the vision gate ("better to miss an image request than to annoy reporters").
- Every output is a structured JSON record, so the same data feeds search, dashboard, export, and the vector index.

### 3.2 Report lifecycle and workflow (what a user/admin sees)

1. Worker opens chat → describes incident by **typing, voice, or photo**.
2. Interview → live structured fields → confirmation → summary → submit.
3. On submit (`routers/chat.py::_handle_submit`): flag check → format into `report_json` + `context_document` → similar-incident search → corrective-action suggestions → save to PostgreSQL → embed + upsert to Qdrant → notify admins → fire the vision gate in the background.
4. Admin review workflow: `submitted → under_review → approved / needs_more_info → closed`, with reviewer name, timestamp and note; "needs more info" pings the reporter.
5. **Witness workflow:** reporter or admin nominates another user; witness submits an account; AI summary regenerates.
6. **Unfinished reports:** save-progress / resume / discard (carried over from V1).
7. **Admin tools:** historical-incident upload from `.xls/.xlsx` (Personal Injuries, Near Miss, Equipment Damage; de-duplicated, NaN-sanitised, auto-embedded into Qdrant), report export to **JSON or CSV** with filters (date range, type, location, flagged), user management.
8. **Dashboard analytics:** total reports, flagged count, SIF cases, breakdown by type and severity, top-5 locations, 6-month trend.

Data model: `incident_reports` (report_json, context_document, flags, status/review fields, similar_incidents, witness_nominations), `historical_incidents`, `unfinished_reports`, `vision_threads`, `notifications`, `users`, `sandbox_sessions`.

---

## 4. The Sandbox version (verified in code — this is the newest milestone)

**Purpose:** let any consortium member trial the system with their own data without installing anything and without leaving data behind.

**How it works (`core/sandbox.py`, `routers/sandbox.py`, `frontend/src/api/sandboxId.js`, `client.js`, `App.jsx`):**
- Two data tiers: **Baseline** (permanent, shared, pre-seeded reference reports + historical incidents that everyone sees) and **Sandbox** (private, temporary, per visitor, layered on top of baseline).
- The browser generates a random sandbox ID on every full page load (not stored in localStorage/sessionStorage) and sends it as an `X-Sandbox-Id` header on every request. Each row (reports, historical incidents, notifications) and each **Qdrant vector** carries `is_baseline` / `sandbox_id`, so isolation applies to database queries, similarity search, analytics, export and notifications alike.
- Visibility rule: normal users/admins see *baseline + their own sandbox*; other visitors' data is invisible to them. A single locked-down **baseline-editor account** (role `coder`, auto-seeded at startup, cannot be created/edited/deleted through UI or API) is the only way to change the shared baseline.
- **Three cleanup paths — "no data is saved after they close the system":**
  1. Tab close/refresh → `pagehide` → `navigator.sendBeacon` to `/sandbox/cleanup-beacon` (best effort, unauthenticated by necessity, blast radius limited to the one random ID).
  2. "Reset My Sandbox" button on the dashboard → `/sandbox/reset` (reliable, confirmed by dialog).
  3. **Idle purge**: background task every 15 min wipes any sandbox idle > 2 h (`last_active_at` touched on every request).
  The wipe deletes the sandbox's reports, historical uploads, notifications **and the matching Qdrant vectors**, and never touches baseline.
- Baseline seeding: `scripts/seed_baseline_reports.py` creates 6 realistic example reports (burn injury, forklift near miss/SIF, crane-cable equipment damage, slip/fall, falling-object near miss, eye injury) under the baseline account, safe to re-run, `--force` to reseed. Historical Excel uploads by the baseline account become the shared retrieval corpus.
- Migration `add_sandbox_support.py` + `models/sandbox.py` (`sandbox_sessions` table).

**Hosting / operations:**
- `start_all.bat` is the one-click launcher on the CIVS machine (kills stale processes, starts Ollama, Qdrant, MinIO, FastAPI on :8000, Vite on :5173; project folder named `AIAAI_Sandbox` on the `civs_user` account).
- README documents an optional **Cloudflare Quick Tunnel** for sharing over the internet without the visitor installing anything.
- Everything (LLM, embeddings, vector DB, object store, STT) runs on the same host; no external API calls, so uploaded data never leaves the CIVS server.
- Suggested wording: "currently hosted on a CIVS server for consortium members to evaluate" — **get the exact access mechanism/URL and who may use it from the project lead before publishing** (see section 8).

---

## 5. Suggested structure and length budget for the 4 pages

Page budget assumes S&T report formatting (~11 pt, figures ~1/3 page each).

| Section | Approx. length | Content |
|---|---|---|
| **Project #19 — Large Language Models for Incident Investigation** (title) | – | – |
| **Executive highlights** (box or 4–5 bullets) | ¼ page | Monolith → multi-agent; sandbox trial; fully local; vision + voice added; what's next |
| **1. Background and motivation for V2** | ¼ page | Limits of V1 (single app, rigid field-by-field flow, text only, FAISS, no safe way for members to trial) |
| **2. Methodology and Workflow Changes** (numbered, mirror last year) | 1½ pages | 2.1 Agentic architecture (agent table + Figure A) · 2.2 Conversational intake: interviewer + extractor, four-rule arbitration · 2.3 Retrieval & corrective actions (Qdrant) · 2.4 Multimodal: voice + vision threads · 2.5 Review, witness, notification workflow · 2.6 Sandbox architecture (Figure B) · 2.7 Deployment & hosting |
| **3. Results and Findings (2025/26)** | 1 page | What now works end-to-end (screenshots: chat with live field sidebar, dashboard, report review with similar incidents, vision thread). Only claims supported by section 3/4 facts. |
| **4. Conclusions and Expected Impacts** | ¼ page | Numbered impacts (see below) |
| **5. Planned Future Work** | ½ page | Carry-forward items from last year + new ones (see 6) |

### Expected-impact statements the code supports (phrase as "expected", not measured)
1. **Consistency and completeness:** guided interview + completeness check + flagging means fewer missing fields per report.
2. **Learning from history:** every new report is automatically compared with past incidents and gets proposed corrective actions drawn from them.
3. **Lower reporting friction:** typing, speaking, or photographing; free narration instead of form-filling.
4. **Evidence-aware investigation:** photos are analysed for contradictions with the written report and for unreported hazards, with an audit trail of amendments.
5. **Data sovereignty:** all inference and storage on-premise — important for consortium members with sensitive incident data.
6. **Low-barrier adoption:** members can evaluate with their own data in the sandbox with zero residue.

---

## 6. Status of last year's promised future work (use for the "Planned Future Work" and "Results" sections)

| Item promised in 2025 report | State in V2 code | How to describe |
|---|---|---|
| Voice input | **Delivered** (faster-whisper, mic button in chat) | Done |
| Image / video attachments | **Images delivered** (MinIO storage + multimodal analysis); video **not** present | "Image attachments with AI analysis; video is future work" |
| Expand retrieval database with anonymised historical data | **Mechanism delivered** (Excel upload → de-dup → embeddings → Qdrant, backfill script); size of real corpus unknown | Describe capability; ask lead for record counts |
| Engage additional consortium members | **Enabled** by sandbox hosting | Describe as the mechanism; outcome TBD |
| Automated PDF/Word export | **Partly**: JSON and CSV export exist; **no PDF/Word generator found** | Say CSV/JSON delivered; PDF/Word remains future work |
| Root-cause analytics dashboard (cross-site trends) | **Partly**: dashboard has totals, type/severity mix, top locations, 6-month trend, SIF count; no root-cause analysis or cross-site view | Describe as foundation; root-cause analytics remains future work |
| Pilot at Cleveland-Cliffs facility | **Confirmed by lead: never launched** | State it was not launched; carry forward as future work |
| User feedback to refine question flow/terminology | Not evidenced in repo (prompt files were reworked, uncommitted changes add "I'm done" detection and a skip counter) | Confirm with lead |
| Training / onboarding material | README is the only onboarding doc | Future work |

### Natural future-work list for V2
- Pilot with a member plant using real data (Cleveland-Cliffs or other); capture the metrics last year promised: completion rate, average report time, missing-field count, compared with the manual process.
- **Root-cause analysis pipeline**: under separate study, to be wired into V2 after development (see 1a). Keep to the short paragraph described there.
- Cross-site trend dashboard.
- PDF/Word report export for audit packs.
- Video attachments and tighter coupling to **Project #17** hazard-recognition output (auto-create a draft report from a detected red-zone event).
- Larger/stronger local model and evaluation harness (currently one 9B model, sequential calls; latency scaling for concurrent users is a known constraint).
- Multi-site tenancy and SSO in place of local accounts.
- Multilingual intake (not in code today — only propose if the lead wants it).

---

## 7. Suggested figures (the writer should request/produce these)

| Fig. | Content | Source of truth |
|---|---|---|
| A | **V1 → V2 architecture**: monolith (Django + FAISS) on the left; V2 agent pipeline on the right (Interviewer → Extractor → Arbitration → Flag/Similarity/Corrective → Store → Vision gate → Vision thread; side agents: witness summary, briefing, notifier, Whisper) around Qdrant/PostgreSQL/MinIO/Ollama | Section 3.1 table |
| B | **Sandbox data model**: Baseline layer + per-visitor sandbox layers, X-Sandbox-Id header, three cleanup triggers (tab close, reset button, 2-h idle) | Section 4 |
| C | Screenshot: chat with live field sidebar and similar-incident / corrective-action chips | App UI (needs a fresh capture) |
| D | Screenshot: dashboard analytics (use baseline data) or report-review page with vision thread | App UI |
| (opt.) | Dashboard showing the standard report and "✦ Smart Report" buttons side by side, or the chat-page mode toggle, to illustrate the side-by-side comparison | App UI |

Screenshots must be taken from the sandbox using baseline/seeded data only — no real worker names.

---

## 8. Open questions / do-not-assert list (confirm with the project lead before publishing)

1. **Exact timeline** of V2 agentic rewrite and sandbox release. Git history only has 7 commits (2026-04-13 → 2026-07-07) and does not show the whole development; do not derive month-by-month claims from it.
2. ~~Hosting details~~ **Resolved:** lead supplies the link; no hardware description. Still do not include credentials. Number of trial users and who has access remain unknown; do not claim any.
3. ~~Pilot~~ **Resolved:** no pilot. Still unknown: outcome of the Don Daily grant reporting mentioned last year, and any informal user feedback. Do not claim any.
4. **Quantitative results**: no accuracy, latency, completion-rate, or time-saved measurements exist in the repo. Do not invent them. If the lead has numbers, add them to the Results section.
5. ~~"Fully agentic" wording~~ **Resolved: use "multi-agent pipeline".** In code the agents are LLM roles with fixed prompts, coordinated by deterministic Python rules in the routers; there is no autonomous tool-selecting planner loop.
6. **Model details**: qwen3.5:9b runs the text and the multimodal (vision) calls (same model setting is used for both). Confirm the vision model name before publishing a specific claim.
7. **Hardware**: lead said not to describe it. Omit. Avoid performance claims.
8. The "baseline editor" account and its login exist in the README — **leave out of the report**.
9. Uncommitted work in the working tree at time of writing: `smart_intake.py` (done-phrase detection, confirmation summary, loop guard), `seed_baseline_reports.py`, `start_all.bat`. Treat these as current but unreleased unless the lead says otherwise.
10. ~~Standard vs smart mode~~ **Resolved by lead:** both modes live side by side on the same dashboard so a visitor can run the original pipeline and the multi-agent pipeline on the same incident and compare. Verified: the dashboard has a standard report button and a "✦ Smart Report" button, and the chat page has the same two-way toggle. Standard = `intake.py` + `extractor.py` (original guided, one-field-at-a-time flow with input widgets). Smart = `smart_intake.py` (interviewer + extractor agents). Both feed the same downstream steps (flagging, similarity search, corrective actions, storage, notifications, vision gate); reports from smart mode are tagged `_mode: smart`, and resuming an unfinished report reopens it in the mode it started in.
    - Suggested framing: *"The sandbox exposes both the original single-pipeline intake and the new multi-agent intake on one dashboard, so members can compare the two on their own incidents."*
    - Wording caution: the lead calls the original "monolithic". In the report, describe the **original intake** as a single, fixed, field-by-field pipeline; avoid implying the whole V2 platform has a monolith inside it, since both modes share the same V2 backend and agents downstream.
    - Do not claim measured differences between the modes (no comparison data exists).

---

## 9. Ready-to-use phrasing seeds (edit freely)

- *"In 2025/26 the AI-AAI system was re-architected from a single Django application into a set of cooperating, single-purpose AI agents running on a local FastAPI service."*
- *"An interviewer agent converses with the worker in natural language while a separate extractor agent continuously converts the dialogue into the standardised Injury, Near-Miss, or Equipment-Damage record; a lightweight arbitration rule set decides when the report is complete enough to confirm."*
- *"After submission, retrieval agents compare the new case with historical incidents stored in a vector database and propose corrective actions that were used on similar events."*
- *"A vision agent reviews attached photographs for contradictions with the written report and for hazards the reporter did not mention, and asks the reporter a single targeted follow-up question; any resulting changes to the report are logged with the old value, new value and reason."*
- *"To let consortium members evaluate the tool safely, a Sandbox edition was created. Each browser session receives an isolated, temporary workspace layered over a shared baseline of example incidents; all sandbox data, including its vector embeddings, is deleted when the session ends, when the user presses Reset, or after two hours of inactivity."*
- *"All language, vision, speech and embedding models run on-premise, so no incident data leaves the host."*

---

## 10. Source map (for fact-checking)

- Last year's text: `SMSVC_SandT_AnnualReport_2025.pdf`, Project #19 (pp. ~16–18 of the PDF) and Conclusions/Planned Future Work.
- Style references: the other five 2025 PDFs (CC, EAF, IM, LDL, RF) for section skeleton and figure/caption conventions.
- Code: `backend/agents/*.py`, `backend/routers/{chat,reports,vision,sandbox,historical,dashboard,transcribe}.py`, `backend/core/{ollama,qdrant,embeddings,sandbox,whisper,minio}.py`, `backend/models/*.py`, `backend/scripts/seed_baseline_reports.py`, `frontend/src/{App.jsx,api/client.js,api/sandboxId.js,pages/*}`, `start_all.bat`, `README.md`.
