# ResolveAI · Three-minute demo

Use fictional accounts in two browser profiles. Keep the administrator on the left and the customer on the right. Run the app before recording.

1. **Workspace and permissions** — Create an organization. Open Manage team and use its join code in the other browser profile. Show how the customer sees a private inbox while the administrator sees the team queue.
2. **Knowledge base** — Publish a file called orchid.txt containing “Orchid cancellations are accepted within 17 days of delivery. Contact support with your order number.” Ask “What is the Orchid cancellation deadline?” Expand the citation. Explain whether you used local excerpts or enabled Gemini.
3. **Human handoff** — Use Send to agent. Open the ticket on both sides. Send a message, observe its read receipt, change the status to Resolved and add a customer rating.
4. **Analytics** — Show the new rating, response time and agent resolution count. Mention that the sample tickets are included.
5. **Engineering evidence** — Open /docs and the tenant isolation tests in test_app.py. Explain why Redis carries notifications and the database stores messages.

## Resume wording

Use only statements you can explain and verify. Describe your own contributions and AI assistance accurately.

- Developed a multi-tenant FastAPI and React support application with role-based ticket access, PostgreSQL and pgvector.
- Integrated CPU-based MiniLM retrieval for PDF, DOCX and TXT documents with source citations and optional Gemini generation.
- Implemented WebSocket updates, Redis Pub/Sub and a support analytics dashboard. Packaged the stack with Docker Compose and configured GitHub Actions for automated testing.

Do not claim public deployment, production traffic, improved resolution rates or latency reductions without evidence. For an interview, be ready to discuss tenant filtering, retrieval thresholds, message durability and how missing timestamps affect the dashboard.
