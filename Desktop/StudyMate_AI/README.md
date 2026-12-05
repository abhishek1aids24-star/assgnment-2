# StudyMate AI — Multi-Agent Study Material & Quiz Generator

**Assignment 2: Multi-Agent Systems with RAG — Problem Statement 2**

StudyMate AI turns supplied course documents into cited study notes and multiple-choice quizzes. Three CrewAI agents collaborate in sequence, a separate A2A specialist reviews retrieved evidence, LangGraph controls the workflow and persists shared state, and n8n triggers generation and delivers the teacher-approved result by email. The workflow verifies that the message appears in a separate recipient test inbox before recording successful receipt.

> **Important:** The project is packaged with sample course documents and a complete local workflow. Live LLM calls, Gmail delivery, n8n execution and receipt verification require your own API key and account credentials. Those external actions cannot be verified until you configure them.

## 1. Assignment requirement coverage

| Assignment requirement | Implementation in this repository | Evidence to capture |
|---|---|---|
| CrewAI collaboration | `app/crew_agents.py`: Content Analyst → Quiz Creator → Accuracy Reviewer | Crew task outputs and agent roles in logs/screenshots |
| LangGraph nodes and edges | `app/workflow.py`: retrieve, A2A specialist, CrewAI, revise, human review, approved/rejected | `docs/workflow.mmd`; LangGraph state for a request |
| Conditional routing | Reviewer `APPROVE` / `REVISE` / `ESCALATE`; one revision loop; escalations go to teacher | Test one normal topic and one conflict topic |
| Persistent shared state | SQLite checkpoint file at `data/db/langgraph_checkpoints.sqlite3`, using request ID as `thread_id` | Show the same request resumes after teacher decision |
| A2A specialist in separate process | `api/a2a_server.py` on port 9001; client uses A2A 1.0 JSON-RPC `SendMessage` (the server also accepts the legacy `message/send` alias); Agent Card is published under `/.well-known/agent-card.json` | A2A server terminal log and HTTP request/response |
| RAG over supplied documents | ChromaDB + local Sentence Transformers embeddings; supports PDF, Markdown and TXT | Retrieved passage expanders with source/page or section citations |
| At least three distinct agents | Three CrewAI agents plus remote A2A Subject Specialist | Agent definitions in `app/crew_agents.py` and `api/a2a_server.py` |
| Missing evidence/conflicts | Explicit escalation flags and mandatory teacher exception reason for flagged approval | Request about a missing topic and request about `primary key NULL` |
| Human-in-the-loop approval | LangGraph `interrupt()` pauses at teacher review; approve/reject resumes the same thread | Teacher approval screen showing pending request and decision |
| n8n trigger and outcome log | `n8n/studymate_workflow.json` has generation and approval webhooks and API log calls | n8n execution history and application event log |
| Real email and receipt check | Gmail Send node followed by search in a separate test inbox; only message ID marks `verified_received` | Received message in test inbox + n8n search result + application status |
| GitHub submission files | README, sample docs, `.env.example`, `.gitignore`, exported n8n workflow, tests and diagram | Push the folder to your own GitHub repository |

## 2. Architecture

```mermaid
flowchart TD
    A[Student topic + course documents] --> B[RAG: ChromaDB retrieval]
    B --> C[A2A Subject Specialist - separate process]
    C --> D[LangGraph shared state]
    D --> E[CrewAI Content Analyst]
    E --> F[CrewAI Quiz Creator]
    F --> G[CrewAI Accuracy Reviewer]
    G --> H{Conditional route}
    H -->|Revise once| E
    H -->|Escalate / final draft| I[Human teacher review interrupt]
    I -->|Reject| J[Rejected; no email]
    I -->|Approve| K[n8n approval webhook]
    K --> L[Gmail send]
    L --> M[Search recipient test inbox]
    M --> N{Message found?}
    N -->|Yes| O[Receipt verified]
    N -->|No| P[Sent but not verified]
```

See [`docs/architecture.md`](docs/architecture.md) and [`docs/workflow.mmd`](docs/workflow.mmd) for expanded details.

### Agent roles

- **Content Analyst:** extracts key concepts from the retrieved passages and writes structured notes with source citations.
- **Quiz Creator:** writes the requested number of MCQs, each with four options, one answer, an explanation and a citation.
- **Accuracy Reviewer:** audits every question and citation against the retrieved passages and specialist report. It emits `DECISION: APPROVE`, `DECISION: REVISE` or `DECISION: ESCALATE`.
- **A2A Subject Specialist:** runs in a different Python process and independently checks evidence sufficiency and contradictions.

## 3. Requirements

### Software

- macOS, Windows or Linux
- **Python 3.12 recommended** (the selected CrewAI 1.15.46 release supports Python 3.10–3.13; Python 3.14 is outside its supported range)
- Node.js/npm only if you run n8n via npm; Docker is an alternative
- An n8n instance with Webhook, HTTP Request, IF, Wait, Respond to Webhook and Gmail nodes
- Internet access on first run to install packages and download the sentence-transformer model

### Accounts / credentials

