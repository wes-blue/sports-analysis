// The games still to be played: no score in the schedule, and a date after the last game in the statistics. week_no 1 = next week.
let
    LastDay = About_Raw{0}[last_gameday],
    // The same text as in About. If it differs there, this table is left over from an earlier refresh.
    Built = About_Raw{0}[built_utc],
    Open = Table.SelectRows(
        Schedule_Raw, each ([away_score] = null or [home_score] = null) and ([gameday] = null or [gameday] > LastDay)
    ),
    Weeks = List.Buffer(List.Sort(List.Distinct(List.Transform(Table.ToRecords(Open), each [season] * 100 + [week])))),
    WeekNo = Table.AddColumn(Open, "week_no", each List.PositionOf(Weeks, [season] * 100 + [week]) + 1, Int64.Type),
    Day = (d as nullable date) as text => if d = null then "date not set" else Date.ToText(d, "ddd MMM d", "en-US"),
    Clock = (t as nullable text) as text =>
        if t = null then
            ""
        else
            let
                Hour = Number.FromText(Text.BeforeDelimiter(t, ":"), "en-US"),
                Hour12 = Number.Mod(Hour + 11, 12) + 1
            in
                ", " & Text.From(Hour12) & ":" & Text.AfterDelimiter(t, ":") & (if Hour < 12 then " am" else " pm"),
    WithGame = Table.AddColumn(
        WeekNo,
        "game",
        each (if [neutral] = 1 then [away] & " v " & [home] & " (neutral)" else [away] & " at " & [home]) & " #(00B7) " & Day([gameday]),
        type text
    ),
    WithKickoff = Table.AddColumn(WithGame, "kickoff", each Day([gameday]) & Clock([gametime]), type text),
    Stamped = Table.AddColumn(WithKickoff, "built_utc", each Built, type text),
    Sorted = Table.Sort(
        Stamped,
        {
            {"week_no", Order.Ascending}, {"gameday", Order.Ascending}, {"gametime", Order.Ascending}, {"away", Order.Ascending}
        }
    ),
    Shown = Table.SelectColumns(
        Sorted,
        {
            "week_no", "game", "kickoff", "season", "week", "season_type", "game_type", "gameday", "gametime", "away", "home",
            "neutral", "away_spread", "home_spread", "total_line", "away_rest", "home_rest", "roof", "built_utc"
        }
    )
in
    Shown
