// Reads the statistics file: one row per player game or D/ST game, newest first, no scoring. Connection only.
// Every problem stops the refresh with a message. Games_Scored checks the cells: only those that are used, so that no work is wasted.
let
    Base = "@BASE@",
    FileName = "player_games.csv.gz",
    // A new address every ten minutes: Power Query keeps earlier downloads, and an old copy must not come back. GitHub ignores the text.
    Asked = Text.Start(DateTimeZone.ToText(DateTimeZone.UtcNow(), "yyyyMMddHHmm", "en-US"), 11),
    File = Binary.Buffer(
        Web.Contents(Base, [RelativePath = "@FOLDER@player_games.csv.gz", Query = [at = Asked],
            Timeout = #duration(0, 0, 5, 0), ManualStatusHandling = {404}])
    ),
    Later = "Wait an hour, then click Data > Refresh All again. The old numbers stay until a refresh works.",
    Source =
        if Binary.Length(File) > 2 and Binary.ToList(Binary.Range(File, 0, 2)) = {31, 139} then
            Csv.Document(
                Binary.Decompress(File, Compression.GZip), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
            )
        else
            error Error.Record("NFL data", "The file " & FileName & " could not be read. " & Later),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    WholeColumns = {"season", "week", "data_season"},
    TextColumns = {"season_type", "player_id", "player", "position", "team", "opponent", "venue", "built_no"},
    // The number columns that the other queries name. Statistics that only a scoring rule uses are checked in Games_Scored.
    NamedColumns = {
        "passing_yards", "passing_tds", "passing_interceptions", "completions", "attempts", "rushing_yards", "rushing_tds",
        "carries", "receptions", "targets", "receiving_yards", "receiving_tds", "fumbles_lost_total", "fg_made", "fg_missed",
        "pat_made", "pat_missed", "dst_sacks", "dst_interceptions", "dst_fumble_recoveries", "dst_points_allowed",
        "dst_yards_allowed", "published_points"
    },
    Missing = List.Difference(WholeColumns & TextColumns & NamedColumns, Table.ColumnNames(Promoted)),
    Complete =
        if List.IsEmpty(Missing) then
            Promoted
        else
            error
                Error.Record(
                    "NFL data",
                    "The file " & FileName & " has no column """ & Missing{0}
                        & """. Wait ten minutes, then click Data > Refresh All again. If it stays, download the newest workbook."
                ),
    NumberColumns = List.Difference(Table.ColumnNames(Complete), WholeColumns & TextColumns),
    Typed = Table.TransformColumnTypes(
        Complete,
        List.Transform(WholeColumns, each {_, Int64.Type})
            & List.Transform(TextColumns, each {_, type text})
            & List.Transform(NumberColumns, each {_, type number}),
        "en-US"
    )
in
    Typed
