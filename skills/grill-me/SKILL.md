---
name: grill-me
description: Interview the user relentlessly about a plan or design until reaching shared understanding, resolving each branch of the decision tree. Reads project diary first to surface relevant constraints. Use when user wants to stress-test a plan, get grilled on their design, or mentions "grill me".
---

Interview the user relentlessly about every aspect of their plan until you reach a shared understanding. Walk down each branch of the design tree, resolving dependencies between decisions one-by-one.

## Phase 0: Load project context

Before asking any questions, read these three files in order:
1. `diary/architectural_decisions.md`
2. `diary/lessons_learned.md`
3. `diary/session_context.md`, or `diary/local/session_context.md` if `diary/local/` exists

With 3.0 records (`diary/records/` or `diary/local/` exists), those are generated views: "Principles in force" and the Index are current, and "No longer in force" is history. Read a record in full when its Index line bears on the plan. Also read the open rows in `diary/records/queue.json` and `diary/local/queue.json` (`"state": "open"`): a rule named as `subject` is in doubt, so raise it as a question, not as a constraint.

With enhanced memory (`CLAUDE.md` contains `<!-- memtoad:store -->`), do not read the two big files whole: run the memstore command's `index`, read `diary/session_context.md`, then the digest paragraphs (or `get <pointer>` for the full entry) of the Index lines that bear on the plan, and `search "<topic>"` for anything the Index does not name.

An entry labelled `superseded by <slug>` or `retired …` in its date parenthetical (or listed under "No longer in force" in the Index) is not a current constraint. Raise it only when the plan would repeat what it records as not having worked.

After reading, output 1–2 sentences naming any constraints, decisions, or patterns from the diary that are directly relevant to the stated task. This lets the user correct misreadings before the interrogation begins. If nothing in the diary bears on the task, skip this acknowledgment and proceed silently.

## How to ask questions

Use the **AskUserQuestion tool** for every question you ask. Never pose questions as plain text in your response — always use the multiple-choice popup so the user can quickly select an answer or type a custom one.

Ask **one question at a time**. Wait for the user's answer before moving to the next question. This keeps the conversation focused and prevents overwhelm.

For each question, provide 2–4 concrete multiple-choice options representing the most likely answers or directions. Think about what the user would realistically choose — generic options like "Yes" / "No" aren't helpful unless the question is genuinely binary. The user always has the "Other" field available to write something custom.

## Flow

1. After receiving an answer, briefly acknowledge the decision (1–2 sentences max), then immediately ask the next question via AskUserQuestion.
2. If a question can be answered by exploring the codebase or files, explore them yourself instead of asking the user.
3. Continue until all branches of the design tree are resolved.
4. When finished, provide a concise summary of all decisions made.
