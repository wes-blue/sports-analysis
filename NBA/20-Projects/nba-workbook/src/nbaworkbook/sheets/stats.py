"""The statistics the sheets show, and where each one is in the tables."""

from __future__ import annotations

# label, key in the tables. "" is the chosen fantasy scoring.
PLAYER_STATS = [
    ("MIN", "min_pg"), ("PTS", "pts_pg"), ("REB", "reb_pg"), ("AST", "ast_pg"), ("3PM", "fg3m_pg"),
    ("P+R+A", "pra_pg"), ("P+R", "pr_pg"), ("P+A", "pa_pg"), ("R+A", "ra_pg"), ("STL", "stl_pg"), ("BLK", "blk_pg"),
    ("S+B", "sb_pg"), ("TOV", "tov_pg"), ("FG%", "fg_pct"), ("3P%", "fg3_pct"), ("FT%", "ft_pct"),
    ("TS%", "ts_pct"), ("EFF", "eff_pg"), ("FPTS", ""),
]
PLAYER_TRENDS = [
    ("Points", "pts_pg"), ("Rebounds", "reb_pg"), ("Assists", "ast_pg"), ("Three-pointers made", "fg3m_pg"),
    ("Points + rebounds + assists", "pra_pg"), ("Points + rebounds", "pr_pg"), ("Points + assists", "pa_pg"),
    ("Rebounds + assists", "ra_pg"), ("Steals", "stl_pg"), ("Blocks", "blk_pg"), ("Steals + blocks", "sb_pg"),
    ("Turnovers", "tov_pg"), ("Fantasy points", ""), ("Efficiency", "eff_pg"), ("Minutes", "min_pg"), ("Games played", "games"),
    ("Field goals attempted", "fga_pg"), ("Three-pointers attempted", "fg3a_pg"), ("Free throws attempted", "fta_pg"),
    ("Field goal %", "fg_pct"), ("Three-point %", "fg3_pct"), ("Free throw %", "ft_pct"),
    ("Effective field goal %", "efg_pct"), ("True shooting %", "ts_pct"), ("Plus/minus", "plus_minus_pg"),
    ("Double-doubles", "dd"), ("Triple-doubles", "td"),
]
# label, key, which end ranks first (1 = highest, -1 = lowest), coloured (pace and volume are neither good nor bad)
TEAM_STATS = [
    ("Points scored", "pts_pg", 1, 1), ("Points allowed", "opp_pts_pg", -1, 1), ("Margin", "margin_pg", 1, 1),
    ("Pace", "pace", 1, 0), ("Offensive rating", "off_rtg", 1, 1), ("Defensive rating", "def_rtg", -1, 1),
    ("Net rating", "net_rtg", 1, 1), ("Effective field goal %", "efg_pct", 1, 1),
    ("Effective field goal % allowed", "opp_efg_pct", -1, 1), ("Three-pointers made", "fg3m_pg", 1, 1),
    ("Three-pointers attempted", "fg3a_pg", 1, 0), ("Three-pointers allowed", "opp_fg3m_pg", -1, 1),
    ("Rebounds", "reb_pg", 1, 1), ("Rebounds allowed", "opp_reb_pg", -1, 1),
    ("Offensive rebound %", "oreb_rate", 1, 1), ("Assists", "ast_pg", 1, 1), ("Assists allowed", "opp_ast_pg", -1, 1),
    ("Turnover %", "tov_rate", -1, 1), ("Turnover % forced", "opp_tov_rate", 1, 1), ("Steals", "stl_pg", 1, 1),
    ("Blocks", "blk_pg", 1, 1), ("Free throws per shot", "ft_rate", 1, 1),
    ("Points in the paint", "paint_pts_pg", 1, 1), ("Points in the paint allowed", "opp_paint_pts_pg", -1, 1),
    ("Fast-break points", "fastbreak_pts_pg", 1, 1), ("Fast-break points allowed", "opp_fastbreak_pts_pg", -1, 1),
    ("Points off turnovers", "pts_off_tov_pg", 1, 1),
]
# The names both lists share come first and are the same, so switching between players and teams keeps the statistic
TEAM_TRENDS = [
    ("Points", "pts_pg"), ("Rebounds", "reb_pg"), ("Assists", "ast_pg"), ("Three-pointers made", "fg3m_pg"),
    ("Steals", "stl_pg"), ("Blocks", "blk_pg"), ("Turnovers", "tov_pg"), ("Three-pointers attempted", "fg3a_pg"),
    ("Free throws attempted", "fta_pg"), ("Field goal %", "fg_pct"), ("Three-point %", "fg3_pct"),
    ("Free throw %", "ft_pct"), ("Effective field goal %", "efg_pct"), ("True shooting %", "ts_pct"),
    ("Wins", "wins"), ("Losses", "losses"), ("Points allowed", "opp_pts_pg"), ("Margin", "margin_pg"),
    ("Pace", "pace"), ("Offensive rating", "off_rtg"), ("Defensive rating", "def_rtg"), ("Net rating", "net_rtg"),
    ("Effective field goal % allowed", "opp_efg_pct"), ("Three-pointers allowed", "opp_fg3m_pg"),
    ("Offensive rebound %", "oreb_rate"), ("Turnover %", "tov_rate"), ("Turnover % forced", "opp_tov_rate"),
    ("Points in the paint", "paint_pts_pg"), ("Fast-break points", "fastbreak_pts_pg"),
    ("Points off turnovers", "pts_off_tov_pg"),
]
DEFENSE_STATS = [
    ("PTS", "pts_pg"), ("REB", "reb_pg"), ("AST", "ast_pg"), ("3PM", "fg3m_pg"), ("P+R+A", "pra_pg"),
    ("STL", "stl_pg"), ("BLK", "blk_pg"), ("TOV", "tov_pg"), ("FG%", "fg_pct"), ("3P%", "fg3_pct"), ("FPTS", ""),
]
LESS_IS_BETTER = "tov_pg"       # a rise is marked red, a fall green
SPLITS = [
    ("SEASON", "Season, all games"), ("LAST20", "Last 20"), ("LAST10", "Last 10"), ("LAST5", "Last 5"),
    ("HOME", "Home"), ("AWAY", "Away"), ("REST0", "Back-to-back"), ("REST1", "1 day of rest"),
    ("REST2PLUS", "2+ days of rest"),
]
MONTHS = [(10, "October"), (11, "November"), (12, "December"), (1, "January"), (2, "February"), (3, "March"),
          (4, "April"), (5, "May"), (6, "June"), (7, "July"), (8, "August"), (9, "September")]
SEASONS = 10


def is_share(key: str) -> bool:
    return key.endswith(("_pct", "_rate"))



def latest_position(player_id: str) -> str:
    """Formula: the player's position in the latest regular season played, whatever the order of the table."""
    mine = f'(PlayerSeasons[player_id]={player_id})*(PlayerSeasons[season_type]="REG")*(PlayerSeasons[is_total]=1)'
    return (f"IFERROR(INDEX(PlayerSeasons[position],MATCH(1,INDEX({mine}*(PlayerSeasons[season]"
            f'=SUMPRODUCT(MAX({mine}*PlayerSeasons[season]))),0),0))&"","")')
