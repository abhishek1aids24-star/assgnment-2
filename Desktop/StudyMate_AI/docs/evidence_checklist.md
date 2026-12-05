# Assignment 2 — Evidence Checklist

Capture your own screenshots or a short screen recording after configuring live credentials. Do not submit screenshots containing API keys, OAuth tokens, or private credential screens.

- [ ] **Three CrewAI roles:** show Content Analyst, Quiz Creator, and Accuracy Reviewer definitions and one real CrewAI run.
- [ ] **RAG grounding:** show the uploaded/bundled document, retrieved passage, and a generated question with exact filename plus page/section citation.
- [ ] **LangGraph:** show `docs/workflow.mmd` and a request paused at the `human_review` interrupt.
- [ ] **Persistent state:** show the request ID/thread ID before approval and the same request after resume; the checkpoint file is stored under `data/db/`.
- [ ] **A2A exchange:** show the A2A specialist service running in its own terminal, its Agent Card at `/.well-known/agent-card.json`, the `[A2A specialist] Received SendMessage` log, and the corresponding client response log.
- [ ] **Conditional revision:** run a topic that causes `DECISION: REVISE` and show the one allowed revision pass.
- [ ] **Conflict escalation:** use `Primary key NULL constraint`; show the contradictory supplied notes, A2A conflict report, and the required exception reason on the teacher screen.
- [ ] **Missing evidence:** use an unrelated topic; show the empty retrieval result and human escalation rather than an invented quiz.
- [ ] **Human approval:** approve a clean request and show the approval event.
- [ ] **Human rejection:** reject another request and show that no email webhook is triggered for it.
- [ ] **n8n trigger and logging:** show the Generate and Teacher Approval webhook executions and the corresponding events in application history.
- [ ] **Real email:** show Gmail Send Approved Quiz completing, then show Search Recipient Test Inbox returning an actual Gmail message ID.
- [ ] **Receipt proof:** show the message in the recipient's Inbox and application status `verified_received`. A send-node success screenshot alone is not receipt evidence.
