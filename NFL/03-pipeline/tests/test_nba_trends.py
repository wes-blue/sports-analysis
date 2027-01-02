"""Every number of ``Trend Charts`` and of its two charts agrees with ``nba_trends_oracle``, which does not use the formulas."""

from __future__ import annotations

import random
import re

import pytest

from nba_trends_oracle import COLUMNS, FEW, PLAYER, SHOWN, TEAM, Trends
from nba_worlds import WORLDS, World, grey
from nflpipe import tab_names
from nflpipe import one_screens as screens
from nflpipe.nba_tabs import charts, trends
from screens_oracle import NAMES
from test_one_screens import equal, files, rules  # noqa: F401 (fixtures)

TAB = tab_names.TRENDS
full = lambda code: f"{code} {NAMES[code]}"


@pytest.fixture(scope="module")
def world(files, rules):
    return World(files, rules, trends.TAB, Trends)


def lines(world, values) -> dict[str, list[tuple]]:
    """Name of each line of the second chart, and the seasons chart: its points, left out where Excel gets #N/A."""
    page = world.made.pages[TAB]
    out = {}
    for _, _, chart in page.charts:
        for s in chart.series:
            cells = [charts._cells(values, ref) for ref in (s.labels, s.values)]
            out[f"{len(out)} {s.name}" if s.name.startswith("=") else s.name] = [(x, y) for x, y in zip(*cells) if isinstance(y, (int, float)) and not isinstance(y, bool)]
            assert all(isinstance(y, (int, float)) or str(y) == screens.NOT_AVAILABLE for y in cells[1]), "a missing value must be #N/A, not an empty text: that would be drawn as 0"
    return out


def see(world, when: str, **picks) -> dict[str, object]:
    """The tab, and both charts, compared with the oracle."""
    got = world.see(when, **picks)
    truth, values = world.truth[when].chart, world.all_values(when, **picks)
    drawn = lines(world, values)
    seasons = [drawn[k] for k in drawn if k[0].isdigit()]
    for row, line in zip((26, 27, 28, 30, 29), seasons):
        want = [(i + 0.5, got[f"{a}{row}"]) for i, a in enumerate(COLUMNS) if isinstance(got[f"{a}{row}"], (int, float))]
        far = [p for p in line if p[1] == trends.FAR]
        assert [p for p in line if p[1] != trends.FAR] == want and len(far) == (row == 29 and not want), (row, picks)
    n = len(truth["dots"])
    place = lambda k: 1 - (k + 0.5) / n
    for name, points in (("One game", truth["dots"]), ("Rolling average", truth["rolling"])):
        want = [(place(k), v) for k, v in enumerate(points) if v is not None]
        assert len(drawn[name]) == len(want) and all(equal(a, c) and equal(b, d) for (a, b), (c, d) in zip(drawn[name], want)), (name, picks)
    want = []
    for year in sorted(set(truth["years"])):             # a season's average goes from its first game to its last one
        if truth["steps"][year] is not None:
            want += [(1 - sum(y >= year for y in truth["years"]) / n, truth["steps"][year]), (1 - sum(y > year for y in truth["years"]) / n, truth["steps"][year])]
    steps = drawn["Average of the season"]
    assert len(steps) == len(want) and all(equal(a, c) and equal(b, d) for (a, b), (c, d) in zip(steps, want)), picks
    assert drawn["Your number"] == ([] if truth["limit"] is None else [(0, truth["limit"]), (1, truth["limit"])])
    return got


def test_every_statistic_of_players(world):
    names = {"QB": "Josh Allen", "RB": "Christian McCaffrey", "WR": "Davante Adams", "TE": "Travis Kelce", "K": "Harrison Butker", "DST": "BUF D/ST"}
    draw = random.Random(11)
    assert list(PLAYER) + ["Games played"] == [s.label for s in trends.PLAYER_STATS]
    for position, first in names.items():
        for s in trends.LISTS[trends.ORDER.index(position)]:
            see(world, "today", pick1=first, stat=s.label, stat2=draw.choice(list(PLAYER)), reference=draw.choice(["NFL average", "Position average"]), per=draw.choice(["Game", "Season"]), number=draw.choice([1, 20, 0.6]))


