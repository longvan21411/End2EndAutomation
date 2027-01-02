# EndtoEndAutomation

Follow existing conventions, preserve unrelated work and keep secrets out of source control. Test changed behavior, starting with focused checks. Expand coverage when shared paths change.

## Find the relevant guide

- Project overview → [README](README.md). Local setup → [checklist](CHECKLIST.md).
- Development and pipeline questions → [developer guide](instruction.md).
- “Lesson NN” → matching entry in [workflow lessons](bmf-ai-agents/lessons/README.md).
- “Notebook NN” → matching file in `bmf-ai-agents/notebooks/`.
- “AI Phase NN” → [phase index](bmf-ai-agents/docs/IMPLEMENTATION_PLAN.md). Use the requested phase guide. Keep lessons, notebooks and AI phases distinct.

## BMF AI requests

- “Show AI progress” → summarize [status](bmf-ai-agents/docs/IMPLEMENTATION_STATUS.md). Flag discrepancies. Leave files unchanged.
- “Review AI Phase NN” → compare the implementation and tests with that guide. Report findings unless fixes were requested.
- “Implement AI Phase NN” or “Continue AI implementation” → follow [Continue implementation](bmf-ai-agents/docs/MASTER_PROMPT.md#continue-implementation). Use the named phase or the next incomplete one.

Read only relevant references. A question about a phase does not start implementation.

## Git Agent requests

Use the separate [Git Agent Expert prompts](bmf-ai-agents/docs/git-agent/MASTER_PROMPT.md) for “Git Agent Phase NN”, ranges and “Continue Git Agent implementation”. Check the [Git Agent register](bmf-ai-agents/docs/git-agent/IMPLEMENTATION_STATUS.md) and open the linked guide. Verify each phase before advancing. “Show Git Agent progress”, review and verification requests leave tracked files unchanged. Keep Git Agent numbering separate from AI and Agent Knowledge phases.

## React Node Agent requests

Route “React Node Agent”, “React/Node.js Agent” and “React/Express Agent” phase requests to the [Expert prompts](bmf-ai-agents/docs/react-node-agent/MASTER_PROMPT.md) and [register](bmf-ai-agents/docs/react-node-agent/IMPLEMENTATION_STATUS.md). Use “Implement React Node Agent Phase NN” or an inclusive range. “Continue React Node Agent implementation” resumes one incomplete phase. Verify each phase before advancing. Questions, progress, review and verification leave tracked files unchanged. Keep this numbering separate from AI, Agent Knowledge and Git Agent phases.

## UI/UX Agent requests

Route “UI/UX Agent”, “UI UX Agent” and “UI/UX Expert Agent” to the [UI/UX prompts](bmf-ai-agents/docs/ui-ux-agent/MASTER_PROMPT.md) and [register](bmf-ai-agents/docs/ui-ux-agent/IMPLEMENTATION_STATUS.md). Use “Implement UI/UX Agent Phase NN” or an inclusive range. Verify and record each phase before advancing. Stop at the first unresolved gate. “Continue UI/UX Agent implementation” resumes one incomplete phase. Questions, progress, review and verification leave tracked files unchanged. Use separate numbering from AI, Agent Knowledge, Git and React Node phases.

## Requirement Agent requests

Route “Requirement Agent”, “Requirements Agent” and “Requirement Expert Agent” to the [Requirement prompts](bmf-ai-agents/docs/requirement-agent/MASTER_PROMPT.md) and [register](bmf-ai-agents/docs/requirement-agent/IMPLEMENTATION_STATUS.md). Use the independent [phase plan](bmf-ai-agents/docs/requirement-agent/IMPLEMENTATION_PLAN.md) for “Implement Requirement Agent Phase NN” or an inclusive range such as “Implement Requirement Agent Phases 02–05”. Phase 01 is an audit. Verify and record each phase before advancing and stop at the first unresolved gate. “Continue Requirement Agent implementation” resumes the earliest incomplete phase only. Questions, “Show Requirement Agent progress”, review, verification and regression requests leave tracked files unchanged.

## CFW Agent requests

Route “CFW Agent”, “CFW Expert Agent” and “CFW Project Agent” to the [CFW prompts](bmf-ai-agents/docs/cfw-agent/MASTER_PROMPT.md), [register](bmf-ai-agents/docs/cfw-agent/IMPLEMENTATION_STATUS.md) and [independent plan](bmf-ai-agents/docs/cfw-agent/IMPLEMENTATION_PLAN.md). Keep CFW numbering separate from all other plans. “Implement CFW Agent Phase NN” targets one guide. “Implement CFW Agent Phases 02–05” processes the inclusive range in order. Phase 01 is an audit. Check prerequisites, verify and record each phase before advancing and stop at the first unresolved required gate. “Continue CFW Agent implementation” resumes only the earliest incomplete phase. “Show CFW Agent progress”, “Review CFW Agent Phase NN”, “Verify CFW Agent Phase NN”, questions, knowledge coverage, readiness and regression requests leave tracked files unchanged. Use the documented commands for explicit fixes or documentation updates.

## Website Crawl Agent requests

Route “Website Crawl Agent” to the [master prompts](bmf-ai-agents/docs/website-crawl-agent/MASTER_PROMPT.md), [register](bmf-ai-agents/docs/website-crawl-agent/IMPLEMENTATION_STATUS.md) and [phase plan](bmf-ai-agents/docs/website-crawl-agent/IMPLEMENTATION_PLAN.md). Use independent numbering 01–23 for the `website_crawl` System Agent. “Implement Website Crawl Agent Phase NN” targets one guide. “Implement Website Crawl Agent Phases NN–NN” processes an inclusive range in order. Phase 01 is an audit only. “Continue Website Crawl Agent implementation” resumes only the earliest incomplete phase. “Fix Website Crawl Agent Phase NN” corrects confirmed gaps in that phase. Recheck prerequisites, verify and record each phase before advancing and stop at the first unresolved required gate. Questions, “Show Website Crawl Agent progress”, “Review Website Crawl Agent Phase NN”, “Verify Website Crawl Agent Phase NN”, “Run Website Crawl Agent regression” and “Show Website Crawl Agent readiness” leave tracked files unchanged.

Phases 19–23 extend documentation crawling. Preserve the Phase 18 release gate. Roadmap edits alone authorize no implementation, live crawling or deployment.
