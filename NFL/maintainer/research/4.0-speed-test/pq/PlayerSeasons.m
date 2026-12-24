// Season totals and averages per player, from the scored games.
let
    Grouped = Table.Group(
        PlayerGames,
        {"season", "season_type", "player_id", "position"},
        {
            {"player", each List.First([player]), type text},
            {"team", each List.First([team]), type text},
            {"games", each Table.RowCount(_), Int64.Type},
            {"points_total", each Number.Round(List.Sum([points]), 2, RoundingMode.AwayFromZero), type number},
            {"points_avg", each Number.Round(List.Average([points]), 2, RoundingMode.AwayFromZero), type number}
        }
    ),
    Ordered = Table.SelectColumns(
        Grouped,
        {"season", "season_type", "player", "position", "team", "games", "points_total", "points_avg", "player_id"}
    ),
    Sorted = Table.Sort(Ordered, {{"season", Order.Descending}, {"points_total", Order.Descending}})
in
    Sorted