def test_every_statistic_of_teams(world):
    draw = random.Random(12)
    teams = [full(t) for t in NAMES]
    assert sorted(TEAM) == sorted(s.label for s in trends.TEAM_STATS)
    for stat in TEAM:
        for games in ("Regular season", "Playoffs"):
            see(world, "today", kind="Teams", stat=stat, stat2=draw.choice(TEAM), pick1=draw.choice(teams), pick2=draw.choice(teams), pick3=draw.choice([None, *teams]),
                reference=draw.choice(["NFL average", "NFL average", "Position average"]), games=games, per=draw.choice(["Game", "Season"]), rolling=draw.choice([3, 5, 10]))


def test_seventy_other_choices(world):
    """Retired, traded, rookies, everything at once; filters, seasons, playoffs."""
    truth, draw = world.truth["today"], random.Random(13)
    rookies = [n for n, g in truth.players.items() if min(p["season"] for p in g) == truth.season]
    gaps = [n for n, g in truth.players.items() if len(g) > 30 and len({p["season"] for p in g}) < max(p["season"] for p in g) - min(p["season"] for p in g) + 1]
    known = ["Tom Brady", "Antonio Brown", "Christian McCaffrey", "Josh Johnson (RB)", "LV D/ST", "Justin Tucker", *draw.sample(rookies, 8), *draw.sample(gaps, 8)]
    everyone = sorted(truth.players)
    for i in range(70):
        picks = {"stat": draw.choice(list(PLAYER)[:26]), "stat2": draw.choice([None, *PLAYER]), "pick1": known[i % len(known)], "pick2": draw.choice([None, *everyone]), "pick3": draw.choice([None, *known]),
                 "reference": draw.choice(["None", "NFL average", "Position average"]), "games": draw.choice(["Regular season", "Regular season", "Playoffs"]), "rolling": draw.choice([3, 5, 10]),
                 "number": draw.choice([None, 0.5, 20, 65.5]), "per": draw.choice(["Game", "Season"]), "where": draw.choice(["All", "All", "Home", "Away"]), "result": draw.choice(["All", "All", "Won", "Lost", None]),
                 "against": draw.choice(["All", "All", "All", full(draw.choice(list(NAMES)))])}
        if i % 3 == 0:
            picks["from"] = draw.choice([2017, 2021, 2026])
        if i % 4 == 0:
            picks["to"] = draw.choice([2017, 2020, 2025])
        see(world, "today", **picks)
    # A season missed in the middle is a gap in the line
    line = see(world, "today", pick1=gaps[0])
    row = [isinstance(line[f"{a}26"], (int, float)) for a in COLUMNS]
    assert False in row[row.index(True):10 - row[::-1].index(True)]


@pytest.mark.parametrize("when", WORLDS[1:])
def test_other_times_of_the_year(world, when):
    for more in ({}, {"games": "Playoffs"}, {"stat": "Yards per carry", "reference": "Position average", "where": "Home"}, {"pick1": "KC D/ST", "stat": "Yards allowed", "reference": "NFL average"}):
        see(world, when, **more)
        see(world, when, kind="Teams", **{"stat": "Points", "pick1": full("KC"), "pick2": full("BUF"), "pick3": full("CHI"), **{k: v for k, v in more.items() if k == "games"}})
        see(world, when, kind="Teams", stat="Total yards", stat2="Rushing yards", pick1=full("HOU"), pick2=full("PHI"), pick3=None, reference="NFL average")


def test_every_way_to_fill_the_yellow_cells(world):
    text = lambda **picks: see(world, "today", **picks)["B8"]
    assert text() == "" and text(kind="Teams") == "Not in the list of teams: Josh Allen, Patrick Mahomes, Lamar Jackson. Pick again. "
    assert text(kind="Teams", stat="Catches", pick1=full("KC"), pick2=None, pick3=None) == "Pick a statistic for teams. "
    assert text(pick1=None, pick2=None, pick3=None) == "Pick a name. " and text(pick1="*", pick2="KC*", pick3="?*").startswith("Not in the list of players: *, KC*, ?*. ")
    assert text(stat="*", stat2="~") == "Pick a statistic for players. Pick a second statistic for players. " and text(stat=None).startswith("Pick a statistic")
    assert text(**{"from": 1990, "to": 2050}) == "The season 1990 is not in the list. The season 2050 is not in the list. "
    assert text(**{"from": 2025, "to": 2019}) == "" and see(world, "today", **{"from": 2025, "to": 2019})["J25"] == 2025
    assert text(where="Moon", against="*", result="Draw") == "Pick from the list: Where, Against, Result. "
    assert text(kind="Teams", stat="Passing yards", stat2="Points", pick1=full("KC"), pick2=None, pick3=None, where="Home") == "The filters do not work for Passing yards of teams. "
    assert text(games="Playoffs", pick1="Caleb Williams", **{"from": 2024, "to": 2024}) == "No game fits."
    for rolling in (None, 4, "5", 0):
        for number in (None, "x", 0, 0.6, 27.29):
            see(world, "today", rolling=rolling, number=number, stat="Completed passes %")
    world.load("today", rules={"Rules_State": 3, "Rules_Line1": "Not applied yet", "Rules_Line2": "Click Data > Refresh All"})
    assert world.made.values()[TAB]["B8"] == "Not applied yet. Click Data > Refresh All"


