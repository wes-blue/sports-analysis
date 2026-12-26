"""Every number and mark on the Player sheet against a separate calculation."""

from cases import ABBR, FANTASY, GREEN, NOW, PLAYER_IDS, RED, SEASONS, T, one, rank, rank_mark, row_of, same
from nbaworkbook.sheets.stats import PLAYER_STATS, SPLITS

KEYS = [k or FANTASY for _, k in PLAYER_STATS]


def test_form_and_its_marks(case):
    ws, name = case.book["Player"], case.pick("PlayerPick", "LeBron James")
    season = one("PlayerForm", player_id=PLAYER_IDS[name], split="SEASON")
    seen = set()
    for r, (split, label) in enumerate(SPLITS, start=row_of(ws, f"{SEASONS[NOW]}, per game") + 1):
        assert ws.cell(r, 2).value == label
        want = one("PlayerForm", player_id=PLAYER_IDS[name], split=split)
        for c, key in enumerate(["games", *KEYS], start=3):
            cell, value, usual = ws.cell(r, c), want.get(key), season.get(key)
            same(cell, value, (name, split, key))
            up = c > 3 and split != "SEASON" and None not in (value, usual) and value > usual and value >= 1.1 * usual
            down = c > 3 and split != "SEASON" and None not in (value, usual) and value < usual and value <= 0.9 * usual
            good = down if key == "tov_pg" else up
            mark = case.marks.get(("Player", cell.coordinate), {})
            assert mark.get("fill") == ((GREEN if good else RED) if up or down else None), (split, key)
            number = "0.0%_)" if key.endswith("_pct") else "0.0_)"
            assert mark.get("format") == (f'"{"▲" if up else "▼"}" {number}' if up or down else None), (split, key)
            seen.add((key == "tov_pg", up, down))
    if case.name == "default":
        assert {(True, True, False), (False, True, False), (False, False, True)} <= seen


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
        assert not any(ws.cell(r, c).value for r in range(top, top + 3) for c in range(3, 22))
        assert season or ws["I4"].value.endswith("No games this season.")
        return
    home = game["home_team_id"] == team
    rival = game["away_team_id" if home else "home_team_id"]
    plural = {"G": "guards", "F": "forwards", "C": "centers"}[season["position"]]
    assert ws.cell(top - 1, 2).value == f"What {ABBR[rival]} allows to {plural}"
    assert (" on a neutral court against " if game["neutral_site"] else " against " if home else " at ") + ABBR[rival] in ws["I5"].value
    where = dict(season=NOW, season_type="REG", position=season["position"])
    allowed, league = one("DefenseByPosition", team_id=rival, **where), one("DefenseByPosition", team="LEAGUE", **where)
    group = [r for r in T["DefenseByPosition"] if all(r[k] == v for k, v in where.items())]
    same(ws.cell(top, 3), allowed["box_games"])
    for c, key in enumerate(KEYS, start=4):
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
    for r, year in enumerate(sorted(SEASONS, reverse=True), start=row_of(ws, "Season by season") + 1):
        want = one("PlayerSeasons", player_id=pid, season=year, season_type=kind, is_total=1)
        team = want.get("team", "").replace("TOT", "2+ teams")
        assert ws.cell(r, 2).value == SEASONS[year] + (f"  {team}" if team else "")
        for c, key in enumerate(["games", *KEYS], start=3):
            same(ws.cell(r, c), want.get(key), (year, key))


def test_latest_games_and_how_often(case):
    ws, pid = case.book["Player"], PLAYER_IDS[case.pick("PlayerPick", "LeBron James")]
    games = sorted((g for g in case.rows["GameLog"] if g["player_id"] == pid), key=lambda g: -g["game_order"])
    top = row_of(ws, "Latest games") + 1
    for i in range(20):
        want = games[i] if i < len(games) else {}
        same(ws.cell(top + i, 3), want.get("result"))
        assert case.fill("Player", ws.cell(top + i, 3)) == {"W": GREEN, "L": RED}.get(want.get("result"))
        for c, key in enumerate(KEYS, start=4):
            same(ws.cell(top + i, c), want.get(key.removesuffix("_pg")), (i, key))
        if want:
            assert ws.cell(top + i, 2).value == f"{want['game_date']:%a, %b} {want['game_date'].day}  { {'HOME': 'vs', 'AWAY': 'at', 'NEUTRAL': 'neutral,'}[want['home_away']]} BOS"

    r = row_of(ws, "Pick a statistic")
    stat = dict(PLAYER_STATS)[case.pick("ReachStat", "PTS")].removesuffix("_pg")
    hits = [g[stat] >= case.pick("ReachNumber", 20) for g in games]
    for c, n in ((9, 5), (11, 10), (13, 20), (15, len(hits))):
        same(ws.cell(r, c), f"{sum(hits[:n])} of {len(hits[:n])}" if hits else None, n)
        same(ws.cell(r, c + 1), sum(hits[:n]) / len(hits[:n]) if hits else None, n)
