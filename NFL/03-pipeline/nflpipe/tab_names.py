"""The names of all tabs of the one workbook, in one place: change a name here, and every formula, link, chart and text follows.

A name has at most 24 characters, because its hidden sheet adds " calc" and Excel allows 31; none of ``'[]:*?/\\``.
"""

from __future__ import annotations

from typing import NamedTuple

HOME = "Home"
MATCHUP, STRENGTHS, BETS = "Team Matchup", "Team Strengths", "Game Bets"
PROPS_ONE, PROPS_LIST, PROPS_TEAM, MILESTONES = "Props 1 Player", "Props 12 Players", "Props Team", "Player Milestones"
HISTORY, FORM, TRENDS = "Player History", "Player Form", "Trend Charts"
FANTASY, DRAFT, DRAFT_BOARD, SCORING = "My Fantasy Team", "Draft Day", "Draft Board", "My Scoring"
GLOSSARY, CHECKS = "Glossary", "Checks"
LISTS, PLAYER_LISTS = "Lists", "Player Lists"            # hidden, for several tabs; a tab of nba_tabs/ also has "<name> calc"


class Group(NamedTuple):
    name: str
    color: str                                           # of its tabs and of its heading on Home
    tabs: tuple[str, ...]


GROUPS = (Group("Teams", "FF2F5D9B", (MATCHUP, STRENGTHS, BETS)), Group("Props", "FFB8500B", (PROPS_ONE, PROPS_LIST, PROPS_TEAM, MILESTONES)), Group("Players", "FF2E7D32", (HISTORY, FORM, TRENDS)),
          Group("Fantasy", "FF6B3FA0", (FANTASY, DRAFT, DRAFT_BOARD, SCORING)), Group("Help", "FF5F6368", (GLOSSARY, CHECKS)))
HOME_COLOR, DATA_COLOR = "FF1F3864", "FFD0D0D0"
ORDER = (HOME, *(t for g in GROUPS for t in g.tabs))     # from left to right; the tabs with the tables follow
NAVIGATION = tuple(t for t in ORDER if t not in (GLOSSARY, CHECKS, DRAFT, DRAFT_BOARD))     # the links in row 1, one in a cell; there is no room for the draft, which comes once a year

# What each tab answers: the question on Home, and a few words below its title (they fit the width of column B)
QUESTIONS = {
    HOME: ("Which tab answers my question?", "Find the tab you want"),
    MATCHUP: ("Two teams: who scores more, who has it easy, and what happened when they met?", "Who scores more? Past meetings"),
    STRENGTHS: ("Two teams, edge by edge: in which statistics is each of them better?", "Where is each team better?"),
    BETS: ("How often did these teams beat the spread, or go over the over/under?", "Against the spread and over/under"),
    PROPS_ONE: ("One player in depth: how often did he go over his line?", "One player's line in depth"),
    PROPS_LIST: ("Up to 12 players at once: who reaches his line, and who does not?", "Up to 12 lines at once"),
    PROPS_TEAM: ("Pick a team: what do its main players usually reach, and against whom do they play?", "A team's main players at once"),
    MILESTONES: ("How often does each player of a game reach numbers such as 80+ yards?", "Numbers to reach, by player"),
    HISTORY: ("How did a player do, by season and by week?", "One player by season and week"),
    FORM: ("How is a player doing now, and what does his next opponent allow?", "Recent form and next opponent"),
    TRENDS: ("Who is getting better? Up to three players or teams in one chart.", "Three players or teams over time"),
    FANTASY: ("Which lineup slots stay empty, whom to drop, whom to add?", "Empty slots, drops and adds"),
    DRAFT: ("The draft is on: whom do I take now, and what does waiting cost?", "Whom to take in the draft"),
    DRAFT_BOARD: ("Who is left in the draft, and which position comes first?", "Best players left in the draft"),
    SCORING: ("How are the fantasy points counted? Can I use my own rules?", "How fantasy points are counted"),
    GLOSSARY: ("What does this word mean?", "What the words mean"),
    CHECKS: ("Is the data complete and up to date?", "Is the data complete?"),
}


def color(tab: str) -> str:
    return next((g.color for g in GROUPS if tab in g.tabs), HOME_COLOR if tab == HOME else DATA_COLOR)


def mates(tab: str) -> list[str]:
    """The other tabs of its group."""
    return [t for g in GROUPS if tab in g.tabs for t in g.tabs if t != tab]


def at(tab: str) -> str:
    """The tab in front of a cell in a formula."""
    return f"'{tab}'!"
