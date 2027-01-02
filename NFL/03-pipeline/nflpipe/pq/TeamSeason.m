// TeamSeason: regular-season averages and ranks per team and season, with a LEAGUE row for each season.
// No scoring happens here: the points are already in the file. This query only downloads, reads and types.
let
    Source = Csv.Document(
        Web.Contents(
            "https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/matchup/team_season.csv",
            [Timeout = #duration(0, 0, 10, 0)]
        ),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    AllColumns = Table.ColumnNames(Promoted),
    WholeColumns = List.Intersect({AllColumns, {"season", "games", "ff_qb_rank", "ffa_qb_rank", "ff_rb_rank", "ffa_rb_rank", "ff_wr_rank", "ffa_wr_rank", "ff_te_rank", "ffa_te_rank", "ff_k_rank", "ffa_k_rank", "ff_dst_rank", "ffa_dst_rank", "ff_off_rank", "ffa_off_rank", "ff_total_rank", "ffa_total_rank"}}),
    TextColumns = List.Intersect({AllColumns, {"team"}}),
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
