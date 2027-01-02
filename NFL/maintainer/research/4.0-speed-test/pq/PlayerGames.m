// Scores every game with the rules from My Scoring.
let
    Raw = Games_Raw,
    Rules = List.Buffer(Table.ToRecords(My_Rules)),
    Names = List.Buffer(Table.ColumnNames(Raw)),
    PlanFor = (group as text) as record =>
        let
            Applies = (r as record) as logical => r[Group] = "ALL" or r[Group] = group,
            PointRules = List.Select(Rules, (r) => r[Kind] = "Points" and Applies(r)),
            BonusRules = List.Select(Rules, (r) => r[Kind] = "Bonus" and Applies(r))
        in
            [
                At = List.Buffer(List.Transform(PointRules, (w) => List.PositionOf(Names, w[Column]))),
                Points = List.Buffer(List.Transform(PointRules, (w) => w[Points])),
                Count = List.Count(PointRules),
                Bonuses = List.Buffer(
                    List.Transform(BonusRules, (b) => {List.PositionOf(Names, b[Column]), b[Low], b[High], b[Points]})
                )
            ],
    PlanK = PlanFor("K"),
    PlanDST = PlanFor("DST"),
    PlanOther = PlanFor("OTHER"),
    PositionAt = List.PositionOf(Names, "position"),
    Score = (values as list) as number =>
        let
            Position = values{PositionAt},
            Plan = if Position = "K" then PlanK else if Position = "DST" then PlanDST else PlanOther,
            At = Plan[At],
            Points = Plan[Points],
            Linear = List.Sum(List.Transform({0 .. Plan[Count] - 1}, (i) => values{At{i}} * Points{i})),
            Bonus = List.Sum(
                List.Transform(
                    Plan[Bonuses],
                    (b) =>
                        let
                            v = values{b{0}}
                        in
                            if (b{1} = null or v >= b{1}) and (b{2} = null or v <= b{2}) then b{3} else 0
                )
            ),
            Total = (if Linear = null then 0 else Linear) + (if Bonus = null then 0 else Bonus)
        in
            Number.Round(Number.Round(Total, 9), 2, RoundingMode.AwayFromZero),
    Scored = Table.AddColumn(Raw, "points", each Score(Record.FieldValues(_)), type number),
    Shown = Table.SelectColumns(
        Scored,
        {
            "season", "week", "season_type", "player", "position", "team", "opponent", "venue", "points", "published_points",
            "passing_yards", "passing_tds", "completions", "attempts", "passing_interceptions",
            "rushing_yards", "carries", "rushing_tds", "receptions", "targets", "receiving_yards", "receiving_tds",
            "fg_made", "pat_made", "player_id"
        }
    )
in
    Shown
