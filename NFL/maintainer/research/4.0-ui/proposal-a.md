# Proposal A: answer first

Pictures: `wireframes.html` and one PNG per tab. Every number in them is calculated from the project data by `build.py`. The prop line (99.5) and the Receptions change (0.5) are examples a user would type.

## 1. What goes wrong for a beginner in `Compare`, worst first

1. **No answer anywhere.** The tab opens with tables. The reader has to compare about 60 numbers to learn who scores more.
2. **It never says it is fantasy points.** "Offense scored 129.3" looks like an error to someone who thinks of a 27-point game. The real score appears only halfway down.
3. **Two pickers compete.** Two filled team boxes silently override the chosen game, and must be cleared to get it back.
4. **Section C needs decoding.** "BUF rank (1 = allows the most)", and green means good for the other side.
5. **Green and orange carry the meaning**, explained only in small grey text above the table.
6. **The D/ST numbers swamp the rest** (188 against 120 for the whole offense), with no reason given.
7. **Dead space** in the middle hides sections C and D; internal words ("FF_ESPN_League", "manual pick").

## 2. The pattern used on every tab

1. Title that names the current pick, then the yellow cells, always in rows 1 to 3.
2. **The short version**: 4 to 7 rows of question, **answer**, detail, games behind it.
3. Numbered sections with the detail. The two sides always sit in the same columns (B to F and H to L).

A formula cell cannot be partly bold, so the bold answer and its detail are separate cells. Freeze only row 1, so the title stays visible and a phone keeps its space.

## 3. The tabs

**`Home`.** "What do you want to know?" with five links and one line each; "Next games: week 16" with time, records, favorite, over/under; "Good to know" (old copy, phone, Protected View). The top row says `Data through 2026 season, week 15`. No pickers.

**`Matchup`.**
- Pickers: `Step 1. Pick a game`. The first entry in the list is `My own two teams`; only then do the three cells of `Step 2. Your two teams, and who is at home` turn yellow. Otherwise they are grey and say `not used`. Nothing overrides anything.
- Short version: `Who scores more this season?`, `And with PHI at home?`, `Lately?`, `When these two met?`, `Easiest spot for HOU?`, `Easiest spot for PHI?`, `Best player when they met?` "Easiest spot" skips kickers: for HOU the answer would be "kickers", which is true and useless.
- `1 Points per game` (real points), `2 Which positions have it easy?` (words EASY / average / HARD, with a `Show` list), `3 When these two met`, `4 Best players when these two met`, `5 Fantasy points per game, whole team`, `6 Season by season`, `7 Every meeting since 2017`. The list of variable length is last, so its empty rows are invisible.

**`Player Props`.**
- Pickers: `1. Team`, `2. Position`, `3. Player`, `4. What to count`, `5. The line`, `6. Opponent` (starts at `Next opponent`). Players who played this season are listed, best first: at most 10 names per list today.
- Short version: `Does he usually beat 99.5?` → **Over in 10 of 14 games**; `Lately?`; `At home, like this game?`; `Against LA?`; `Is LA easy for receivers?`
- Chart of the last 10 games; `1 Over or under, by group of games` (this season beside all seasons); `2 Game by game` (last 20, `▲ OVER` / `▽ under`).
- "Easy" is measured in the statistic being bet (yards allowed to all WRs), not in fantasy points.

**`Game Bets`.**
- Follows the game on `Matchup`, with the link `Change it on Matchup →`. Two optional yellow cells take the user's own spread and over/under; empty = the posted line.
- `This game's lines` in plain words: **HOU −7, PHI +7**, "A bet on HOU wins if HOU wins by 8 or more."
- Short version: `Who beats the spread?`, `HOU away, PHI at home?`, `Lately?`, `Do they win or lose by 8+?`, `Do their games pass 36.5?` The last two test this game's line against each team's season.
- `1 Record against the spread and the over/under` (home, away, favorite, underdog, last 3, last 5), `2 When these two met`, `3 Last 10 games of each team`.

**`Players`.** Team, position, player, season. This list also holds past players (up to 37 names for one team and position), current ones first. Short version, points per week chart, `1 Season by season`, `2 Week by week`. Statistic columns change with the position.

