"""Every number, edge and bar on the Matchup sheet against a separate calculation."""

import pytest

from cases import ABBR, EDGE_KEYS, NOW, SEASONS, T, TEAM_IDS, clock, one, rank, rank_mark, row_of, same
from nbaworkbook.sheets.stats import DEFENSE_STATS, TEAM_STATS

STATS = {label: (key, high == 1, bool(judged)) for label, key, high, judged in TEAM_STATS}
EDGE_LINES = [next(label for label, (key, *_) in STATS.items() if key == wanted) for wanted in EDGE_KEYS]
AWAY_BAR, HOME_BAR = "2F5D9B", "B45309"
TEAMS = {i: n for n, i in TEAM_IDS.items()}
MID = 8


def ordinal(n):
    return f"{n}{'th' if n in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


@pytest.fixture
def match(case):
    """The sheet, the game (None for an own pick) and both teams."""
    up = T["UpcomingGames"]
    away, home, game = TEAM_IDS.get(case.pick("AwayPick", "")), TEAM_IDS.get(case.pick("HomePick", "")), None
    if not (away and home) or away == home:
        game = next((g for g in up if g["game"] == case.pick("GamePick", "")), up[0] if up else None)
        away, home = (game["away_team_id"], game["home_team_id"]) if game else (None, None)
    if not away:
        pytest.skip("no upcoming games in the published data")
    return case.book["Matchup"], game, away, home


def number(team, key):
    return one("TeamSeasons", team_id=team, season=NOW, season_type="REG")[key]


def place(team, label):
    key, high, _ = STATS[label]
    return rank([r for r in T["TeamSeasons"] if r["season"] == NOW and r["season_type"] == "REG"], key, number(team, key), high)


def test_heading_and_message(case, match):
    ws, game, away, home = match
    picked, same_team = case.pick("GamePick", ""), case.pick("AwayPick", "x") == case.pick("HomePick", "y")
    assert (ws["B5"].value or "") == ("Pick two different teams." if same_team else
                                      "The game you picked is no longer listed. This is the next one." if picked.startswith("2001") else "")
    assert (ws["B6"].value, ws["I6"].value) == (TEAMS[away], TEAMS[home])
    assert ws["H6"].value == ("at (neutral site)" if game and game["neutral_site"] else "at")
    when = f"{game['game_date']:%a, %b} {game['game_date'].day}" + (f", {clock(game['tipoff_et'])} ET" if game["tipoff_et"] else "") if game else "Your own pick"
    assert ws["H8"].value == when


def test_edges_and_bars(case, match):
    ws, game, away, home = match
    top = row_of(ws, "Wins and losses", col=MID)
    assert (ws.cell(top - 2, 2).value, ws.cell(top - 2, 11).value) == (f"◄ {ABBR[away]} better", f"{ABBR[home]} better ►")
    assert ws.cell(top - 2, MID).value == f"{SEASONS[NOW]}, per game"

    def record(row):
        return f"{row['wins']}-{row['losses']}" if row else None
    for i, label in enumerate(("Wins and losses", "Last 10 games", "Away record  |  home record", "Days off before the game")):
        assert ws.cell(top + i, MID).value == label
        for c, team, side in ((7, away, "away"), (9, home, "home")):
            rest = game[f"{side}_rest_days"] if game else None
            want = (record(one("TeamSeasons", team_id=team, season=NOW, season_type="REG")), record(one("TeamForm", team_id=team, split="LAST10")),
                    record(one("TeamForm", team_id=team, split=side.upper())), None if rest is None else str(rest))[i]
            assert ws.cell(top + i, c).value == want, (label, side)

    lines = [r for r in range(top + 4, row_of(ws, "Number in the bar")) if ws.cell(r, 7).value is not None]
    assert [ws.cell(r, MID).value for r in lines] == EDGE_LINES
    gaps = {}
    for r, label in zip(lines, EDGE_LINES):
        key, _, judged = STATS[label]
        a, h = place(away, label), place(home, label)
        for c, want in ((7, number(away, key)), (6, a), (9, number(home, key)), (10, h)):
            same(ws.cell(r, c), want, label)
        for c, n in ((6, a), (10, h)):                  # 1st, 2nd, 3rd: the base format says "th"
            ending = case.marks.get(("Matchup", ws.cell(r, c).coordinate), {}).get("format", '0"th"')
            assert ending == f'0"{ordinal(n).lstrip("0123456789")}"', label
        gap = h - a if judged else 0
        left = "style" if not judged else "even" if abs(gap) < 3 else f"◄ {gap}" if gap > 0 else None
        right = "style" if not judged else "even" if abs(gap) < 3 else f"{-gap} ►" if gap < 0 else None
        assert (ws.cell(r, 5).value, ws.cell(r, 11).value) == (left, right), label
        long = sum(abs(gap) >= places for places in (3, 8, 15, 22))
        assert [case.fill("Matchup", ws.cell(r, c)) for c in (5, 4, 3, 2)] == [AWAY_BAR if gap > 0 and i < long else None for i in range(4)], label
        assert [case.fill("Matchup", ws.cell(r, c)) for c in (11, 12, 13, 14)] == [HOME_BAR if gap < 0 and i < long else None for i in range(4)], label
        if judged:
            gaps[label] = gap

    for cell, sign in (("B7", 1), ("I7", -1)):
        edges = [label for label, gap in gaps.items() if sign * gap >= 3]
        assert ws[cell].value == len(edges)
        largest = max(gaps, key=lambda label: sign * gaps[label])       # the first one wins a tie
        own, other = (away, home) if sign > 0 else (home, away)
        assert ws[cell.replace("7", "9")].value == (f"{largest}, {ordinal(place(own, largest))} against {ordinal(place(other, largest))}" if edges else "none")
    even = sum(abs(gap) < 3 for gap in gaps.values())
    assert ws["H7"].value == f"edges out of 15  ({even} even)" and len(gaps) == 15 == ws["B7"].value + ws["I7"].value + even