- Groq API key with access to the configured `openai/gpt-oss-20b` model for live CrewAI and specialist LLM calls. A local-model implementation can be substituted, but the included `.env.example` is configured for Groq.
- Gmail Sender OAuth2 credential in n8n (the selected Gmail account is the sender identity).
- A **separate Gmail Test Inbox OAuth2 credential** in n8n for receipt verification.
- Self-hosted or cloud n8n instance with the workflow activated.

## 4. Setup on macOS (VS Code)

The user's Mac may already have Python 3.14. Create this project environment with Python 3.12 instead.

```bash
# Install Python 3.12 if needed
brew install python@3.12

# Open the extracted project folder in VS Code, then run:
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip wheel
pip install -r requirements.txt

# Create your local secrets file
cp .env.example .env
```

Edit `.env` and set at least:

```dotenv
GROQ_API_KEY=your_real_groq_key
DEMO_MODE=false
LANGGRAPH_STRICT_MSGPACK=true
TEST_INBOX_EMAIL=your_test_inbox@gmail.com
```

Do not put `.env` or any credential in GitHub. The `.gitignore` file already excludes it.

### Optional smoke-test mode

To check the UI, graph, RAG, persistence and approval flow before connecting a live LLM, temporarily set `DEMO_MODE=true`. This uses deterministic sample outputs and **is not a substitute for the real CrewAI/LLM run required for final assignment evidence**. Set it back to `false` after the smoke test.

## 5. Run the three Python processes

Open three terminals in VS Code. Activate the same `.venv` in each terminal.

**Terminal 1 — A2A specialist (separate process):**

```bash
source .venv/bin/activate
uvicorn api.a2a_server:app --host 0.0.0.0 --port 9001 --reload
```

Check the Agent Card in a browser:

```text
http://127.0.0.1:9001/.well-known/agent-card.json
```

**Terminal 2 — Application API:**

```bash
source .venv/bin/activate
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

API health check:

```text
http://127.0.0.1:8000/api/health
```

The supplied sample documents in `sample_documents/` and user uploads in `data/documents/` are both indexed in ChromaDB when the API starts if the vector collection is empty. On first use the embedding model may need to download.

**Terminal 3 — Streamlit GUI:**

```bash
source .venv/bin/activate
streamlit run streamlit_app.py
```

Open the Streamlit URL printed in the terminal (normally `http://localhost:8501`). Upload additional PDF/MD/TXT documents from the **Generate material** tab. The sample DBMS documents are already in `sample_documents/` and are indexed automatically.

## LangGraph checkpoint safety

The project sets `LANGGRAPH_STRICT_MSGPACK=true` by default before the LangGraph checkpointer is imported. This restricts checkpoint deserialization to safer built-in types. Keep the local `data/` directory private and do not accept checkpoint database files from untrusted sources. The SQLite saver is intended for local development and this single-machine student project, not high-concurrency production use.

## 6. Start and configure n8n

You can use an existing n8n instance. For local Docker on macOS:

```bash
docker volume create n8n_data
docker run -it --rm --name n8n \
  -p 5678:5678 \
  -v n8n_data:/home/node/.n8n \
  docker.n8n.io/n8nio/n8n
```

Open `http://localhost:5678` and create your local n8n owner account.

1. Import [`n8n/studymate_workflow.json`](n8n/studymate_workflow.json) using **Workflows → Import from File**.
2. Open **Gmail Send Approved Quiz** and select/create the Gmail OAuth2 credential for the sending account (**Gmail Sender**). That connected account determines the sender address.
3. Open **Search Recipient Test Inbox** and select/create the OAuth2 credential for the recipient's test inbox (**Gmail Test Inbox**). This should be the actual account whose Inbox will be searched. Using the sender credential alone is not sufficient proof of recipient receipt.
4. Save and activate/publish the workflow.
5. Copy the **Production** webhook URLs shown for `Generate Webhook` and `Teacher Approval Webhook`. Set these in `.env`:

```dotenv
N8N_GENERATE_WEBHOOK_URL=http://localhost:5678/webhook/studymate-generate
N8N_APPROVAL_WEBHOOK_URL=http://localhost:5678/webhook/studymate-approval
```

If n8n runs in Docker on macOS, `host.docker.internal` in the exported workflow lets the n8n container call the API on your Mac. If n8n is cloud-hosted or on another machine, replace `http://host.docker.internal:8000` in the HTTP Request nodes with a reachable API URL. Do not expose an unauthenticated development API to the public internet.

Restart the FastAPI server after editing `.env`. The Streamlit app will now send new generation requests through the n8n Generate webhook. When a teacher approves a request, the API calls the n8n Approval webhook.

### What the n8n workflow does

**Generation branch:** Webhook → FastAPI `/api/generate` → application event log → return pending-approval record.

**Approval/email branch:** Approval Webhook → fetch request state → verify `approved` → fetch email payload → Gmail send → record provider send ID → wait 10 seconds → search the recipient test inbox → record `verified_received` only if Gmail returns a real message ID. If the message isn't found, the application status becomes `sent_not_verified`.

