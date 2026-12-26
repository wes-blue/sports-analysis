// Points each defense allowed per game to each position, by season (regular season).
let
    Regular = Table.SelectRows(PlayerGames, each [season_type] = "REG"),
    Grouped = Table.Group(
        Regular,
        {"season", "opponent", "position"},
        {
            {"games", each List.Count(List.Distinct([week])), Int64.Type},
            {"points_total", each List.Sum([points]), type number}
        }
    ),
    Averaged = Table.AddColumn(
        Grouped, "points_allowed_avg", each Number.Round([points_total] / [games], 2, RoundingMode.AwayFromZero), type number
    ),
    Shown = Table.SelectColumns(Averaged, {"season", "opponent", "position", "games", "points_allowed_avg"}),
    Sorted = Table.Sort(Shown, {{"season", Order.Descending}, {"position", Order.Ascending}, {"points_allowed_avg", Order.Descending}})
in
    Sorted
