"""The past meetings on the Matchup sheet and the data status on Start, each against a separate calculation."""

import random
import shutil
from collections import Counter
from datetime import date, timedelta

import pytest

import fill
import marks
from cases import ABBR, GREEN, RED, SEASONS, T, TEAM_IDS, same
from nbaworkbook.sheets import data

TEAMS = {i: n for n, i in TEAM_IDS.items()}
MID = 8
AWAY_BAR, HOME_BAR = "2F5D9B", "B45309"
KINDS = {"REG": None, "POST": "Playoffs", "PLAYIN": "Play-in", "CUP": "NBA Cup final"}


def pair(*kinds) -> tuple[str, str]:
    """The two teams that met most often in games of these kinds."""
    return Counter((g["team_id"], g["opponent_id"]) for g in T["TeamGames"] if not kinds or g["season_type"] in kinds).most_common(1)[0][0]


def games_of(teams, keep: int = 99) -> list[dict]:
    """A part of TeamGames, to be quick: some games, and all of these two teams, but only the `keep` oldest of them against each other."""
    ids = sorted({int(g["game_id"]) for g in T["TeamGames"] if (g["team_id"], g["opponent_id"]) == teams})
    return [g for i, g in enumerate(T["TeamGames"]) if (int(g["game_id"]) in ids[:keep] if {g["team_id"], g["opponent_id"]} == set(teams)
                                                        else i % 20 == 0 or g["team_id"] in teams)]


POST, CUP, PLAYIN = pair("POST"), pair("CUP"), pair("PLAYIN")
# Teams of your own, TeamGames, and whether a person sorted it in another way
CASES = {
    "the next game": (None, T["TeamGames"], False), "the next game, sorted": (None, T["TeamGames"], True),
    "playoffs": (POST, games_of(POST), True), "playoffs, the other way round": (POST[::-1], games_of(POST), False),
    "Cup final": (CUP, games_of(CUP), True), "play-in": (PLAYIN, games_of(PLAYIN), False),
    "four meetings": (CUP, games_of(CUP, 4), True), "one meeting": (POST, games_of(POST, 1), False), "no meeting": (POST, games_of(POST, 0), False),
    "the same team twice": ((POST[0], POST[0]), T["TeamGames"], True),
}


@pytest.fixture(scope="module")
def books(tmp_path_factory):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    folder, paths = tmp_path_factory.mktemp("meetings"), []
    with pytest.MonkeyPatch.context() as off:           # the marks of the data sheets, which only cost time here
        off.setattr(data, "BLOCKS", {})
        off.setattr(data, "LEAGUE_ROWS", ())
        fill.write(folder / "empty.xlsx", {})
        rules = marks.rules(folder / "empty.xlsx", ("Matchup",))
        for i, (teams, games, mixed) in enumerate(CASES.values()):
            rows = {t: T[t] for t in ("Teams", "Seasons", "Status", "UpcomingGames")} | {"TeamGames": random.Random(4).sample(games, len(games)) if mixed else games}
            picks = {"AwayPick": TEAMS[teams[0]], "HomePick": TEAMS[teams[1]]} if teams else {}
            fill.write(folder / f"{i}.xlsx", rows, picks, (marks.sheet(rules),))
            paths.append(folder / f"{i}.xlsx")
    fill.calculate(paths[0], folder, *paths[1:])
    found = {}
    for name, path in zip(CASES, paths):
        book = fill.read_analysis(folder / "calculated" / path.name)
        found[name] = book["Matchup"], marks.shown(book, rules)
    return found


@pytest.mark.parametrize("name", CASES)
def test_past_meetings(books, name):
    (ws, looks), (teams, games, _) = books[name], CASES[name]
    if not teams or teams[0] == teams[1]:
        if not T["UpcomingGames"]:
            pytest.skip("no upcoming games in the published data")
        teams = T["UpcomingGames"][0]["away_team_id"], T["UpcomingGames"][0]["home_team_id"]
    away, home = teams
    met = sorted((g for g in games if (g["team_id"], g["opponent_id"]) == teams), key=lambda g: (g["game_date"], int(g["game_id"])), reverse=True)
    top = next(r for r in range(1, 99) if str(ws.cell(r, 2).value).startswith("Past meetings"))
    assert ws.cell(top, 2).value == f"Past meetings since {SEASONS[min(g['season'] for g in games)]}"
    assert (ws.cell(top + 1, 2).value, ws.cell(top + 1, 9).value) == (TEAMS[away], TEAMS[home])

    def wins(keep=lambda g: True):
        found = [g["team_score"] > g["opponent_score"] for g in met if keep(g)]
        return (sum(found), len(found) - sum(found)) if met else (None, None)
    record = [("Wins, all games", wins()), ("Wins, regular season", wins(lambda g: g["season_type"] == "REG")),
              ("Wins, playoffs and play-in", wins(lambda g: g["season_type"] in ("POST", "PLAYIN"))),
              (f"Wins at {ABBR[away]}", wins(lambda g: g["home_away"] == "HOME")), (f"Wins at {ABBR[home]}", wins(lambda g: g["home_away"] == "AWAY")),
              ("Points per game", tuple(sum(g[c] for g in met) / len(met) for c in ("team_score", "opponent_score")) if met else (None, None))]
    assert ws.cell(top + 2, MID).value == "Record"
    for r, (label, (own, other)) in enumerate(record, start=top + 3):
        assert ws.cell(r, MID).value == label
        same(ws.cell(r, 7), own, label)
        same(ws.cell(r, 9), other, label)

    first = top + 10
    assert ws.cell(first - 1, MID).value == "Last 10 meetings, newest first"
    for i in range(10):
        r = first + i
        cells = [ws.cell(r, c).value or None for c in range(2, 15)]
        fills = [looks.get(("Matchup", ws.cell(r, c).coordinate), {}).get("fill") for c in range(2, 15)]
        if i >= len(met):
            assert cells == [None] * 6 + ["No past meetings" if i == 0 else None] + [None] * 6 and fills == [None] * 13
            continue
        g = met[i]
        margin, day = g["team_score"] - g["opponent_score"], g["game_date"]
        place = {"HOME": f"at {ABBR[away]}", "AWAY": f"at {ABBR[home]}", "NEUTRAL": "neutral site"}[g["home_away"]]
        assert cells == [None] * 4 + [f"◄ {margin}" if margin > 0 else None, g["team_score"], f"{day:%a, %b} {day.day}, {day.year}   {place}", g["opponent_score"],
                                      f"{-margin} ►" if margin < 0 else None, None, KINDS[g["season_type"]], None, None], (name, i)
        assert fills == [None] * 4 + [AWAY_BAR if margin > 0 else None] + [None] * 3 + [HOME_BAR if margin < 0 else None] + [None] * 4
    assert ws.cell(first + 10, 2).value.endswith("Past meetings say little about the next game.")
    assert "Orlando" in ws.cell(first + 11, 2).value
    assert ws.cell(first + 13, 2).value == "Detail: every team number"


