// TopPlayersVsOpp: the top 5 scorers for each team, opponent and position over all their meetings.
// No scoring happens here: the points are already in the file. This query only downloads, reads and types.
let
    Source = Csv.Document(
        Web.Contents(
            "https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/matchup/top_players_vs_opp.csv",
            [Timeout = #duration(0, 0, 10, 0)]
        ),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    AllColumns = Table.ColumnNames(Promoted),
    WholeColumns = List.Intersect({AllColumns, {"rank", "games"}}),
    TextColumns = List.Intersect({AllColumns, {"team", "opponent", "position_group", "player_id", "player_display_name", "key"}}),
    NumberColumns = List.Difference(AllColumns, WholeColumns & TextColumns),
    BlankToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, AllColumns),
    Typed = Table.TransformColumnTypes(
        BlankToNull,
        List.Transform(WholeColumns, each {_, Int64.Type})
            & List.Transform(TextColumns, each {_, type text})
            & List.Transform(NumberColumns, each {_, type number}),
        "en-US"
    )
in
    Typed