def test_the_longest_bars_occur(books):
    """The two teams of this case were chosen for it."""
    ws = books["teams"].book["Matchup"]
    rows = range(row_of(ws, "Wins and losses", col=MID), row_of(ws, "Number in the bar"))
    for column, bar in (("B", AWAY_BAR), ("N", HOME_BAR)):
        assert bar in [books["teams"].fill("Matchup", ws[f"{column}{r}"]) for r in rows]


def test_detail_has_every_number(case, match):
    ws, _, away, home = match
    top = row_of(ws, "Detail: every team number")
    assert (ws.cell(top + 1, 4).value, ws.cell(top + 1, 9).value) == (TEAMS[away], TEAMS[home])
    assert [ws.cell(top + 2, c).value for c in range(4, 14)] == ["Away", "Last 10", "Rank", "Season", f"{SEASONS[NOW]}, per game", "Season", "Rank", "Last 10", "Home", "average"]
    found = {ws.cell(r, MID).value: r for r in range(top + 3, row_of(ws, "Detail: what each")) if ws.cell(r, 1).value}
    assert found.keys() == STATS.keys()
    for label, r in found.items():
        key, _, judged = STATS[label]
        assert ws.cell(r, 1).value == key
        same(ws.cell(r, 13), one("TeamSeasons", team="LEAGUE", season=NOW, season_type="REG")[key], label)
        for (season, ranked, last10, part), team, split in (((7, 6, 5, 4), away, "AWAY"), ((9, 10, 11, 12), home, "HOME")):
            same(ws.cell(r, season), number(team, key), label)
            same(ws.cell(r, ranked), place(team, label), label)
            assert case.fill("Matchup", ws.cell(r, ranked)) == (rank_mark(place(team, label)) if judged else None), label
            same(ws.cell(r, last10), one("TeamForm", team_id=team, split="LAST10").get(key), label)
            same(ws.cell(r, part), one("TeamForm", team_id=team, split=split).get(key), label)


def test_what_each_team_allows(case, match):
    ws, _, away, home = match
    top = row_of(ws, "Detail: what each")
    assert (ws.cell(top + 1, 2).value, ws.cell(top + 1, 9).value) == (f"{TEAMS[away]} allow", f"{TEAMS[home]} allow")
    for r, (label, key) in enumerate(DEFENSE_STATS, start=top + 3):
        key = key or case.fantasy
        assert ws.cell(r, MID).value == label
        for p, position in enumerate("GFC"):
            group = {d["team_id"]: d for d in T["DefenseByPosition"] if (d["season"], d["season_type"], d["position"]) == (NOW, "REG", position)}
            same(ws.cell(r, 15 + p), group["0"][key], (position, label))
            for c, team in ((2 + 2 * p, away), (9 + 2 * p, home)):
                want = rank(group.values(), key, group[team][key])
                same(ws.cell(r, c), group[team][key], (position, label))
                same(ws.cell(r, c + 1), want, (position, label))
                assert case.fill("Matchup", ws.cell(r, c + 1)) == rank_mark(want, label == "TOV"), (position, label)
