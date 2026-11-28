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
    ("adapter", "NoPending"),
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
        "MatchConclusion TerminationTrigger MatchCommand MatchCommand=MatchCommandInput MatchRecord MatchEvent MatchRequest MatchReply MatchRejection MatchRejectCode TimeControl",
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
    ("tori/game", "Repetition Conclusion GameCommand"),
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
    associated: Option<&'a BTreeMap<String, String>>,
}

impl Scope<'_> {
    pub fn resolve(&self, path: &syn::Path) -> String {
        let parts: Vec<_> = path.segments.iter().map(|s| s.ident.to_string()).collect();
        let name = parts.last().unwrap().as_str();
        let owner = parts.iter().rev().nth(1).map(String::as_str);
        if owner == Some("G") {
            return self.associated.expect("expected EngineGame specialization")[name].clone();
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

// The custom RulesProfile serializer calls id(). Follow its exhaustive Rust
// match to the constants and the Tenjiku profile IDs it returns.
fn id_arms<'a>(file: &'a syn::File, owner: &str) -> BTreeMap<String, &'a syn::Expr> {
    let method = file
        .items
        .iter()
        .filter_map(|i| match i {
            Item::Impl(i)
                if i.trait_.is_none() && i.self_ty.to_token_stream().to_string() == owner =>
            {
                Some(i)
            }
            _ => None,
        })
        .flat_map(|i| &i.items)
        .find_map(|item| match item {
            syn::ImplItem::Fn(f) if f.sig.ident == "id" => Some(f),
            _ => None,
        })
        .expect("missing profile id method");
    let [syn::Stmt::Expr(syn::Expr::Match(m), None)] = method.block.stmts.as_slice() else {
        panic!("{owner}::id must match its profile variants");
    };
    m.arms
        .iter()
        .map(|arm| {
            let syn::Pat::Path(p) = &arm.pat else {
                panic!("expected a named profile variant")
            };
            (
                p.path.segments.last().unwrap().ident.to_string(),
                arm.body.as_ref(),
            )
        })
        .collect()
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
                associated: None,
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
                        | "SyntheticCommand"
                ) || export == "MatchCommandInput";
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
    let engine_games = load(root, "engine", "game");
    for item in &engine_games.items {
        let Item::Impl(implementation) = item else {
            continue;
        };
        if !implementation
            .trait_
            .as_ref()
            .is_some_and(|(_, path, _)| path.is_ident("EngineGame"))
        {
            continue;
        }
        let game = implementation.self_ty.to_token_stream().to_string();
        let scope = Scope {
            game: "",
            core: false,
            engine_game: &game,
            associated: None,
        };
        let associated = implementation
            .items
            .iter()
            .filter_map(|item| {
                let syn::ImplItem::Type(t) = item else {
                    return None;
                };
                let syn::Type::Path(path) = &t.ty else {
                    panic!("unsupported associated type")
                };
                let name = scope.resolve(&path.path);
                let ty = if types.get(&name).is_some_and(|ty| ty == "never") {
                    "never".into()
                } else {
                    name
                };
                Some((t.ident.to_string(), ty))
            })
            .collect();
        let renderer = Renderer {
            scope: Scope {
                associated: Some(&associated),
                ..scope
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
                associated: None,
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
    let tenjiku = load(root, "core", "tenjiku/position");
    let tenjiku_ids = id_arms(&tenjiku, "Profile");
    let ids = id_arms(&core_game, "RulesProfile");
    let syn::Data::Enum(profiles) = declaration(&core_game, "RulesProfile").data else {
        unreachable!()
    };
    let mut result = "// Generated from Rust. Run the wire-types tool described in docs/development.md.\n\nexport const rulesProfiles = {\n".to_owned();
    for v in profiles.variants {
        let name = v.ident.to_string();
        let id = match ids[&name] {
            syn::Expr::Path(p) => {
                let segments = &p.path.segments;
                assert_eq!(segments.len(), 2, "expected a qualified profile constant");
                let module = segments[0].ident.to_string();
                let file = if module == "crate" {
                    "lib".into()
                } else {
                    format!("{module}/mod")
                };
                profile_id(load(root, "core", &file), &segments[1].ident.to_string())
            }
            syn::Expr::MethodCall(call) if call.method == "id" => {
                let syn::Expr::Path(p) = call.receiver.as_ref() else {
                    panic!("expected a Tenjiku profile")
                };
                let syn::Expr::Lit(l) =
                    tenjiku_ids[&p.path.segments.last().unwrap().ident.to_string()]
                else {
                    panic!("expected a literal Tenjiku profile ID")
                };
                let syn::Lit::Str(s) = &l.lit else {
                    panic!("expected a string ID")
                };
                format!("{:?}", s.value())
            }
            _ => panic!("unsupported RulesProfile::id expression for {name}"),
        };
        result.push_str(&format!("  {name}: {id},\n"));
    }
    result.push_str("} as const;\n");
    types.insert(
        "RulesProfile".into(),
        "(typeof rulesProfiles)[keyof typeof rulesProfiles]".into(),
    );
    for (name, body) in types {
        result.push_str(&format!("\nexport type {name} = {body};\n"));
    }
    result
}