def test_the_same_numbers_as_on_the_other_tabs(world):
    """Season averages of ``Player History``, and of the regular season on ``Team Matchup``."""
    truth, compared = world.truth["today"], 0
    for name, position, stats in (("Josh Allen", "QB", {"G": "Passing yards", "H": "Passing touchdowns", "I": "Interceptions thrown", "K": "Rushing yards"}), ("Derrick Henry", "RB", {"G": "Rushing yards", "H": "Carries", "K": "Receiving yards"}),
                                  ("Justin Jefferson", "WR", {"G": "Receiving yards", "H": "Catches"}), ("Harrison Butker", "K", {"G": "Field goals made", "I": "Extra points made"})):
        team = truth.players[name][0]["team"]
        old = world.present.values({(tab_names.HISTORY, "B4"): full(team), (tab_names.HISTORY, "C4"): position, (tab_names.HISTORY, "E4"): name})[tab_names.HISTORY]
        for letter, stat in {**stats, "E": "Fantasy points"}.items():
            new = see(world, "today", pick1=name, stat=stat, per="Season")
            by_year = {str(new[f"{a}25"]): new[f"{a}26"] for a in COLUMNS}
            for r in range(24, 35):
                if re.match(r"\d{4} · ", old[f"B{r}"] or ""):
                    assert equal(by_year[old[f"B{r}"][:4]], old[f"{letter}{r}"]), (name, stat, old[f"B{r}"])
                    compared += 1
    for a, h in (("KC", "BUF"), ("SF", "NO")):
        old = world.present.values({(tab_names.MATCHUP, "B4"): screens.ANY_TWO, (tab_names.MATCHUP, "C4"): full(a), (tab_names.MATCHUP, "E4"): full(h)})[tab_names.MATCHUP]
        for stat, columns in (("Points", "EF"), ("Points allowed", "GH")):
            new = see(world, "today", kind="Teams", stat=stat, pick1=full(a), pick2=full(h), pick3=None)
            assert equal(new["M26"], old[columns[0] + "18"]) and equal(new["M27"], old[columns[1] + "18"])
            compared += 2
    print(compared, "numbers compared")
    assert compared > 100


def test_few_games_and_whole_numbers(world):
    few = 0
    for picks in ({}, {"games": "Playoffs"}, {"games": "Playoffs", "per": "Season"}, {"kind": "Teams", "stat": "Wins", "pick1": full("KC"), "pick2": full("SF"), "pick3": full("NYJ"), "games": "Playoffs"}, {"where": "Home", "result": "Lost"}):
        values = world.all_values("today", **picks)
        tab, looks = values[TAB], world.looks(values, "nbt_total", "nbt_total2", "nbt_factor", "nbt_factor2", "nbt_whole", "nbt_whole2", "nbt_shown", "nbt_wrong")
        for a in COLUMNS:
            for k in range(3):
                n, value, on = tab[f"{a}{31 + k}"], tab[f"{a}{26 + k}"], looks.get(f"{a}{26 + k}", [])
                small = isinstance(n, int) and n < FEW
                assert any(grey(x) for x in on) == small == any(grey(x) for x in looks.get(f"{a}{31 + k}", []))
                assert (on and 'formatCode="0"' in on[0]) == ((picks.get("per") == "Season" and small) or picks.get("stat") == "Wins") or not on
                few += small and isinstance(value, (int, float))
    assert few > 15


def test_room_for_every_game(world):
    truth = world.truth["today"]
    most = max(max(map(len, truth.players.values())), max(sum(k[0] == t for k in truth.score) for t in NAMES))
    assert 150 < most < trends.ROOM - 40 and trends.SHOWN == SHOWN
    assert len({s.label for s in trends.PLAYER_STATS} & {s.label for s in trends.TEAM_STATS}) > 15
    assert sum(name.startswith("nbt_") for name in world.made.shop.names) > 50 and [len(p.charts) for p in world.made.pages.values()] == [2]
