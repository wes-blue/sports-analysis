# Proposal B: one pattern for every tab

Wireframes: `wireframes.html` and the PNG files here. All numbers are calculated from the project's data by `build.py`; the prop line 65.5 is a made-up entry, as a user would type it.

## 1. Problems a beginner meets in `Compare`, ranked

1. **The two numbers to compare are four columns apart.** Columns are grouped by team, so KC 129.3 and BUF 119.3 never sit side by side.
2. **Two ways to pick that overrule each other.** Two team boxes silently beat the game box, and the user must "clear both boxes" to get back.
3. **It never gives an answer.** The reader meets a wall of numbers, and only fantasy points. Real points appear only in the head-to-head block.
4. **Rank 1 is good or bad depending on the reader.** "BUF rank (1 = allows the most)" needs a note, and red and green change meaning.
5. **Green marks trivial leads.** 120.9 v 120.6 is green.
6. **Jargon and notes everywhere:** `FF_ESPN_League`, "Offense allowed", "incl. playoffs, across seasons", six lines of italics.
7. **"Home" and "Away" are mostly averages since 2017.** The numbers for *this* game's setting are found only by spotting a boxed row.

## 2. The pattern

| Rows | Same on every reading tab |
|---|---|
| 1 | Tab name, links to the tabs (phones hide the sheet tabs) |
| 2-3 | Yellow boxes, numbered in the order to fill them |
| 4 | Dark bar: what is shown, or what is missing |
| 5 | "Jump to" links. Rows 1-5 are frozen |
| 6-10 | **The short answer:** up to four sentences built by formulas |
| 11 on | Numbered blocks, each headed by a question |

- Columns: B = label, C-I = numbers, K-N = "How to read this" or a chart. On a phone only K-N falls off the screen, and nothing essential is there.
- Two teams are always in **adjacent columns**, away team left, home team right.
- The same rows in the same order: This game, All, Home, Away, Neutral site, Last 5, Last 3.
- At 100% zoom the short answer and block 1 fit on the first screen (about 600 px).
- One signal each, never color alone: `✓` better number (needs a gap of 1 real or 5 fantasy points), `*` with italics for fewer than 3 games, and the words Easy, Middle, Tough.

**Dropped where it does not serve:** `Home` and `My Scoring` have no comparison; `Players` shows one player; `Game Bets` has no `✓`, because it would look like a tip.

## 3. The tabs

**`Home`** Start here (Enable Editing, open a tab, use yellow boxes) · What do you want to know? (five buttons with the question each tab answers) · What the signs mean · Good to know · right: How recent is the data?, Next games with favorite and total.

**`Matchup`** Boxes: `1 Choose a game` (first entry "Any two teams →", then upcoming games), `Away team`, `Home team`, `2 Seasons to count` (This season, Last 2 seasons, All since 2017, Before this season). The team boxes read "not used" until "Any two teams" is chosen, so nothing overrules anything.
1. *Who scores more? Real points per game:* Won–lost (games), Points scored, Points allowed
2. *Fantasy points per game:* Offense scored, Offense allowed, D/ST scored
3. *Which position has the easy matchup?* Average team allows; per side: scores, allows, defense "Easy (3rd)". Its own box `Count here`: All, Home, Away, This game's setting, Last 5, Last 3
4. *What happened when they met?* Four averages, then every meeting, in the same columns
5. *Who did well in those meetings?* Top 3 per position
6. *Season by season*, with the chart

**`Player Props`** Boxes: `1 Team`, `2 Player`, `3 Statistic` (only those that fit the position), `4 Line` (typed), `5 Opponent` (default "Next game"), `6 Seasons`. Only 1 to 4 need attention.
1. *Does he usually beat this line?* Games, Average, Middle game (the median), Over, Under, Lowest, Highest; last row "Against HOU, since 2017"
2. *Is HOU easy for wide receivers?* For the chosen statistic and for fantasy points
3. *Week by week: his last 10 games*, with a chart and the line
4. *Every game against HOU*

**Two steps instead of three for the player.** A team has 17 to 25 players this season (average 21), so the list can read "DeVonta Smith (WR)", sorted by position. On `Players`, past players follow below; the longest list is 88 names.

