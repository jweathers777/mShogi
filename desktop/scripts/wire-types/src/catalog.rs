//! Rust declaration owners and the few boundaries with custom serialization.
use crate::schema::Renderer;
use quote::ToTokens;
use std::{collections::BTreeMap, fs, path::Path};
use syn::{DeriveInput, Item};

const DESKTOP: &[(&str, &str)] = &[
    (
        "shared",
        "SessionToken PresentedSide PresentedPiece PresentedHand PresentedChoice ChoiceOrigin Completion BoardDescriptor Orientation CommandCapabilities PresentedEvent DeclarationAdvice PresentedStatus PresentedObservation PresentedSearchObservation SharedSnapshot ChessPresentation SharedDesktopCommand SessionOperation",
    ),
    ("shared_archive", "SharedDocumentState SharedOpenToken"),
    (
        "shared_inspection",
        "MovementInspection MovementInspectionQuery",
    ),
    ("persistence", "IoState IoPhase"),
    ("capacity", "CapacityState CapacityPhase"),
    (
        "resource",
        "ResourceFact ResourceFailure ResourceCategory ResourceScope ResourceMeasurement ResourceUnit",
    ),
    ("participants", "PlayMode"),
    ("lib", "BoardPiece EnginePhase"),
    (
        "moves",
        "MoveEffect CapturedPiece TenjikuEffectPiece TenjikuEffectPhase OrderedActionEffects CompletedActionGeometry PresentedMove MovesRoot MovesProjection",
    ),
    ("analysis", "AnalysisOperation AnalysisState AnalysisPhase"),
    ("game_document", "GameSettings"),
    (
        "shared_xiangqi",
        "IntersectionTopology Palace XiangqiPresentation XiangqiTerminalActions",
    ),
    (
        "shared_tori_presentation",
        "ToriHistoryPresentation ToriPresentation",
    ),
    (
        "shared_chu_presentation",
        "ChuPieceIdentity ChuRoyal ChuHistory Presentation=ChuPresentation",
    ),
    (
        "shared_tenjiku_presentation",
        "TenjikuChoiceShape TenjikuPieceIdentity TenjikuHistory Presentation=TenjikuPresentation",
    ),
    (
        "synthetic",
        "SyntheticGeometry SyntheticChoice SyntheticRecord SyntheticSnapshot SyntheticCommand",
    ),
];
const ENGINE: &[(&str, &str)] = &[
    (
        "lib",
        "WorkLimits EngineClaim EngineChoice StopReason Telemetry FailureKind EngineFailure ChessResult",
    ),
    (
        "shared",
        "ExecutionTarget ExecutionPurpose ExecutionContext ExecutionResult ExecutionObservation",
    ),
    ("game", "ShogiChoice XiangqiChoice"),
];
const CORE: &[(&str, &str)] = &[
    ("game", "GameKind WireRecord=CanonicalRecord WireSide"),
    ("chess/mod", "Color"),
    ("chess/record", "DrawClaim"),
    ("chess/adjudication", "DrawReason ChessOutcome"),
    (
        "chess/matchplay",
        "MatchConclusion TerminationTrigger MatchCommand MatchRecord MatchEvent MatchRequest MatchReply MatchRejection MatchRejectCode TimeControl",
    ),
    (
        "shogi/record",
        "WireSide=ShogiSide WireConclusion=ShogiConclusion",
    ),
    ("shogi/game", "CommandWire=ShogiGameCommand"),
    ("xiangqi/mod", "Side"),
    ("xiangqi/legal", "NoActionReason"),
    ("xiangqi/conduct", "FaultKind"),
    ("xiangqi/assessment", "NoWinAssessment"),
    (
        "xiangqi/game",
        "GameCommand WinReason DrawReason Conclusion ClaimPolicy NaturalCountEligibility Warning PendingAdjudication EventKind GameEvent",
    ),
    ("tori/mod", "Side Action Face RootKind"),
    ("tori/game", "Repetition Conclusion"),
    ("chu/position", "Side Piece Face Base RootMetadata RootKind"),
    ("chu/legal", "Action Effects Capture LionProtection"),
    (
        "chu/game",
        "Conclusion GameCommand Obligation Responsibility",
    ),
    (
        "tenjiku/position",
        "Side Piece Profile PromotionRight RootMetadata RootKind",
    ),
    (
        "tenjiku/legal",
        "Action ActionKind Effects Capture EffectPhase=TenjikuRulesEffectPhase",
    ),
    ("tenjiku/game", "Conclusion GameCommand RepetitionKey"),
];
const GAMES: [&str; 6] = ["Chess", "Shogi", "Xiangqi", "Tori", "Chu", "Tenjiku"];

