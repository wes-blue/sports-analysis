"""Every number and mark on the Player sheet against a separate calculation."""

import fill
import marks
from cases import ABBR, FANTASY, GREEN, NOW, PLAYER_IDS, RED, SCORING, SEASONS, T, clock, one, rank, rank_mark, row_of, same
from nbaworkbook.queries import OWN
from nbaworkbook.sheets.stats import PLAYER_STATS, SPLITS



def keys(case):
    return [k or case.fantasy for _, k in PLAYER_STATS]


def marked(value, usual) -> tuple[bool, bool]:
    """Whether a value is at least 10% above, or below, the usual one."""
    if None in (value, usual):
        return False, False
    more, less = (1.1, 0.9) if usual >= 0 else (0.9, 1.1)
    return value > usual and value >= more * usual, value < usual and value <= less * usual


def test_form_and_its_marks(case):
    ws, name = case.book["Player"], case.pick("PlayerPick", "LeBron James")
    season = one("PlayerForm", player_id=PLAYER_IDS[name], split="SEASON")
    seen = set()
    for r, (split, label) in enumerate(SPLITS, start=row_of(ws, f"{SEASONS[NOW]}, per game") + 1):
        assert ws.cell(r, 2).value == label
        want = one("PlayerForm", player_id=PLAYER_IDS[name], split=split)
        few = want.get("games") is not None and want["games"] < 5
        for c, key in enumerate(["games", *keys(case)], start=3):
            cell, value, usual = ws.cell(r, c), want.get(key), season.get(key)
            same(cell, value, (name, split, key))
            up, down = marked(value, usual) if c > 3 and split != "SEASON" and not few else (False, False)
            good = down if key == "tov_pg" else up
            mark = case.marks.get(("Player", cell.coordinate), {})
            assert mark.get("fill") == ((GREEN if good else RED) if up or down else None), (split, key)
            number = "0.0%_)" if key.endswith("_pct") else "0.0_)"
            assert mark.get("slanted", False) == few, (split, key)
            assert mark.get("format") == (f'"{"▲" if up else "▼"}" {number}' if up or down else None), (split, key)
            seen.add((key == "tov_pg", up, down))
    if case.name == "default":
        assert {(False, True, False), (False, False, True)} <= seen


def test_marks_of_averages_below_zero(tmp_path):
    """Of -2, 10% more is -1.8 and 10% less is -2.2."""
    values = dict(zip((s for s, _ in SPLITS), (-2, -1.9, -1.8, -2.1, -2.2, 0.5, -9, -2, None)))
    fill.write(tmp_path / "empty.xlsx", {})
    rules = marks.rules(tmp_path / "empty.xlsx", ("Player",))
    fill.write(tmp_path / "book.xlsx", {"Players": [{"player": "Test", "player_id": "1"}], "PlayerForm": [
        {"player_id": "1", "split": s, "games": 9, FANTASY: v} for s, v in values.items() if v is not None]}, {"PlayerPick": "Test"}, (marks.sheet(rules),))
    fill.calculate(tmp_path / "book.xlsx", tmp_path)
    book = fill.read_analysis(tmp_path / "calculated" / "book.xlsx")
    looks, top, column = marks.shown(book, rules), row_of(book["Player"], "Season, all games"), "".join(c for c in book["Player"].cell(1, 3 + len(PLAYER_STATS)).coordinate if c.isalpha())
    assert [book["Player"][f"{column}{top + i}"].value for i in range(8)] == [*values.values()][:8]
    assert [looks.get(("Player", f"{column}{top + i}"), {}).get("fill") for i in range(9)] == [None, None, GREEN, None, RED, GREEN, RED, None, None]


def test_the_cases_have_marks_for_turnovers_and_a_few_games_that_would_be_marked(books):
    rows, turnovers = [], set()
    for name in (c.pick("PlayerPick", "LeBron James") for c in books.values()):
        form = {r["split"]: r for r in T["PlayerForm"] if r["player_id"] == PLAYER_IDS[name]}
        rows += [(form["SEASON"]["games"] < 5, any(any(marked(r[k], form["SEASON"][k])) for k in ("pts_pg", "eff_pg"))) for r in form.values() if r["games"] < 5]
        turnovers |= {marked(r["tov_pg"], form["SEASON"]["tov_pg"]) for r in form.values() if r["games"] >= 5}
    assert {(True, False), (False, True)} <= turnovers
    assert {(True, True), (False, True)} <= set(rows)


def test_the_note_on_the_scoring(books):
    wanted = dict.fromkeys(books, "") | {"traded": "FPTS: your own points.", "few": "FPTS: your own points.",
                                         "center": "FPTS: your points at the last refresh. Click Refresh All."}
    assert {name: c.book["Player"]["B5"].value or "" for name, c in books.items()} == wanted
    for sheet, line in (("Matchup", "Rank 1 allows the most."), ("Props", "Opponent allows: per game")):
        ends = {name: next(v for v, in c.book[sheet].iter_rows(min_col=2, max_col=2, values_only=True) if line in str(v)) for name, c in books.items()}
        assert {name: "FPTS: " + text.partition("FPTS: ")[2] if "FPTS: " in text else "" for name, text in ends.items()} == wanted, sheet
    row = row_of(books["default"].book["Start"], "Fantasy scoring")
    starts = {name: c.book["Start"].cell(row, 4).value.split(".")[0] for name, c in books.items()}
    usual, mine = "To count with the points you type, pick My own points on the Fantasy sheet, cell E35", "Your own points, typed on the Fantasy sheet, count on every sheet"
    assert starts == {"default": usual, "teams": usual, "traded": mine, "few": mine, "retired": "The points you typed on the Fantasy sheet do not count now",
                      "center": "You typed new points on the Fantasy sheet"}
    assert {name: c.book["Start"].cell(row, 3).value for name, c in books.items()} == {n: OWN if n in ("traded", "few", "center") else SCORING for n in books}


