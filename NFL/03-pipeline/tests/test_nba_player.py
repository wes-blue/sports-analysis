"""Every number of ``Player Form`` agrees with ``nba_player_oracle``, which does not use the formulas, and with ``Player History``."""

from __future__ import annotations

import random
import re
from datetime import timedelta
from fractions import Fraction

import pytest

from nba_player_oracle import FEW, LABELS, LETTERS, Players
from nba_worlds import WORLDS, World, bad, good, grey
from nflpipe import tab_names
from nflpipe import one_screens as screens
from nflpipe.nba_tabs import player, shared
from screens_oracle import NAMES
from test_one_screens import equal, files, rules  # noqa: F401 (fixtures)

KINDS = {                                                # chosen for what is special about them
    "Tom Brady": "retired", "Antonio Brown": "retired, several teams", "Christian McCaffrey": "traded in a season", "Davante Adams": "traded", "Travis Kelce": "every season",
    "Harrison Butker": "kicker", "Justin Tucker": "kicker", "BUF D/ST": "D/ST", "LV D/ST": "a team that moved", "Josh Johnson (RB)": "one of two with this name", "josh allen": "small letters"}


@pytest.fixture(scope="module")
def world(files, rules):
    return World(files, rules, player.TAB, Players)


def test_players_of_every_kind(world):
    truth = world.truth["today"]
    latest = truth.season
    names = [n for n in truth.games if len(truth.games[n]) >= 30]
    draw = random.Random(7)
    rookies = [n for n, g in truth.games.items() if g[-1]["season"] == latest]
    picked = {p: [n for n in names if truth.games[n][0]["position"] == p] for p in LABELS}
    chosen = [*KINDS, *draw.sample(rookies, 5), *(x for p in LABELS for x in draw.sample(picked[p], 4))]
    assert len(chosen) == 40 and any(len(truth.games[n]) == 1 for n in rookies)
    for name in chosen:
        for kind in ("Regular season", "Playoffs"):
            seen = world.see("today", player=name, type=kind)
    seen = world.see("today", player="Christian McCaffrey")
    assert seen["B31"] == "2022  SF (2+ teams)" and "last team" not in seen["H4"]
    seen = world.see("today", player="Tom Brady")
    assert seen["H4"].startswith("Quarterback, last team TB Buccaneers.") and seen["H4"].endswith("No games in 2026.") and seen["B19"] == "Next opponent" and seen["H5"] == ""
    assert seen["B8"] == "2022 season, per game" and seen["C9"] == 18
    assert "New kickoff rule" in world.see("today", player="BUF D/ST")["B37"]


@pytest.mark.parametrize("when", WORLDS[1:])
def test_other_times_of_the_year(world, when):
    world.tables(when)
    truth = world.truth[when]
    names = ["Josh Allen", "Travis Kelce", "Harrison Butker", "SEA D/ST", "Tom Brady", *random.Random(8).sample(sorted(n for n, g in truth.games.items() if g[0]["season"] == truth.season), 5)]
    for name in names:
        world.see(when, player=name)
        world.see(when, player=name, type="Playoffs", stat="FPTS", number=10)
    seen = world.see(when, player="Josh Allen")
    assert bool(seen["B18"]) == when.startswith("week") and (not seen["B18"] or "use the 2025 season. This tab uses 2026 from week 1 on." in seen["B18"])
    if when == "week 1":
        assert seen["B6"] == "Few games in 2026: 1. The averages say little yet." and seen["C10"] == 5
    if when == "no coming games":
        assert seen["H5"] == "No coming game in this copy." and seen["B19"] == "Next opponent"
    if when == "odd games":                              # a game on a neutral field
        game = next(u for u in truth.upcoming if u["neutral"] == 1)
        assert " on a neutral field against " in world.see(when, player=f"{game['home']} D/ST")["H5"]


def test_every_way_to_fill_the_yellow_cells(world):
    for wrong in ("*", "?*", "~", "Nobody", "KC*", "<>", 7):
        seen = world.see("today", player=wrong)
        assert seen["B6"] == "This name is not in the list." and seen["C9"] == "" and seen["B43"] == ""
    assert world.see("today", player=None)["B6"] == "Pick a player."
    for name, position in (("Josh Allen", "QB"), ("Derrick Henry", "RB"), ("Justin Jefferson", "WR"), ("Travis Kelce", "TE"), ("Harrison Butker", "K"), ("KC D/ST", "DST")):
        for stat in filter(None, LABELS[position].split(",")):
            for number in (0, 1, 7.5, 60):
                world.see("today", player=name, stat=stat, number=number)
    assert world.see("today", player="Harrison Butker")["Q40"] == "Pick a statistic of kickers."
    assert world.see("today", stat="*")["Q40"] == "Pick a statistic of quarterbacks." and world.see("today", number=None)["Q40"] == "Type a number."