pub struct Scope<'a> {
    // Unqualified game-owned names use the module's game. Desktop projections
    // use their own Rust names, with their c/t/x imports resolved separately.
    game: &'a str,
    core: bool,
    engine_game: &'a str,
}

impl Scope<'_> {
    pub fn resolve(&self, path: &syn::Path) -> String {
        let parts: Vec<_> = path.segments.iter().map(|s| s.ident.to_string()).collect();
        let name = parts.last().unwrap().as_str();
        let owner = parts.iter().rev().nth(1).map(String::as_str);
        if owner == Some("G") {
            return match name {
                "Side" | "Conclusion" => format!("{}{name}", self.engine_game),
                "Choice" if ["Xiangqi", "Shogi"].contains(&self.engine_game) => {
                    format!("{}Choice", self.engine_game)
                }
                "Choice" => format!("{}Action", self.engine_game),
                "Pending" if self.engine_game == "Xiangqi" => "XiangqiPendingAdjudication".into(),
                "Pending" => "never".into(),
                _ => panic!("unknown EngineGame associated type {name}"),
            };
        }
        if name == "EngineTelemetry" {
            return format!("{}Telemetry", self.engine_game);
        }
        let game = match owner {
            Some("x") => "Xiangqi",
            Some("t") => "Tori",
            Some("c") => self.game,
            Some(module) => GAMES
                .iter()
                .copied()
                .find(|g| g.eq_ignore_ascii_case(module))
                .unwrap_or(""),
            None if self.core => self.game,
            _ => "",
        };
        // These custom serializers use notation strings or coordinate pairs.
        // RawValue and Value are JSON supplied by the record or command owner.
        match (game, name) {
            ("Shogi" | "Chess" | "Xiangqi", "Action") | ("Tori", "Square") => "string".into(),
            ("Tenjiku" | "Chu", "Square") => "[number, number]".into(),
            ("Tenjiku", "Base" | "Face") => "string".into(), // macro-defined notation codes
            ("Tenjiku", "EffectPhase") => "TenjikuRulesEffectPhase".into(),
            (_, "RawValue" | "Value") => "unknown".into(),
            ("Shogi", "WireSide") => "ShogiSide".into(),
            (_, "CanonicalRecord" | "GameKind" | "RulesProfile" | "TaggedSide") => name.into(),
            (_, "Action") if game.is_empty() => "string".into(), // engine's chess::Action

            ("Chess" | "", _) => name.into(),
            (_, _) if name.starts_with(game) => name.into(),
            _ => format!("{game}{name}"),
        }
    }
}