def test_next_opponent(case):
    ws, name = case.book["Player"], case.pick("PlayerPick", "LeBron James")
    season = one("PlayerForm", player_id=PLAYER_IDS[name], split="SEASON")
    listed = one("FantasyPlayers", player_id=PLAYER_IDS[name])
    team = listed.get("team_id")                             # where the player is now, not the team of the latest game
    game = next((g for g in T["UpcomingGames"] if team and team in (g["home_team_id"], g["away_team_id"])), None)
    where = next((t["team_name"] for t in T["Teams"] if t["team_id"] == team), None)
    assert (f", {where}." if where else ", on no team now.") in ws["I4"].value
    top = row_of(ws, "Allows per game")
    if not game:
        assert not any(ws.cell(r, c).value for r in range(top, top + 3) for c in range(3, 24))
        assert season or ws["I4"].value.endswith("No games this season.")
        return
    home = game["home_team_id"] == team
    rival = game["away_team_id" if home else "home_team_id"]
    plural = {"G": "guards", "F": "forwards", "C": "centers"}[season["position"]]
    assert ws.cell(top - 1, 2).value == f"What {ABBR[rival]} allows to {plural}"
    assert (" on a neutral court against " if game["neutral_site"] else " against " if home else " at ") + ABBR[rival] in ws["I5"].value
    assert ws["I5"].value.endswith(f", {clock(game['tipoff_et'])} ET." if game["tipoff_et"] else f"{ABBR[rival]}.")
    where = dict(season=NOW, season_type="REG", position=season["position"])
    allowed, league = one("DefenseByPosition", team_id=rival, **where), one("DefenseByPosition", team="LEAGUE", **where)
    group = [r for r in T["DefenseByPosition"] if all(r[k] == v for k, v in where.items())]
    same(ws.cell(top, 3), allowed["box_games"])
    for c, key in enumerate(keys(case), start=4):
        place = rank(group, key, allowed[key]) if key in allowed else None
        same(ws.cell(top, c), allowed.get(key), key)
        same(ws.cell(top + 1, c), league.get(key), key)
        same(ws.cell(top + 2, c), place, key)
        assert case.fill("Player", ws.cell(top + 2, c)) == rank_mark(place, key == "tov_pg"), key


def test_the_position_is_the_latest_one(case):
    """A retired player has no form: the position then comes from the seasons, in any order."""
    ws, pid = case.book["Player"], PLAYER_IDS[case.pick("PlayerPick", "LeBron James")]
    if not one("PlayerForm", player_id=pid, split="SEASON"):
        seasons = [r for r in T["PlayerSeasons"] if r["player_id"] == pid and r["season_type"] == "REG" and r["is_total"] == 1]
        latest = max(seasons, key=lambda r: r["season"])["position"]
        assert ws["I4"].value.startswith({"G": "Guard", "F": "Forward", "C": "Center"}[latest])


def test_seasons(case):
    ws, pid = case.book["Player"], PLAYER_IDS[case.pick("PlayerPick", "LeBron James")]
    kind = "POST" if case.pick("PlayerGamesPick", "") == "Playoffs" else "REG"
    top = row_of(ws, "Season by season")
    for r, year in enumerate(sorted(SEASONS, reverse=True), start=top + 1):
        want = one("PlayerSeasons", player_id=pid, season=year, season_type=kind, is_total=1)
        team = want.get("team", "").replace("TOT", "2+ teams")
        assert ws.cell(r, 2).value == SEASONS[year] + (f"  {team}" if team else "")
        for c, key in enumerate(["games", *keys(case)], start=3):
            same(ws.cell(r, c), want.get(key), (year, key))
        assert ws.cell(top, 23).value == "FPTS total" and ws.cell(r, 23).number_format == "#,##0_)"
        total = round(want["games"] * want[case.fantasy], 3) if want else None
        same(ws.cell(r, 23), total if total is None else int(abs(total) + 0.5) * (1 if total > 0 else -1), year)


def test_latest_games_and_how_often(case):
    ws, pid = case.book["Player"], PLAYER_IDS[case.pick("PlayerPick", "LeBron James")]
    games = sorted((g for g in case.rows["GameLog"] if g["player_id"] == pid), key=lambda g: -g["game_order"])
    top = row_of(ws, "Latest games") + 1
    for i in range(20):
        want = games[i] if i < len(games) else {}
        same(ws.cell(top + i, 3), want.get("result"))
        assert case.fill("Player", ws.cell(top + i, 3)) == {"W": GREEN, "L": RED}.get(want.get("result"))
        for c, key in enumerate(keys(case), start=4):
            same(ws.cell(top + i, c), want.get(key.removesuffix("_pg")), (i, key))
        if want:
            assert ws.cell(top + i, 2).value == f"{want['game_date']:%a, %b} {want['game_date'].day}  { {'HOME': 'vs', 'AWAY': 'at', 'NEUTRAL': 'neutral,'}[want['home_away']]} BOS"

    r = row_of(ws, "Pick a statistic")
    stat = (dict(PLAYER_STATS)[case.pick("ReachStat", "PTS")] or case.fantasy).removesuffix("_pg")
    hits = [g[stat] >= case.pick("ReachNumber", 20) for g in games]
    for c, n in ((9, 5), (11, 10), (13, 20), (15, len(hits))):
        same(ws.cell(r, c), f"{sum(hits[:n])} of {len(hits[:n])}" if hits else None, n)
        same(ws.cell(r, c + 1), sum(hits[:n]) / len(hits[:n]) if hits else None, n)