def test_the_date_of_the_game_and_the_scoring(world):
    truth, made = world.truth["today"], world.made
    game = truth.next_game("Josh Allen")
    for days, late in ((0, False), (1, True)):
        world.load("today", today=game["gameday"] + timedelta(days=days))
        assert ("The date has passed" in made.values()[tab_names.FORM]["H5"]) == late
    world.load("today", rules={"Rules_State": 3, "Rules_Line1": "Not applied yet", "Rules_Line2": "Click Data > Refresh All"})
    assert made.values()[tab_names.FORM]["B6"] == "Not applied yet. Click Data > Refresh All"


def test_the_same_numbers_as_on_players(world):
    """Seasons and games of 24 players: what both tabs show is the same."""
    truth, compared = world.truth["today"], 0
    draw = random.Random(9)
    listed = {}
    for name, games in truth.games.items():
        if games[0]["position"] != "DST" and sum(g["season_type"] == "REG" for g in games) > 20:
            listed.setdefault(games[0]["position"], []).append(name)
    same = {"Passing yards": "Pass yds", "Passing touchdowns": "Pass TD", "Interceptions": "INT", "Rushing yards": "Rush yds", "Rushing TDs": "Rush TD", "Rushing touchdowns": "Rush TD", "Fumbles lost": "Fum. lost",
            "Carries": "Carries", "Receiving yards": "Rec yds", "Receiving TDs": "Rec TD", "Receiving touchdowns": "Rec TD", "Catches": "Catches", "Field goals made": "FG made", "Field goals missed": "FG missed",
            "Extra points made": "XP made", "Extra points missed": "XP missed"}
    for position, names in listed.items():
        for name in draw.sample(names, 5 if position != "K" else 4):
            games = truth.games[name]
            if re.search(r" \(\w+\)$", name):
                continue
            season = games[0]["season"]
            if not any(g["season"] == season and g["season_type"] == "REG" for g in games):
                continue
            new = world.see("today", player=name)
            box = {(tab_names.HISTORY, "B4"): f"{games[0]['team']} {NAMES[games[0]['team']]}", (tab_names.HISTORY, "C4"): position, (tab_names.HISTORY, "E4"): name, (tab_names.HISTORY, "G4"): season}
            old = world.present.values(box)[tab_names.HISTORY]
            assert old["B24"].startswith(f"{season} · "), (name, old["B4"], old["B24"])
            columns = dict(zip(LABELS[position].split(","), LETTERS))
            heads = {a: same[old[f"{a}23"]] for a in "GHIKLM" if old[f"{a}23"]}
            by_year = {new[f"B{r}"][:4]: r for r in range(27, 37)}
            for r in range(24, 35):
                if not re.match(r"\d{4} · ", old[f"B{r}"] or ""):
                    continue
                here = by_year[old[f"B{r}"][:4]]
                assert new[f"B{here}"].split()[1] == old[f"B{r}"].split(" · ")[1] or "2+" in new[f"B{here}"]
                assert new[f"C{here}"] == old[f"C{r}"] and abs(new[f"{columns['FPTS']}{here}"] - old[f"D{r}"]) < 6e-5
                assert screens.rounded(new[f"{columns['FPTS']}{here}"], 1) == screens.rounded(old[f"D{r}"], 1)      # PlayerSeasons keeps four digits; what one sees is the same
                for a, label in heads.items():
                    assert equal(round(new[f"{columns[label]}{here}"] * new[f"C{here}"], 6), old[f"{a}{r}"]), (name, r, label)
                    compared += 1
                compared += 2
            for i in range(sum(g["season"] == season for g in games)):
                a, b = 43 + i, 39 + i
                if i >= 20:
                    break
                assert equal(new[f"{columns['FPTS']}{a}"], old[f"D{b}"]) and old[f"C{b}"].split()[-1] == new[f"B{a}"].split()[-1]
                for x, label in heads.items():
                    assert equal(new[f"{columns[label]}{a}"], old[f"{x}{b}"]), (name, a, label)
                    compared += 1
                compared += 1
    print(compared, "numbers compared")
    assert compared > 1500