The Gmail nodes are intentionally uncredentialed in the exported workflow. Credentials are account-specific and must be selected in your n8n instance after import.

## 7. Demonstration scenarios

### A. Normal generation with citations

Enter a topic such as:

```text
SQL injection and parameterized queries
```

The RAG service should retrieve relevant passages from `DBMS_Module_4.md`. Review the citations shown with the draft. In the real mode, confirm all three CrewAI tasks have run and the reviewer produces a decision.

### B. Deliberate conflict and escalation

Enter:

```text
Primary key NULL constraint
```

The sample library includes an approved Module 3 note and an explicitly unreviewed draft note that contradicts it. The A2A specialist should report the inconsistency. The request is flagged for teacher review. To approve despite a flag, the teacher must provide an explicit exception reason; otherwise reject it or add an authoritative corrected source and regenerate.

### C. Missing evidence

Enter an unrelated topic not covered in the documents, for example:

```text
Quantum annealing hardware architecture
```

The retrieval service should return no sufficiently close passages and the workflow escalates instead of inventing a quiz.

### D. Human rejection

Use the Teacher approval tab and click **Reject**. The request should show `rejected`; the n8n email webhook must not be triggered and no email should be sent.

### E. Approved email and verified receipt

Approve a normal quiz in the Teacher approval tab. The API calls n8n, which sends the final teacher-approved quiz. The n8n workflow then searches the recipient's Inbox. The API waits for the webhook's final response and does not overwrite the receipt state recorded by n8n. Check:

- The actual message appears in the **test inbox**.
- n8n execution output for **Search Recipient Test Inbox** contains a Gmail message `id`.
- The application history shows `email_status = verified_received` and an email message ID.

Do not report email delivery as verified just because the Gmail Send node shows success. If the message isn't found, the app records `sent_not_verified`.

## 8. API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Service and vector-index health |
| POST | `/api/generate` | Run RAG + A2A + CrewAI + LangGraph and pause for approval |
| GET | `/api/requests` | List requests; optional `?status=pending_approval` |
| GET | `/api/requests/{id}` | Request state and event history |
| POST | `/api/requests/{id}/decision` | Teacher approve/reject and resume LangGraph thread |
| GET | `/api/requests/{id}/email-payload` | n8n-only approved email payload |
| POST | `/api/requests/{id}/email-sent` | Record Gmail provider send result |
| POST | `/api/requests/{id}/email-receipt` | Record actual recipient-inbox message ID |
| POST | `/api/requests/{id}/email-unverified` | Record send without verified receipt |
| POST | `/api/documents` | Upload PDF/MD/TXT and rebuild RAG index |
| POST | `/api/documents/reindex` | Rebuild ChromaDB index from bundled `sample_documents/` and uploaded `data/documents/` |
| POST | `/api/n8n/events` | Record n8n execution events |

## 9. Tests and code checks

```bash
source .venv/bin/activate
python -m compileall -q app api streamlit_app.py
pytest -q
```

`DEMO_MODE=true` is suitable for smoke testing. For a full integration acceptance test, use `DEMO_MODE=false`, a valid Groq key, a running A2A service, activated n8n workflow, and both Gmail credentials.

## 10. GitHub submission

From the project root:

```bash
git init
git add .
git status  # Confirm .env, data/, and credentials are NOT staged
git commit -m "Build StudyMate multi-agent RAG quiz generator"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/StudyMate-AI.git
git push -u origin main
```

Submit the resulting repository URL. Before submission, include your own screenshots or screen recording showing the real LLM CrewAI run, RAG source citations, A2A request/response, conflict escalation, human approval and rejection, n8n executions, and the email visibly received in the test inbox. Do not upload private email addresses, API keys, OAuth tokens or `.env`.

## 11. Troubleshooting

- **CrewAI install fails with Python 3.14:** use Python 3.12 and recreate `.venv`.
- **A2A connection refused:** start `uvicorn api.a2a_server:app --port 9001` before starting generation.
- **No retrieved passages:** add a supported PDF/MD/TXT file, click upload/index or call `/api/documents/reindex`, then retry.
- **Groq 401/429/model error:** verify key, model availability, rate limits and model name in `.env`.
- **n8n cannot reach API:** for Docker on macOS use `host.docker.internal`; for other deployments update the HTTP Request URLs to a reachable API hostname.
- **Email sends but is not verified:** confirm the second Gmail credential is connected to the recipient test inbox, the search is `in:inbox`, and the message reached that inbox. The app intentionally records `sent_not_verified` if no message ID is found.

## 12. References

- [CrewAI installation and concepts](https://docs.crewai.com/en/installation)
- [LangGraph Python documentation](https://docs.langchain.com/oss/python/langgraph/overview)
- [A2A Python SDK and protocol samples](https://a2aproject.github.io/a2a-python/samples/)
- [A2A Python SDK repository (v1.0 with v0.3 compatibility)](https://github.com/a2aproject/a2a-python)
- [n8n Webhook workflow development](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/workflow-development/)
- [n8n Gmail message operations](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.gmail/message-operations/)
