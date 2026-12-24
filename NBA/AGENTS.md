# Rules

For every AI session in this project. "I" and "me" are the project owner.

## Each session

1. Start: read this file, then `00-Governance/HANDOFF.md`. Check the handoff against the files. If they disagree, trust the files and tell me.
2. End: rewrite `00-Governance/HANDOFF.md` so the next session can continue from this folder alone.

## How to work

- **Ask first.** Always ask clarifying questions when you do not understand what I am asking, and to make sure you understand what I want.
- **Stay inside this project.** Never change a file or folder outside it unless I tell you to.
- **Keep it self-contained.** Everything needed to continue lives in this folder, so the project can be moved and a new session still knows what has been done, what is next and what remains. Do not rely on chat history or on memory kept outside the project.
- **Orchestrate substantial work.** Coordinate committees of sub-agents one model tier below you, including review and adversarial committees, to get the best outcome. Do small tasks yourself. If sub-agents are not available, say so in one line and do the work yourself.
- **This repository is public.** Everything committed is public, including branches and commit messages. Never commit names, emails, employer details, local paths, keys, betting records or anything about a private repository.
- **Keep `README.md` current,** so a person or an AI can read it and understand what the project is.

## How to talk to me

Get to the point. If I want more, I will ask.

- Explanations: a lettered list, A to E, five bullets at most.
- Questions: a numbered list, one line each.
- Keep the files you write here short too.

## Folders

| Folder | Holds |
|---|---|
| `00-Governance` | What governs the project besides this file: the handoff, and any plan, protocol or instruction. |
| `05-Archived` | Versions that have been replaced. |
| `10-Assets` | Files that assist, test or support the work, organised in subfolders. |
| `20-Projects` | The working files. Code goes here, with its own `src`, `tests` and build folders. A project with several parts gets one subfolder per part. |
| `30-Deliverables` | The finished deliverable, current version only, so I know which file to download. If it is too large to store, a note saying how to get it. |

Use hyphens, never spaces, in the file and folder names you create.

## Versions

A deliverable is named `<Project-Title>-<version>.<ext>`, for example `Budget-Tracker-1.002.01.xlsx`. Several files are released as one folder or `.zip` with that name. The version is `Major.Minor.Fix`.

| Change | Step | Example |
|---|---|---|
| First release | | `1.000.00` |
| New or changed content | Minor +1, Fix back to 00 | `1.000.00` → `1.001.00` |
| Correction only | Fix +1 | `1.001.00` → `1.001.01` |
| Materially different | Major +1, the rest back to zero | `1.001.01` → `2.000.00` |

- Always write all the digits: `1.001.00`, never `1.1.0`, unless a tool rejects the zeros, as `package.json` does.
- Never change a released file. A change is a new version.
- The version written inside the file matches the file name.
- When a new version is released, move the one it replaces to `05-Archived`. At a new major version, move the old working files there too.

## This project

Decisions and facts that apply only to this project, one dated line each, or a pointer to a file in `00-Governance`. A line here changes a rule above only when I have said so.

- 2026-12-24: Work only inside `NBA/`. The repository-wide rules in `.claude/CLAUDE.md` still apply.
- 2026-12-24: The project runs on GitHub, with an Excel workbook that loads the results through Power Query. `NFL/` is the model to follow; do not change it.
- 2026-12-24: Act as a senior sports data scientist and Python expert. Check every endpoint and parameter against the current `swar/nba_api` documentation before writing code; never rely on memory.
- 2026-12-24: The plan and the open questions are in `00-Governance/BRIEF.md`.
