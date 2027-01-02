# Adversarial review of proposals A and B

Pictures first, then proposals, then the data files. Nothing was tested in Excel or on a phone; † = Excel behavior from my own knowledge, to prove in a trial file.

**Verdict: B misleads less; A answers faster. Build B's tables with A's question-and-answer rows, after fixing findings 1 to 8.**

## Six tasks, from the pictures only

| Task | A | B |
|---|---|---|
| Beat the line at home? | In the short version, but only when the next game is at home | Clear in the table (2 of 5), not in the short answer |
| Who usually wins this pairing? | Immediate, marked "(few)" | Hidden under "Last meeting", no few-games mark |
| Easy matchup? | Immediate | Found, in a dense sentence |
| Favorite against the spread? | First screen, not in the short version | Second screen, not in the short answer |
| Another game? | Detour from `Game Bets` to `Matchup` | Easy |
| Points per catch, and back? | **Can fail (finding 2)** | Clear |

Phone: both scroll sideways. B's "only K-N falls off the screen" cannot hold at a readable size (B to I is about 900 px).

## Findings, worst first

| # | Design, tab | What the person wrongly believes or does | Smallest fix |
|---|---|---|---|
| 1 | Both, `Player Props` | **Leftover line.** Change the statistic and 99.5 yards becomes 99.5 catches: "Over in 0 of 14" looks real. | If the line is over twice or under half his average, ask "Is 99.5 still the right line for catches?" instead of counting. |
| 2 | A, `My Scoring` | With "Starting rules" selected, no step says to choose "My rules". The user types 0.5, refreshes and trusts **points that did not change**. | B's step 1. In both: "Your changes are not in use" when numbers differ but league rules are selected. |
| 3 | A, `Game Bets` | **Own spread, wrong sign.** Typing 7 for a 7-point favorite makes it the underdog. The number also stays for the next game. | Drop the box, as B does. |
| 4 | B, `Player Props` | The short answer says only "Easy (10th)". Below, the same defense is Tough (30th) in the last 5 and Tough (24th) in fantasy points, and allows just 4% above average. | Easy = ranks 1 to 8 **and** 10% above average; Tough mirrored. Add "last 5: Tough" when they disagree. A needs the margin too. |
| 5 | B, `Matchup`, `Game Bets` | **Forgotten "All since 2017".** KC–BUF reads 27.3 v 27.1, about even; this season it is 24.1 v 30.3. | Short answer always uses this season. Mark the box when it is set to anything else. |
| 6 | Both, `Home`, `Matchup`, `Game Bets` | **A past game shown as next.** HOU at PHI, Dec 24, is already past. Both warn only when no upcoming game is left. | Compare the date with TODAY(): "Date has passed; result not in this copy". |
| 7 | A, `Matchup` | **▲ on the lower number:** "Allowed ▲ 17.1" reads as "up". It also marks trivial leads (120.9 v 120.6). | B's ✓ and minimum gap. |
| 8 | A, `Player Props`, `Game Bets` | Only OVER and "yes" are green; under is grey. **The nearest thing to a tip in either design.** | Same neutral style for both, as B does. |
| 9 | B, all | "3 of 3" and "2 of 5" carry no warning; `*` needs the side note. | "(few)" below 5 games (3 for meetings), also in the short answer. |
| 10 | A, `Matchup` | Short version: TE 4th most, "see 2 below". Section 2, set to Last 5: 5th. **Two answers, no reason.** | Say "this season" in the answer. |
| 11 | Both, `Matchup` | D/ST averages since 2017 mix kickoff rules: "last 5: 189" beside "142" looks like a better defense. A warns only far below. | Note directly under each block that mixes them. |
| 12 | Both, `Player Props` | **Missing zeros** can raise the over rate. A says so; B says "a bye, or he did not play", which can be false. | A's sentence, beside the over count. |
| 13 | Both, `Player Props` | **Traded player** (17 skill players in 2026): "Home" and "Against" include games for the old team, unmarked. | Add the team to each game row. |
| 14 | Both, `My Scoring` | An emptied box: B counts 0, A does not say. `1/2` becomes a date, about 46,000 points per catch. | Accept only -100 to 100; an empty box is an error. |
| 15 | A, `Players` | "Points a game" is fantasy points and includes playoffs, so it differs from the user's app. | "Fantasy points", regular season, as B. |
| 16 | B, `Home` | "You cannot break anything" is false: data sheets are unprotected, and pasting can remove a list†. | "Change only the yellow boxes." |

**Not handled by either**
- **Week 1 and off-season:** "this season" is empty, and early ranks rest on one or two games. Use last season, clearly named, until week 4.
- **Injured or benched:** 136 of 618 skill players have not played since week 11, yet "last 5" looks current. Show "Last played: week 11".
- **Rookie:** say "First season in this data". **Bye:** always show the date of the next game.
- **Failed refresh**, as in the first speed test: say what to do next.

Handled by both: same team twice, empty team box, player not on the team, no line posted.

## Doubtful in Excel

1. **A's thick border on "this game's" row cannot follow the pick:** conditional formats offer thin borders only†. Use B's fixed "This game" row.
2. **B's blocks cannot move.** Block 5 is drawn at row 51 for HOU–PHI and 62 for KC–BUF. Without macros the space is fixed: SEA–SF met 22 times, the median pairing 4, so about 18 blank rows. "The table under it is hidden" fails too. Put the meeting list last, as A does.
3. **Charts with under 10 games:** empty text plots as 0, so a rookie seems to have zero-yard games†. Use #N/A or shrinking named ranges.
4. **"Not used" is only a look.** The cell stays editable; formulas must ignore it.
5. **"Do the tabs use it yet?"** can say Yes over old points if the rules copy has its own query. Store it in the scored table.
6. **✓, ▲ and (few) as conditional number formats, and jump links under frozen rows,** are unproven on phones and the web.
7. **About one second per pick** is untested in both.