def test_arrows_colors_and_few_games(world):
    seen_few = marked = ranked = 0
    for when, name in (("today", "Josh Allen"), ("today", "Harrison Butker"), ("today", "SEA D/ST"), ("today", "Justin Jefferson"), ("week 3", "Josh Allen"), ("week 1", "KC D/ST"), ("today", "Tom Brady")):
        world.see(when, player=name)
        values = world.all_values(when, player=name)
        tab, looks = values[tab_names.FORM], world.looks(values, "nby_og", "nby_games", "nby_gs", "nba_ranked")
        labels = LABELS[world.truth[when].games[name][0]["position"]].split(",")
        less = {a for a, x in zip(LETTERS, labels) if x in ("Fum. lost", "FG missed", "XP missed", "Pts allow.", "Yds allow.") or x == "INT" and "Attempts" in labels}
        for r in (*range(9, 16), 20, *range(27, 37)):
            small = isinstance(tab[f"C{r}"], int) and tab[f"C{r}"] < FEW
            for a in LETTERS:
                value, on = tab[f"{a}{r}"], looks.get(f"{a}{r}", [])
                few = small and isinstance(value, (int, float))
                assert any(grey(x) for x in on) == few, (name, r, a)
                seen_few += few
                base, sign = tab[f"{a}9"], 0
                if 10 <= r <= 15 and isinstance(value, (int, float)) and isinstance(base, (int, float)):
                    sign = 1 if value >= 1.1 * base and value > base else -1 if value <= 0.9 * base and value < base else 0
                if few:                                  # the first look counts: grey, with an arrow, never a color
                    assert ("▲" in on[0], "▼" in on[0]) == (sign > 0, sign < 0) and not good(on[0]) and not bad(on[0])
                elif sign:
                    assert ("▲" if sign > 0 else "▼") in on[0] and good(on[0]) == ((sign > 0) != (a in less)) and bad(on[0]) != good(on[0])
                    marked += 1
                else:
                    assert not on
        for a in LETTERS:
            rank, on = tab[f"{a}22"], looks.get(f"{a}22", [])
            want = [] if not isinstance(rank, int) or 5 < rank < 28 or len(world.truth[when].defense["ALL"]) < 32 else [good if (rank <= 5) != (a in less) else bad]
            assert len(on) == len(want) and all(f(x) for f, x in zip(want, on)), (name, a, rank)
            ranked += len(on)
        for r in range(43, 63):
            on = looks.get(f"C{r}", [])
            assert [good(x) for x in on] == {"W": [True], "L": [False]}.get(tab[f"C{r}"], [])
    assert seen_few > 50 and marked > 50 and ranked > 5


def test_equal_teams_have_equal_ranks(world):
    """Sums of two statistics: the rank by the totals of all 32 defenses, as fractions."""
    truth, ties = world.truth["today"], 0
    of = lambda row, column: round(row[column] * row["games"])
    for name in [n for p in ("QB", "RB", "WR") for n in [n for n, g in truth.games.items() if g[0]["position"] == p and truth.next_game(n)][:20]]:
        position = truth.games[name][0]["position"]
        seen, game, team = world.see("today", player=name), truth.next_game(name), truth.games[name][0]["team"]
        foe = game["home"] if game["away"] == team else game["away"]
        for label, one, two in (("Total TD", "rushing_tds", "passing_tds" if position == "QB" else "receiving_tds"), ("Total yds", "rushing_yards", "passing_yards" if position == "QB" else "receiving_yards")):
            per = {t: Fraction(of(r, one) + of(r, two), r["games"]) for t, r in truth.defense[position].items()}
            assert seen[LETTERS[LABELS[position].split(",").index(label)] + "22"] == 1 + sum(v > per[foe] for v in per.values()), (name, label)
            ties += sum(v == per[foe] for v in per.values()) > 1
    assert ties > 5


def test_room_for_every_player(world):
    """The hidden sheet keeps 22 games ready, and nobody has played more in a season."""
    games = world.truth["today"].games
    most = max(sum(g["season"] == s for g in rows) for rows in games.values() for s in {g["season"] for g in rows})
    assert player.SHOWN < most < player.KEEP and player.TAB.prefix == "nby"
    assert shared.FEW == FEW and set(player.COLUMNS) == set(LABELS)
