// One row per player and regular season: totals, average, best game, rank at the position. Newest season first, best player first.
let
    Totals = {
        "passing_yards", "passing_tds", "passing_interceptions", "completions", "attempts", "rushing_yards", "rushing_tds",
        "carries", "receptions", "targets", "receiving_yards", "receiving_tds", "fumbles_lost_total", "fg_made", "fg_missed",
        "pat_made", "pat_missed", "dst_sacks", "dst_interceptions", "dst_fumble_recoveries"
    },
    Regular = Table.SelectRows(Games_Scored, each [season_type] = "REG"),
    Games = Table.SelectColumns(
        Regular, {"season", "week", "player_id", "player", "position", "team", "fantasy_points", "rules_id"} & Totals
    ),
    Grouped = Table.Buffer(
        Table.Group(
            Games,
            {"season", "player_id"},
            {
                {"player", each List.First([player]), type text},
                {"position", each List.First([position]), type text},
                {"team", each Table.Max(_, "week")[team], type text},
                {"games", each Table.RowCount(_), Int64.Type},
                {"fantasy_points", each Number.Round(List.Sum([fantasy_points]), 2, RoundingMode.AwayFromZero), type number},
                {"best_game", each List.Max([fantasy_points]), type number},
                {"rules_id", each List.First([rules_id]), type text}
            }
                & List.Transform(Totals, (name) => {name, (rows) => List.Sum(Table.Column(rows, name)), type number})
        )
    ),
    Averaged = Table.AddColumn(
        Grouped,
        "fantasy_points_avg",
        each Number.Round(Number.Round([fantasy_points] / [games], 9), 4, RoundingMode.AwayFromZero),
        type number
    ),
    // Rank 1 = most fantasy points in the season at the position. Equal points share a rank.
    Ranked = Table.Group(
        Averaged,
        {"season", "position"},
        {
            {
                "players",
                (rows) =>
                    let
                        Best = List.Buffer(List.Sort(rows[fantasy_points], Order.Descending)),
                        Count = List.Count(Best)
                    in
                        Table.AddColumn(
                            Table.AddColumn(rows, "rank_at_position", each List.PositionOf(Best, [fantasy_points]) + 1, Int64.Type),
                            "players_at_position",
                            each Count,
                            Int64.Type
                        )
            }
        }
    ),
    // The same text as in About. If it differs there, this table is left over from an earlier refresh.
    Built = About_Raw{0}[built_utc],
    Together = Table.AddColumn(Table.Combine(Ranked[players]), "built_utc", each Built, type text),
    Shown = Table.SelectColumns(
        Together,
        {
            "season", "position", "rank_at_position", "players_at_position", "player_id", "player", "team", "games",
            "fantasy_points", "fantasy_points_avg", "best_game"
        }
            & Totals
            & {"rules_id", "built_utc"}
    ),
    Sorted = Table.Sort(
        Shown,
        {
            {"season", Order.Descending}, {"position", Order.Ascending}, {"rank_at_position", Order.Ascending},
            {"player_id", Order.Ascending}
        }
    )
in
    Sorted
