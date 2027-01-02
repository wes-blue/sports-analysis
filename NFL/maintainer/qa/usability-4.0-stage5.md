# Usability review: roadmap 4.0, stage 5 (`NFL-Workbook-STAGE5.xlsx`)

2026-12-26, UI expert team. The team built none of it, and nothing was fixed.

**Verdict: the approved look came through well, and a beginner completes 6 of 10 tasks without help.** Findings 1 to 4 can lead someone to a wrong conclusion, so fix them before friends get a copy. Every fix is a wording or a formula in one cell or bar.

**Method.** Every tab was recalculated and drawn with LibreOffice, cropped to 1,300 x 650 and to 400 pixels wide, with 30 changes of pick. The three people are role-played; clicks are counted from the steps, seconds are estimates. Real Excel, a real phone and `Refresh All` were not tested.

## Ten tasks

F = fan who never uses Excel, B = bettor in a hurry, P = friend on a phone. Clicks start on `Home`.

| # | Task (person) | Clicks | Seconds | Alone? | Hesitation, or what can be misread |
|---|---|---|---|---|---|
| 1 | Does Saquon Barkley usually beat 69.5 rushing yards at home? (B) | 8 + typing | 60 | **No** | His next game is away, so the short version says "Away, like this game? Over in 2 of 5". The home answer (2 of 7) is two rows below the first screen |
| 2 | How did he do against his next opponent? (B) | 0 more | 10 | Yes | "Over in 1 of 2 games", average 86.5, "(few)". |
| 3 | Who has the easy matchup in SF at KC? (F) | 3 | 20 | Yes | "SF tight ends", "None" for KC |
| 4 | How often did the Bears beat the spread as favorites? (B) | 1 | 30 | Yes | 6 of 11 in the table, at the very bottom of the first screen |
| 5 | How do I see a game that is not this week? (F) | 3 to 7 | 40 | Yes | Next week is in the same list. Anything else needs `Any two teams`, which `Home` never mentions |
| 6 | How did Drew Brees do in 2019? (F) | 7 | 50 | Yes | Two yellow messages on the way, both helpful. Todd Gurley works only for someone who knows that Atlanta was his last team |
| 7 | Count half a point per catch, then go back (F) | 8 + typing | 90 + refresh | **No** | The change is clear. After going back, every tab says "choose My own rules" (finding 1). Not possible on a phone, and the tab says so |
| 8 | Davante Adams, 59.5 receiving yards? (P) | 8 + typing | 60 | **No** | He has not played since week 6. "Lately? Over in 2 of the last 5" reads as current (finding 2) |
| 9 | What do "SF -3" and "47.5" mean? (P) | 4 | 20 | Yes | Well explained, but a phone user must swipe to the sentence |
| 10 | Who won HOU at PHI on Thursday? (F) | 8 | 90 | **No** | Not in the list on `Home`, and nothing says why (finding 3). It is in `All meetings` after `Any two teams` |

## Findings, ranked by harm

| # | Grade | Finding and evidence | Smallest fix, exact wording |
|---|---|---|---|
| 1 | Major | **Going back to the league rules leaves a yellow order to undo it.** With `League rules` chosen and one saved own number (catch 0.5), the bar says "Your changes are not in use: choose My own rules" on all six main tabs, even `Game Bets`, where scoring plays no part. It replaces the line with "Last played" and "date has passed". A copy sent out in this state shows it to every friend | On `My Scoring` only, in white: "The league rules are in use. Your own numbers are saved but not used." No message on the other tabs. (Amends ruling U13; also update the list in R7) |
| 2 | Major | **A player who has been out for weeks looks active.** Adams (last game week 6) and Jalen Hurts (week 5) get normal answers; the only sign is "Last played: week 6" at the end of a line, partly cut on a phone. 169 of the 659 players with a game in 2026 have none after week 12 | From 3 missed weeks on, start line 2 of the bar with it, in yellow: "Has not played since week 6 · LA at SEA, Fri Dec 25 ...". Same on `Players` for the current season |
| 3 | Major | **HOU and PHI are half updated and nothing says so.** Their week 16 result counts in the records (6–9, 4–11, "15 and 15 games"), but the bar says "Data up to week 15" and their players show "Last played: week 15", as if they had missed the game. The game is also gone from `Home`. This can return with every copy made before the statistics are out | `Home` G13: "games already played are not listed; times in ET". `Player Props` and `Players`, if the team has a later game than the player data: "Last played: week 15 (week 16 statistics not in yet)" |
| 4 | Major | **The home or away answer follows the next game, not the question** (task 1). | Add the other place to E9: "Average 45.6. Middle game 30.0. At home: over in 2 of 7." |
| 5 | Minor | **"Changed, not applied yet" does not say what changed.** On `Matchup` it reads like a problem with the game just chosen | "Scoring changed, not applied yet: click Data > Refresh All" |
| 6 | Minor | **"History, not advice" is off a phone's screen** on `Player Props` and `Game Bets` (column K) | Title in B6 on these two tabs: "The short version: history, not advice" |
| 7 | Minor | **`Players` sends people to a dead end.** Beside Drew Brees it says "Open Player Props and choose him there", but that list has only players with a game this season | `Players` K7: "How often did he go over a line? Open Player Props. It lists players with a game this season." |
| 8 | Minor | **Without a usable line, the question does not match the answer:** "How often over your line?" is answered with "7.1 catches a game", and the next column repeats the average | B7 in that case: "His average?"; E7: "Middle game 7.0." |
| 9 | Minor | **`Game Bets` keeps saying "It starts with the game you chose on Matchup"** after another game was chosen in the box | Then show: "To follow Matchup again, choose Same game as on Matchup." |
| 10 | Minor | **`Home` never says how to see other games.** The hint in row 31 is below the first screen | B31: "Choose one of these games in the yellow box on Matchup. For any other game, choose Any two teams there." |
| 11 | Minor | **On a phone, "tap Edit" may not exist** in the preview of a mail or chat app. From experience, not tested here | `Home` C4: "... On a phone, open the file in the Excel app and tap Edit." |

## Mock-up, and what is good

- **Slightly worse than the mock-up:** the games on `Home` are no longer bold, so the eye does not find them (make C15:C30 bold again). The two "Easiest spot" rows on `Matchup` grew from 31 to 44 points and are mostly empty.
- **Wrong picks:** a player from another team, the same team twice, a season he did not play, an empty rule box and 99.5 catches each give a clear yellow message that names the box to change.
- **Betting tone:** over and under look the same, and there are no ticks on the betting tabs. EASY and HARD always come with words and rank. Nothing reads as a tip. The terms we stumbled on are in the `Glossary`.
- **Cut-off text:** none on a laptop. By column width the tabs need 1,268 pixels. On a phone, questions and bold answers fit, except the last letters on `Players` ("27.3 fantasy points a gam").
- **Check once in real Excel:** choose `Rushing yards`; the chart title must follow. LibreOffice does not update linked titles.