fn load(root: &Path, package: &str, file: &str) -> syn::File {
    let path = root.join(format!("crates/mshogi-{package}/src/{file}.rs"));
    syn::parse_file(&fs::read_to_string(&path).unwrap())
        .unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

fn declaration(file: &syn::File, name: &str) -> DeriveInput {
    let item = file
        .items
        .iter()
        .find(|i| match i {
            Item::Struct(s) => s.ident == name,
            Item::Enum(e) => e.ident == name,
            _ => false,
        })
        .unwrap_or_else(|| panic!("missing Rust declaration {name}"));
    syn::parse2(item.to_token_stream()).unwrap()
}

fn profile_id(file: syn::File, name: &str) -> String {
    file.items
        .iter()
        .find_map(|item| {
            let Item::Const(c) = item else { return None };
            if c.ident != name {
                return None;
            }
            let syn::Expr::Lit(l) = &*c.expr else {
                panic!("expected literal profile ID")
            };
            let syn::Lit::Str(s) = &l.lit else {
                panic!("expected string ID")
            };
            Some(format!("{:?}", s.value()))
        })
        .expect("missing profile ID")
}

pub fn generate(root: &Path) -> String {
    let mut types = BTreeMap::new();
    for (package, files) in [
        ("core", CORE),
        ("engine", ENGINE),
        ("desktop-session", DESKTOP),
    ] {
        for &(file, names) in files {
            let parsed = load(root, package, file);
            let game = GAMES
                .iter()
                .copied()
                .find(|g| file.contains(&g.to_lowercase()))
                .unwrap_or("");
            let scope = Scope {
                game,
                core: package == "core",
                engine_game: "",
            };
            for spec in names.split_whitespace() {
                let (name, export) = spec.split_once('=').unwrap_or((spec, ""));
                let ast = declaration(&parsed, name);
                let input = matches!(
                    name,
                    "WireRecord"
                        | "SessionOperation"
                        | "MovementInspectionQuery"
                        | "SharedDesktopCommand"
                );
                let renderer = Renderer {
                    scope: Scope { ..scope },
                    input,
                };
                let export = if export.is_empty() {
                    renderer.scope.resolve(&syn::parse_str(name).unwrap())
                } else {
                    export.into()
                };
                let generics = if name == "GameSettings" { "<S>" } else { "" };
                assert!(
                    types
                        .insert(format!("{export}{generics}"), renderer.render(&ast))
                        .is_none(),
                    "duplicate {export}"
                );
            }
        }
    }
    let adapter = load(root, "engine", "adapter");
    for game in &GAMES[1..] {
        let renderer = Renderer {
            scope: Scope {
                game: "",
                core: false,
                engine_game: game,
            },
            input: false,
        };
        for (rust, suffix) in [("EngineResult", "Result"), ("EngineTelemetry", "Telemetry")] {
            types.insert(
                format!("{game}{suffix}"),
                renderer.render(&declaration(&adapter, rust)),
            );
        }
    }
    let core_game = load(root, "core", "game");
    let syn::Data::Enum(tagged) = declaration(&core_game, "TaggedSide").data else {
        unreachable!()
    };
    let tags = tagged
        .variants
        .iter()
        .map(|v| {
            let syn::Fields::Unnamed(f) = &v.fields else {
                panic!("expected tagged game side")
            };
            let renderer = Scope {
                game: "",
                core: false,
                engine_game: "",
            };
            let syn::Type::Path(p) = &f.unnamed[0].ty else {
                panic!("expected game side")
            };
            format!(
                "(WireSide & {{ game_kind: {:?}; side: {} }})",
                v.ident.to_string().to_lowercase(),
                renderer.resolve(&p.path)
            )
        })
        .collect::<Vec<_>>();
    types.insert("TaggedSide".into(), tags.join("\n  | "));
    let mut profiles = vec![profile_id(
        load(root, "core", "lib"),
        "CHESS_MATCH_PROFILE_ID",
    )];
    for game in ["shogi", "xiangqi", "tori", "chu"] {
        profiles.push(profile_id(
            load(root, "core", &format!("{game}/mod")),
            "PROFILE_ID",
        ));
    }
    profiles.push("TenjikuProfile".into());
    types.insert("RulesProfile".into(), profiles.join("\n  | "));
    let mut result =
        "// Generated from Rust. Run the wire-types tool described in docs/development.md.\n"
            .to_owned();
    for (name, body) in types {
        result.push_str(&format!("\nexport type {name} = {body};\n"));
    }
    result
}
