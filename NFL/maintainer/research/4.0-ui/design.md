# Roadmap 4.0: the combined screen design

Decided by the orchestrator on 2026-12-25 from two proposals ([A](proposal-a.md), [B](proposal-b.md)), a review of [pros and cons](review-pros-cons.md) and an [adversarial review](review-adversarial.md). It waits for the owner's approval on the mock-up.

**In one line: B's frame and paired columns, A's bold answers on top, long lists last.** The section "Recommended design" of the pros-and-cons review applies, with the rulings below, which win where they differ.

| # | Ruling |
|---|---|
| U1 | Frame: label in B, numbers in C to I, notes or a chart in K to N. Row 1 tab name and links, row 2 dark bar with the pick or what to do next (only these two are frozen), rows 3 and 4 yellow boxes, row 5 jump links. Then `The short version`: question, **bold answer**, detail, number of games |
| U2 | The two teams sit in neighboring columns, away team left. `✓` marks the better number, only from a gap of 1 real point or 5 fantasy points. None on `Game Bets` and `Player Props`; over and under look the same |
| U3 | `(few)` in words: fewer than 5 games, for meetings fewer than 3. Also in the short version. `Last 3` rows need no mark |
| U4 | `EASY` = rank 1 to 8 and at least 10% above the league average; `HARD` = rank 25 to 32 and at least 10% below; else `average`. Always with the rank: `EASY (2nd most)`. If the last 5 games say something else, the short version says so |
| U5 | The short version always uses this season and says so. Until week 4 it uses last season and names it. No `Seasons` box: this season and since 2017 are both visible |
| U6 | `Game Bets` has its own game box, which starts at "Same game as on Matchup". **No typed spread or total**: a wrong sign or a leftover number would mislead |
| U7 | `Player Props`: the typed line is repeated in the bar with player and statistic. If it is over twice or under half his average, the tab asks "Is 99.5 still the right line for catches?" instead of counting. An empty line shows averages only |
| U8 | `Player Props`: the last game played is always shown ("Last played: week 11"). Every game row names his team. Beside the over count: "A game he played without any recorded statistic is missing, so a real 0 may not show" |
| U9 | A game whose date has passed is marked: "This game's date has passed. The result is not in this copy." |
| U10 | `Matchup` order: short version, real points, positions, meeting averages, best players, fantasy points, season by season with chart, every meeting last. Best player of the meetings = most fantasy points in total, as in the list below it. `Where` box: home team's stadium or neutral site |
| U11 | The 2025 kickoff note stands directly under each block whose D/ST numbers mix seasons |
| U12 | `Players`: season totals and ranks count the regular season; playoff games are listed and marked. "Fantasy points" is always written out |
| U13 | `My Scoring`: box "League rules / My own rules"; the bar says when a change is not in use or not applied yet, on every tab. Only numbers from -100 to 100; an empty box is an error with a message. All rules listed, one header |
| U14 | `Home` never promises that nothing can break; it says "Change only the yellow boxes". The list of games also works on a phone |
| U15 | Wording: spread with the favorite negative; "history, not advice"; no tips |

## To prove in a trial file before the build

Conditional number formats with a sign on a phone; charts with fewer than 10 games (`#N/A`, not 0); the "not applied yet" bar reading the rules stored in the scored table; one pick in about one second; the refresh time with all tables.

## Changes after the reviews

Decided by the orchestrator on 2026-12-26 after the [adversarial](../../qa/adversarial-4.0-stage5.md) and the [usability](../../qa/usability-4.0-stage5.md) review of stage 5. These win over the rulings above.

| # | Ruling |
|---|---|
| U13, amended | League rules chosen while own numbers differ: no message on the other tabs. Only `My Scoring` says, without a warning color: "The league rules are in use. Your own numbers are saved but not used: choose My own rules to use them." A change that is not applied yet reads "Scoring changed, not applied yet" and still stands on every tab |
| U8, amended | "Has not played since week 6" starts the second line of the bar, in yellow, on `Player Props` and (for the current season) on `Players`, when his team has played at least 3 games since. Only games with player statistics count. Between two seasons the tabs say nothing |
| U16 | If the score of his team's newest game is known and its player statistics are not, both player tabs say so: "(week 16 statistics not in yet)". `Home` says that games already played are not listed |
| U17 | `Player Props`: the short version shows home and away, whichever the next game is. The place comes from the first coming game of the two teams; a neutral site stays neutral. Without a usable line the first question is "His average?" |
| U18 | `Players` sends only those players to `Player Props` who are listed there |
| U19 | An empty `Show` box on `Matchup` gets a message in the heading beside it. `*` and `?` are not a choice in any box |
| U20 | "Average team" = all games of all 32 teams together, per game, as in `DefenseRanks` |
| U7, clarified | A line within 2 of his average (0.5 touchdowns, for example) is accepted without a question |