**`My Scoring`.**
- `Rules to use`: `My rules` or `Starting rules`. That is the undo: one cell, and the user's numbers are kept.
- `Do the tabs use it yet?` compares the rules on screen with a copy the last refresh saved: `✓ Yes`, or `⚠ Not yet. The points still use the old rules. Do step 2.`
- Three numbered steps, then the rules by group: `Your rule`, `Starting rule`, `◄ changed`, `In plain words` ("100 passing yards = 4 points"). Rules worth 0 are last. Overlapping rules (total field goals, fumbles by type, misses by distance) are not shown, so nobody counts a play twice.

### Empty, wrong and few-games states (`states.png`)

| Situation | What the user sees |
|---|---|
| A pick is missing | `👉 Pick the second team in the yellow cell K2.` The tables stay blank: no #N/A, no zeros |
| Same team twice | `👉 You picked KC twice. Pick two different teams.` |
| Old player left after changing team | Dashed red border and `👉 … is not a PHI WR. Pick a player again in step 3.` |
| No line typed | His average, and `👉 Type a line in step 5.` |
| No line posted | `👉 No line in this copy yet. Type your own …` |
| Teams never met | `No games between these two since 2017.` |
| Old copy | `This copy has no upcoming games any more. You can still compare any two teams.` |
| Few games | `3 (few)` in the Games cell; the same word in the short version. Limits: 5 games, 3 for meetings and players in them. Percentages only from 5 games (props) or 10 (teams) |

## 4. What must survive, and where it is

| From 3.006 | Now |
|---|---|
| Upcoming game or any two teams; record | `Matchup` row 2; section 1 (record now per group of games) |
| All, home, away, neutral, last 3, last 5, latest season, earlier seasons | Sections 1 and 5. Home and away are shown twice: this season and since 2017 |
| Season by season with chart | Section 6 |
| Every meeting with score, round and points | Summary in 3, full list in 7 |
| Offense v defense by position, league average, rank | Section 2. Groups of games through `Show`: this season, home, away, last 3, last 5 |
| Offense plus D/ST total | Last row of section 2, last column of 5 and 6 |
| Top players in the meetings | Section 4, still 3 per position |
| Warnings for few games | `(few)` in words, plus color |
| 2025 kickoff rule | Warning line under section 6; add it to the notes of 3, 5 and 7 when built |

**Changed:** the few-games limit for players in the meetings goes from 2 to 3. **Not visible at once:** the groups of games in section 2, one at a time instead of five tables.

## 5. Wording rules

- Questions as a friend would ask them; answers start with a team, a name or a count.
- "7 of 10 games" before any percentage. Always say which games.
- "gives up", not "allows the most"; "won 5, lost 9", not a rank alone. Ranks past the middle flip: "4th fewest", not "29th most".
- Say "points" only for real points; otherwise "fantasy points".
- Betting words once, explained on the spot: spread, over/under, push. Never lock, best bet, value, should, will.
- Code and name in lists ("LA Rams", "LAC Chargers"), code alone in tables.
- `▲` marks the better of two; EASY and HARD are written out. Color only repeats them.

## 6. For the builder

- Precompute the averages and ranks by team, group and position in Power Query, and sort games by player. `Player Props` then reads one player's block (185 games at most), not 70,000 rows.
- `▲` and `(few)` are number formats set by conditional formatting, so the cells remain numbers.
- The schedule file still writes OAK for the Raiders before 2020; the player data writes LV. Map it, or records are split.
- The posted `spread_line` must change sign for the home team. Checked against the money line: HOU at PHI is HOU −7.

## 7. Weak points

1. **An answer line hides nuance.** "HOU" for "who scores more?" can rest on 0.1 points. Below 0.1 it says "About even"; the committee may want a wider band.
2. **`Matchup` is still long** (about 110 rows). I kept everything the brief lists. Sections 5 and 6 could move to their own tab.
3. **`Game Bets` depends on a pick made on another tab.** Someone who opens `Game Bets` first has to follow a link.
4. **Own numbers go stale.** A spread typed for one game stays when the game changes. The tab must show `Using your number` beside it, and `Clear it if you changed the game`.
5. **EASY / HARD is a rank, not a measurement.** Ranks 1 to 8 always exist, even when all teams are close, and after a few weeks they mean little.
6. **Missing zeros in props.** A player who played without any recorded statistic has no row, so "over" can look slightly too frequent. The tab says so; better data would fix it.
7. **Not tested in Excel or on a phone.** The pictures are HTML on a cell grid. On a phone the second team's columns will need scrolling.
