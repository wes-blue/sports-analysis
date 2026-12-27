// Reads the schedule: one row per game since 2017, coming games included. Connection only.
// A score, spread or total that is not known yet is blank in the file and stays blank here.
let
    Base = "@BASE@",
    FileName = "games.csv",
    // A new address every ten minutes: Power Query keeps earlier downloads, and an old copy must not come back. GitHub ignores the text.
    Asked = Text.Start(DateTimeZone.ToText(DateTimeZone.UtcNow(), "yyyyMMddHHmm", "en-US"), 11),
    File = Binary.Buffer(
        Web.Contents(Base, [RelativePath = "@FOLDER@games.csv", Query = [at = Asked],
            Timeout = #duration(0, 0, 5, 0), ManualStatusHandling = {404}])
    ),
    Later = "Wait an hour, then click Data > Refresh All again. The old numbers stay until a refresh works.",
    Source = Csv.Document(File, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    TextColumns = {"season_type", "game_type", "gametime", "away", "home", "roof", "built_no"},
    WholeColumns = {"season", "week", "neutral", "away_score", "home_score", "away_rest", "home_rest", "last_day_no"},
    NumberColumns = {"away_spread", "home_spread", "total_line"},
    DateColumns = {"gameday"},
    Wanted = TextColumns & WholeColumns & NumberColumns & DateColumns,
    Missing = List.Difference(Wanted, Table.ColumnNames(Promoted)),
    Complete =
        if List.Count(Missing) = List.Count(Wanted) then
            error Error.Record("NFL data", "The file " & FileName & " could not be read. " & Later)
        else if not List.IsEmpty(Missing) then
            error
                Error.Record(
                    "NFL data",
                    "The file " & FileName & " has no column """ & Missing{0}
                        & """. Wait ten minutes, then click Data > Refresh All again. If it stays, download the newest workbook."
                )
        else
            Table.SelectColumns(Promoted, Wanted),
    Blanks = Table.ReplaceValue(Complete, "", null, Replacer.ReplaceValue, Wanted),
    Typed = Table.Buffer(
        Table.TransformColumnTypes(
            Blanks,
            List.Transform(TextColumns, each {_, type text})
                & List.Transform(WholeColumns, each {_, Int64.Type})
                & List.Transform(NumberColumns, each {_, type number})
                & List.Transform(DateColumns, each {_, type date}),
            "en-US"
        )
    ),
    // These columns are never blank in a good file.
    Needed = {"season", "week", "season_type", "game_type", "away", "home", "neutral", "last_day_no", "built_no"},
    Readable = (row as record) as logical =>
        try
            List.NonNullCount(Record.FieldValues(row)) > 0
            and List.NonNullCount(Record.FieldValues(Record.SelectFields(row, Needed))) = List.Count(Needed)
        otherwise
            false,
    Checked = Table.SelectRows(
        Typed,
        each
            if Readable(_) then
                true
            else
                error Error.Record("NFL data", "The file " & FileName & " has an empty or unreadable cell. " & Later)
    ),
    // Two facts that are the same in every row: the date of the last game with player statistics (20261221 = 2026-12-21), and when
    // the file last changed.
    WithLastDay = Table.AddColumn(
        Checked,
        "last_gameday",
        each
            #date(
                Number.IntegerDivide([last_day_no], 10000),
                Number.Mod(Number.IntegerDivide([last_day_no], 100), 100),
                Number.Mod([last_day_no], 100)
            ),
        type date
    ),
    Stamped = Table.RenameColumns(Table.RemoveColumns(WithLastDay, {"last_day_no"}), {{"built_no", "games_built_no"}})
in
    Stamped