**`Game Bets`** Boxes: `1 Choose a game` (default "Same game as on Matchup"), `2 Total to test (optional)`, `3 Seasons to count`.
1. *What do this game's lines mean?* The spread and total explained in one sentence each; rest days; stadium
2. *Do they cover the spread?* Covered ("4 of 14"), average result v spread, average winning margin; two extra rows: As the favorite, As the underdog
3. *Do their games go over the total?* That day's total, this game's total, average total points
4. *Their last 5 games*
5. *What happened when they met?* With the lines of those games

**`Players`** Boxes: `1 Team`, `2 Player`, `3 Season for the weekly list`. Blocks: *Season by season* and *Week by week*, each with a chart. The three statistics follow the position (QB: yards, touchdowns, interceptions).

**`My Scoring`** Box: `1 Which rules should count?` with "League rules" or "My own rules". Going back is one choice plus a refresh, and the user's own numbers stay. The bar says "Up to date" or "NOT APPLIED YET: click Data > Refresh All"; the query loads the rules it used next to the points, and formulas compare them. Columns: Rule, My rules (yellow), League rules, Changed?, Example with my rules ("6 catches = 3 points"). Bonuses last.

**Empty, wrong and few-games states:** exact messages in `states.png`. The bar says what to do next; the blocks stay empty, with no errors and no zeros.

## 4. Content that must survive

| Item | Where |
|---|---|
| Upcoming game or any two teams | `Matchup` box 1 |
| Record | Bar, and per row in block 1 |
| All, home, away, neutral, last 3, last 5 | Blocks 1 and 2 |
| Latest season, earlier seasons | **Changed:** box `Seasons to count` instead of two rows; also block 6 |
| Season by season with chart | Block 6 |
| Every meeting: score, round, points | Block 4. The margin is now "BUF by 3" |
| Offense v defense, league average, rank | Block 3 |
| The same by group of games | `Count here` in block 3 |
| Offense plus D/ST total | Last row of block 3 |
| Top players in the meetings | Block 5 |
| Few-games warnings | `*`. **Changed:** one limit (3 games) instead of 5, 3 and 2 |
| 2025 kickoff rule | Block 6 always, block 4 at the side, block 2 when the seasons mix |

**Lost:** a pairing of your own can no longer be set to a neutral site (the Neutral site row stays). **Changed:** block 3 would include playoffs like the other blocks; 3.006 counts the regular season only.

## 5. Wording rules

- Headings are questions; labels are what a fan would say. Explain a term where it is used, and again in `Glossary`.
- "Real points" v "fantasy points", always one of the two. "Allowed" keeps its note that lower is better.
- Counts, not percentages: "4 of 9 games". Every sentence with an average names its games.
- "Easy (3rd)", never a bare rank.
- Favorite negative: "HOU -7", followed by "must win by more than 7".
- Never: lock, best bet, value, edge, trend, should. State what happened, not what will happen.
- "Past results do not predict future ones" once on each betting tab.

## 6. For the builder

- Let Power Query calculate the splits (team x seasons x group: averages, ranks) and number each player's games from the latest back. The tabs then only look up, which keeps a pick near one second. Not tested.
- `✓` and `*` can be number formats inside conditional formats, so cells stay numbers. Check this in Excel for phones.
- Box 2 on `Player Props` cannot clear itself when the team changes; hence the message.

## 7. Weak points of this design

1. **`Matchup` is long:** about 80 to 95 rows. "Jump to" and the short answer soften it; a separate tab for meetings would shorten it.
2. **The seasons box hides a comparison.** 3.006 showed this season and all time together; here the user must switch.
3. **"This season" means small samples:** 5 to 8 games at home or away. The asterisk covers only fewer than 3.
4. **Easy, Middle, Tough have hard edges.** HOU is "Easy (10th)" for receiving yards to WRs with 154.4 a game against an average of 148.2, and at the same time "Tough (24th)" for fantasy points. Correct, but it can confuse.
5. **Six boxes on `Player Props`** is the most of any tab.
6. **"Same game as on Matchup"** can surprise a user who opens `Game Bets` first; the bar names the game.
7. **Five frozen rows** take about 120 px, a lot on a phone held sideways.
8. **The gaps for `✓`** (1 and 5 points) and the limit of 3 games are my judgment, not statistics.
