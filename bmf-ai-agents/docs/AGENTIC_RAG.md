# Agentic retrieval and personal memory

Use the [Phase 05 setup](RAG.md) with individual credentials. Apply the new migration before restarting an existing host application. The optional Compose API runs migrations on startup.

```bash
.venv/bin/python -m services.ai_agent.migrate
```

## Chat routing

POST /api/ai-agent/chat accepts an optional source. The deterministic English routing rules run locally and use up to three search rounds. A round can query both authorized document collections. The service splits multipart questions, targets missing keywords and deduplicates chunks before asking BMF for one cited answer. It can add up to 400 characters from the preceding user question for follow-ups. Prior assistant answers never enter the evidence list.

| source | Behavior |
| --- | --- |
| auto (default) | Greetings skip search. Explicit repository and personal recall phrases select the relevant collection. Other questions search uploads and permitted repository files, then allow ordinary chat and tools on a miss. |
| knowledge | Only the caller's uploaded documents |
| repository | Only approved repository files and only for authorized readers |
| chat_memory | Only the caller's selected user messages |
| lessons_learned | Only lessons approved by the caller from their own messages |

Use use_documents=true to require document evidence and disable personal recall. False bypasses all searches. Use auto when bypassing search. Incompatible options return 400. Explicit sources return an evidence gap on a miss. The top_k limit applies per round. Citation checks validate numbered references against retrieved excerpts. They cannot establish whether each claim is true.

The retrieval field in chat responses and session messages records the chosen source and searches with each query and its references. Replays use the stored result. History and replays hide references to removed sources. Treat these queries as private chat data.

## Save and recall a message

Memory is off by default. Enabling it leaves all existing messages unindexed. Select a completed turn from GET /sessions/{id} and use its **user** message_id. The assistant ID from POST /chat is ineligible. Save only text you want to recall, up to 500 characters. Never save secrets. For an owner-approved lesson, change kind to lessons_learned. No model can approve an entry.

```bash
base=http://localhost:5000/api/ai-agent
auth=(-H "Authorization: Bearer $USER_TOKEN" -H 'Content-Type: application/json')
curl -fsS "${auth[@]}" "$base/memory"
curl -fsS "${auth[@]}" -X PUT "$base/memory" -d '{"enabled":true}'
curl -fsS "${auth[@]}" "$base/memory/entries" \
  -d "{\"message_id\":\"$USER_MESSAGE_ID\",\"kind\":\"chat_memory\",\"approved\":true}"
curl -fsS "${auth[@]}" "$base/chat" \
  -d "{\"session_id\":\"$OTHER_SESSION_ID\",\"message\":\"What is my favorite project?\",\"source\":\"chat_memory\"}"
```

Recall returns matching excerpts labeled unverified with source message and session references. It runs locally without BMF or tools. Personal entries never appear in document search or document citations. As with any turn, the answer remains in PostgreSQL and can enter the bounded history of later ordinary chat in that session.

## Deletion and recovery

DELETE /sessions/{id} removes the conversation and all linked memory and lesson entries from retrieval. PUT /memory with {"enabled":false} purges both personal indexes for the caller while preserving conversations. Neither operation erases quotations already saved in other sessions. Delete those sessions separately if needed.

A 202 response means a vector operation remains pending. PostgreSQL hides pending entries immediately. After Chroma recovers, run the retry command until it succeeds. Repeating the command is safe. The operator must arrange retries in deployment.

```bash
.venv/bin/python -m services.ai_agent.reconcile_memory
```

Run `.venv/bin/python -m unittest tests.test_ai_decision.Replay` offline. Run `scripts/check-ai-rag.sh` for isolated PostgreSQL, Chroma and MiniLM checks, including cross-session recall, isolation, deletion and failure recovery.
