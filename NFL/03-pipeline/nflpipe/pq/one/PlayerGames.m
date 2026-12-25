// One row per player game or D/ST game since 2017. A player's games stand together, newest first, and games_ago counts them
// from 1 (the latest), so a formula finds the first row of a player once and reads on from there.
let
    Wanted = {
        "season", "week", "season_type", "player_id", "player", "position", "team", "opponent", "venue", "fantasy_points",
        "published_points", "passing_yards", "passing_tds", "passing_interceptions", "completions", "attempts", "rushing_yards",
        "rushing_tds", "carries", "receptions", "targets", "receiving_yards", "receiving_tds", "fumbles_lost_total", "fg_made",
        "fg_missed", "pat_made", "pat_missed", "dst_sacks", "dst_interceptions", "dst_fumble_recoveries", "dst_points_allowed",
        "dst_yards_allowed", "rules_id"
    },
    Games = Table.SelectColumns(Games_Scored, Wanted),
    // Buffered, so that counting the games below does not score everything a second time.
    Sorted = Table.Buffer(
        Table.Sort(Games, {{"player_id", Order.Ascending}, {"season", Order.Descending}, {"week", Order.Descending}})
    ),
    Counts = Table.Group(Sorted, {"player_id"}, {{"games", each Table.RowCount(_), Int64.Type}}, GroupKind.Local)[games],
    Ago = List.Buffer(List.Combine(List.Transform(Counts, each {1 .. _}))),
    Numbered = Table.AddIndexColumn(Sorted, "row", 0, 1),
    WithAgo = Table.AddColumn(Numbered, "games_ago", each Ago{[row]}, Int64.Type),
    // The same text as in About. If it differs there, this table is left over from an earlier refresh.
    Built = About_Raw{0}[built_utc],
    Stamped = Table.AddColumn(WithAgo, "built_utc", each Built, type text),
    Shown = Table.SelectColumns(Stamped, Wanted & {"games_ago", "built_utc"})
in
    Shown