def test_the_cases_have_what_they_are_for():
    games = {teams: [g for g in T["TeamGames"] if (g["team_id"], g["opponent_id"]) == teams] for teams in (POST, CUP, PLAYIN)}
    assert sum(g["season_type"] == "POST" for g in games[POST]) > 10
    assert any(g["home_away"] == "NEUTRAL" for g in games[CUP]) and any(g["season_type"] == "PLAYIN" for g in games[PLAYIN])


TODAY = date.today()
UP, LATE = "Up to date: every game before today is in.", "▲ {} missing. Click Data > Refresh All."
WAIT = "Yesterday's games are not in yet ({}). They usually arrive during the day. Then click Data > Refresh All."
OVER = "No games after {} are known. Click Data > Refresh All to look for new ones."
# Days from today: the last day with data; games on day -> how many of them are over, and how many are not in the data
STATUS = {
    "all in": (-1, {-2: (3, 0), -1: (5, 0), 0: (0, 4), 1: (0, 9)}, UP),
    "yesterday is not in": (-2, {-2: (3, 0), -1: (0, 5), 0: (0, 4)}, WAIT.format(5)),
    "one game is missing": (-3, {-3: (3, 0), -2: (0, 1), -1: (0, 5), 0: (0, 4)}, LATE.format("1 finished game is")),
    "many are missing": (-9, {-9: (3, 0), -8: (0, 6), -2: (0, 8), -1: (0, 5), 1: (0, 5)}, LATE.format("14 finished games are")),
    "only a part of yesterday": (-1, {-2: (4, 0), -1: (3, 2)}, WAIT.format(2)),
    "only a part of an earlier day": (-2, {-2: (3, 2), 0: (0, 1)}, LATE.format("2 finished games are")),
    "a break of a week": (-6, {-7: (2, 0), -6: (2, 0), 1: (0, 5)}, UP),
    "an old game without a result": (-1, {-20: (4, 1), -1: (3, 0)}, UP),
    "after the season": (-60, {-61: (1, 0), -60: (1, 0)}, OVER.format(f"{TODAY - timedelta(60):%b} {(TODAY - timedelta(60)).day}")),
    "three days without a game": (-3, {-4: (1, 0), -3: (1, 0)}, UP),
    "four days without a game": (-4, {-4: (1, 0)}, OVER.format(f"{TODAY - timedelta(4):%b} {(TODAY - timedelta(4)).day}")),
    "before the next season": (-100, {20: (0, 3), 21: (0, 9)}, UP),
    "the next season began yesterday": (-120, {-1: (0, 2), 0: (0, 9)}, WAIT.format(2)),
    "no schedule": (-1, {}, None),
    "before the first refresh": (None, {}, None),
}


@pytest.fixture(scope="module")
def starts(tmp_path_factory):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    folder, paths = tmp_path_factory.mktemp("status"), []
    fill.write(folder / "empty.xlsx", {})
    rules = marks.rules(folder / "empty.xlsx", ("Start",))
    for i, (through, days, _) in enumerate(STATUS.values()):
        schedule = [{"game_date": TODAY + timedelta(day), "final": int(k < over)} for day, (over, left) in days.items() for k in range(over + left)]
        rows = {"Schedule": random.Random(2).sample(schedule, len(schedule)), "Status": [{"data_through": TODAY + timedelta(through)}] if through else []}
        fill.write(folder / f"{i}.xlsx", rows, more=(marks.sheet(rules),))
        paths.append(folder / f"{i}.xlsx")
    fill.calculate(paths[0], folder, *paths[1:])
    books = {name: fill.read_analysis(folder / "calculated" / path.name) for name, path in zip(STATUS, paths)}
    return {name: (book["Start"], marks.shown(book, rules)) for name, book in books.items()}


@pytest.mark.parametrize("name", STATUS)
def test_data_status(starts, name):
    (ws, looks), wanted = starts[name], STATUS[name][2]
    assert ws["B6"].value == "Data status" and (ws["C6"].value or None) == wanted
    color = GREEN if wanted == UP else RED if wanted and wanted.startswith("▲") else None
    assert [looks.get(("Start", cell), {}).get("fill") for cell in ("C6", "D6")] == [color] * 2
