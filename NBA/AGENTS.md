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
- **This project is public.** Everything committed is public, including branches and commit messages. This project holds sports statistics only: no gambling content. Never commit my name, email, employer or other personal details, local paths, tokens, keys, passwords or anything from my private repositories.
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

## Public export

Does not apply: this project is already public.

## This project

Decisions and facts that apply only to this project, one dated line each, or a pointer to a file in `00-Governance`. A line here changes a rule above only when I have said so.

- 2026-12-25: This project is public, an exception to the template's private-only rule. Given in chat, 2026-12-24 to 25 (UTC), as were the lines below.
- 2026-12-25: Statistics only: no gambling content and no personal details, ever.
- 2026-12-25: No NBA.com data and no `nba_api`.
- 2026-12-25: Nothing runs on my computer.
- 2026-12-25: Outside `NBA/`, touch only `.github/workflows/nba-*.yml`, one NBA row in the root `README.md` and an NBA section in `DATA-LICENSE.md`. On 2026-12-26 I also allowed the NBA in the licence and disclaimer lines at the end of the root `README.md`.
- 2026-12-25: I approved the plan.
- 2026-12-25: Raw downloads are never committed, including as test files.
- 2026-12-25: I merge pull requests. Claude does not.
- 2026-12-25: For work in `NBA/`, this file adds to the repository's `.claude/CLAUDE.md`, whose privacy rules still apply.
- 2026-12-25: The staffing table in the plan sets the model tier and effort for each kind of work.
- 2026-12-26: Always ask clarifying questions with an interactive form, for everything from now on.
- 2026-12-26: Keep all sheets of the workbook. From now on, only improve them or add new ones.
- 2026-12-26: Sheets that inform and are not meant to be edited get a red tab.
- 2026-12-26: I chose these designs: blue bands for tables; "who has the edge" for Matchup; Props and Fantasy as new sheets, built together; ESPN points first, with scoring and slots I can edit; compact game files published for Excel. Details are in the plan.
- Plan: `00-Governance/PLAN.md`.
- Table definitions: `00-Governance/TABLES.md`.
