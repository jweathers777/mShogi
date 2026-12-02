//! Independent fixtures (`docs/m4/tenjiku/fixtures.json`) against the
//! classic engine. The expected values come from the corpus. The current
//! rules only translate an action into the classic notation (the squares of
//! its route); they decide nothing here.
use super::{Classic, Effects, report, square_label, token};
use mshogi_core::tenjiku::{
    self, Base, Game, Piece, Position, Profile, RootMetadata, Side, Square,
};
use mshogi_engine::game::Tenjiku;
use mshogi_runner::classic::{encode, play};
use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::BTreeMap;

fn coord(v: &Value) -> Square {
    let [f, r] = <[u8; 2]>::deserialize(v).expect("fixture square");
    Square::new(f, r).expect("fixture square")
}
fn side_of(v: &Value) -> Side {
    Side::deserialize(v).expect("fixture side")
}
fn base_of(code: &str) -> Base {
    Base::ALL
        .into_iter()
        .find(|b| b.code() == code)
        .expect("fixture piece code")
}
/// The original piece and promotion that show a movement face.
fn face_piece(face: &str) -> (Base, bool) {
    match Base::ALL.into_iter().find(|b| b.code() == face) {
        Some(base) => (base, false),
        None => (
            Base::ALL
                .into_iter()
                .find(|b| b.promotion().is_some_and(|f| f.code() == face))
                .expect("fixture face"),
            true,
        ),
    }
}
/// Board token without the promotion right, which the corpus does not state.
fn plain(token: &str) -> &str {
    token.trim_end_matches(['!', '~'])
}
/// Movement face and promotion of a classic token ("bLn+!").
fn token_face(token: &str) -> (String, bool) {
    let body = plain(token);
    let promoted = body.ends_with('+');
    let base = base_of(body[1..].trim_end_matches('+'));
    let face = if promoted {
        base.promotion().expect("promoted face").code()
    } else {
        base.face().code()
    };
    (face.to_owned(), promoted)
}
/// Root of a fixture: current game (for notation) and classic setup line.
fn root(v: &Value, profile: Profile) -> (Game, String) {
    let side = side_of(&v["turn"]);
    let mut entries = vec![];
    for (id, p) in v["board"]
        .as_array()
        .expect("root board")
        .iter()
        .enumerate()
    {
        let piece = Piece::new(
            id as u16,
            side_of(&p["side"]),
            base_of(p["original"].as_str().expect("original")),
            p["promoted"].as_bool().expect("promoted"),
        )
        .expect("fixture piece");
        entries.push((coord(&p["at"]), piece));
    }
    assert!(
        v["promotion_rights"]
            .as_array()
            .is_none_or(|r| r.is_empty()),
        "fixture rights are not projected"
    );
    let position = Position::from_diagram(profile, &entries, side, RootMetadata::diagram(0))
        .expect("fixture root");
    let game = Game::from_root(position).expect("fixture game");
    let setup = format!(
        "setup {} {}",
        if side == Side::Sente { "b" } else { "w" },
        entries
            .iter()
            .map(|(s, _)| format!("{}={}", square_label(*s), token(&game, *s)))
            .collect::<Vec<_>>()
            .join(" ")
    );
    (game, setup)
}
fn action_of(v: &Value) -> tenjiku::Action {
    tenjiku::Action::deserialize(v).expect("fixture action")
}
/// A listed action of the corpus, which omits the travel kind.
fn listed_action(v: &Value) -> tenjiku::Action {
    let mut a = v.get("action").unwrap_or(v).clone();
    a["kind"] = Value::from("travel");
    action_of(&a)
}
fn status_name(text: &str) -> &'static str {
    match text {
        "sente_win_after_complete_effects" | "sente_win_royal_capture" => "black_win",
        "gote_win_bare_royal" => "white_win",
        "draw_simultaneous_royal_loss" | "draw_both_bare_royals" => "draw",
        "bare_response_pending_sente" => "in_progress",
        other => panic!("unknown fixture outcome {other}"),
    }
}
fn changes_map(changes: &str) -> BTreeMap<String, String> {
    if changes == "-" {
        return BTreeMap::new();
    }
    changes
        .split(',')
        .map(|c| {
            let (s, t) = c.split_once('=').expect("change");
            (s.to_owned(), plain(t).to_owned())
        })
        .collect()
}
fn started(program: &str, profile: Profile, setup: &str) -> Classic {
    let mut classic = Classic::start(program, profile);
    let reply = classic.ask(setup);
    assert!(reply.starts_with("ok "), "{setup}: {reply}");
    classic
}

struct Check<'a> {
    id: &'a str,
    problems: Vec<String>,
    assertions: usize,
}
impl Check<'_> {
    fn equal<T: PartialEq + std::fmt::Debug>(&mut self, field: &str, got: T, want: T) {
        self.assertions += 1;
        if got != want {
            self.problems.push(format!(
                "{}.{field}: classic {got:?}, expected {want:?}",
                self.id
            ));
        }
    }
}

/// Empty-board geometry: final squares of the nonpromoting moves, and the
/// targets of stationary captures with an enemy on every adjacent square.
fn geometry(program: &str, profile: Profile, given: &Value, want: &Value, check: &mut Check) {
    let at = coord(&given["actor"]);
    let side = side_of(&given["side"]);
    let face = given["face"].as_str().expect("face");
    let (base, promoted) = face_piece(face);
    let (mine, theirs) = if side == Side::Sente {
        ("b", "w")
    } else {
        ("w", "b")
    };
    let piece = format!(
        "{}={mine}{}{}",
        square_label(at),
        base.code(),
        if promoted { "+" } else { "" }
    );
    let mut classic = started(program, profile, &format!("setup {mine} {piece}"));
    let finals = |effects: &Effects| -> Vec<String> {
        let mut out: Vec<_> = effects
            .keys()
            .map(|t| {
                let last = t.rsplit('-').next().expect("square");
                last.trim_end_matches('+').to_owned()
            })
            .collect();
        out.sort();
        out.dedup();
        out
    };
    let got = finals(&classic.effects());
    let mut expected: Vec<String> = want["complete_geometry_actions"]
        .as_array()
        .expect("geometry")
        .iter()
        .map(|a| square_label(coord(a["route"].as_array().unwrap().last().unwrap())))
        .collect();
    expected.sort();
    expected.dedup();
    check.equal("complete_geometry_actions (final squares)", got, expected);

    // Stationary captures; a Lion-like step-and-return is a travel route
    // in the corpus, so only the Tetrarch has targets there
    let mut neighbors = vec![piece];
    for df in -1i16..=1 {
        for dr in -1i16..=1 {
            let (f, r) = (i16::from(at.file()) + df, i16::from(at.rank()) + dr);
            if (df, dr) != (0, 0) && (1..=16).contains(&f) && (1..=16).contains(&r) {
                neighbors.push(format!("{f}{}={theirs}P", char::from(b'a' + r as u8 - 1)));
            }
        }
    }
    let reply = classic.ask(&format!("setup {mine} {}", neighbors.join(" ")));
    assert!(reply.starts_with("ok "), "{reply}");
    let origin = square_label(at);
    let mut targets: Vec<String> = classic
        .effects()
        .keys()
        .filter_map(|t| match t.split('-').collect::<Vec<_>>().as_slice() {
            [a, mid, b] if *a == origin && *b == origin => Some((*mid).to_owned()),
            _ => None,
        })
        .collect();
    targets.sort();
    if face == "HT" {
        let mut expected: Vec<String> = want["potential_igui_targets"]
            .as_array()
            .expect("targets")
            .iter()
            .map(|s| square_label(coord(s)))
            .collect();
        expected.sort();
        check.equal("potential_igui_targets", targets, expected);
    }
}

/// One constructed action on a fixture root.
fn constructed(program: &str, profile: Profile, given: &Value, want: &Value, check: &mut Check) {
    let (game, setup) = root(&given["root"], profile);
    let from = coord(&given["actor"]);
    let action = if given["kind"] == "igui" {
        tenjiku::Action::igui(from, coord(&given["target"]))
    } else {
        tenjiku::Action {
            kind: tenjiku::ActionKind::Travel,
            from,
            route: given["route"]
                .as_array()
                .unwrap()
                .iter()
                .map(coord)
                .collect(),
            promote: given["promote"].as_bool().unwrap_or(false),
            target: None,
        }
    };
    let text = encode::<Tenjiku>(&game, &action).expect("encodable");
    let mut classic = started(program, profile, &setup);
    let effects = classic.effects();
    let found = effects.get(&text);
    let mut accepted = want["accepted"].as_bool().unwrap_or(true);
    if !accepted {
        // The classic notation names a move by its effect. A rejected route
        // can have the effect of another, legal route (a Muller Free Eagle
        // jump over a piece and its two diagonal steps around it); the
        // classic move then stands for that route.
        let other = game
            .legal_actions()
            .into_iter()
            .find(|a| *a != action && encode::<Tenjiku>(&game, a).is_ok_and(|t| t == text));
        if let Some(other) = other {
            println!(
                "{}: rejected route has the effect of legal {other:?}",
                check.id
            );
            accepted = true;
        }
    }
    check.equal("accepted", found.is_some(), accepted);
    let Some((status, changes)) = found else {
        return;
    };
    let changes = changes_map(changes);
    let end = square_label(action.to().expect("final square"));
    if let Some(phases) = want["effects"].as_array() {
        // The board after the expected effects
        let mut expect = BTreeMap::new();
        let mut dies = false;
        for phase in phases {
            match phase["phase"].as_str().unwrap() {
                "capture" | "burn" => {
                    for v in phase["victims"].as_array().unwrap() {
                        expect.insert(square_label(coord(v)), ".".to_owned());
                    }
                }
                "mover_dies" => dies = true,
                other => panic!("phase {other}"),
            }
        }
        let mover = token(&game, from);
        expect.insert(square_label(from), ".".to_owned());
        let after = if dies {
            ".".to_owned()
        } else if action.promote {
            format!("{}+", plain(&mover))
        } else {
            plain(&mover).to_owned()
        };
        expect.insert(end.clone(), after);
        expect.retain(|s, t| plain(&token(&game, square(s))) != t.as_str());
        check.equal("effects (board after)", changes.clone(), expect);
    }
    if let Some(outcome) = want["outcome"].as_str() {
        check.equal("outcome", status.as_str(), status_name(outcome));
    }
    if let Some(face) = want["promoted_face"].as_str() {
        let token = changes.get(&end).cloned().unwrap_or_default();
        check.equal("promoted_face", token_face(&token).0, face.to_owned());
    }
}
fn square(label: &str) -> Square {
    let (file, rank) = label.split_at(label.len() - 1);
    Square::new(file.parse().expect("file"), rank.as_bytes()[0] - b'a' + 1).expect("square")
}

/// Commands from a fixture root, as far as the classic engine accepts them.
fn commands(program: &str, profile: Profile, given: &Value, want: &Value, check: &mut Check) {
    let (mut game, setup) = root(&given["root"], profile);
    let mut classic = started(program, profile, &setup);
    let list = given["commands"].as_array().cloned().unwrap_or_default();
    let mut accepted = 0;
    let mut last = true;
    let mut statuses = vec![];
    let mut end = None;
    for command in &list {
        let action = action_of(&command["command"]["action"]);
        let text = encode::<Tenjiku>(&game, &action).expect("encodable");
        last = classic.ask(&format!("play {text}")).starts_with("ok ");
        if !last {
            break;
        }
        accepted += 1;
        end = action.to();
        let _ = play::<Tenjiku>(&mut game, &action);
        let state = classic.ask("state");
        statuses.push(state.split(' ').nth(2).unwrap_or("").to_owned());
    }
    let state = classic.ask("state");
    let words: Vec<_> = state.split(' ').collect();
    let board: Vec<&str> = words[3].split(',').collect();
    let status = words[2];
    for (field, value) in want.as_object().unwrap() {
        match field.as_str() {
            "accepted" | "all_accepted" => {
                check.equal(field, accepted == list.len(), value.as_bool().unwrap())
            }
            "accepted_command_count" => {
                check.equal(field, accepted as u64, value.as_u64().unwrap())
            }
            "last_command_accepted" => check.equal(field, last, value.as_bool().unwrap()),
            "concluded" => check.equal(field, status != "in_progress", value.as_bool().unwrap()),
            "outcome" => check.equal(field, status, status_name(value.as_str().unwrap())),
            "after_first" | "after_second" => {
                let i = usize::from(field == "after_second");
                check.equal(
                    field,
                    statuses.get(i).map(String::as_str),
                    Some(status_name(value.as_str().unwrap())),
                )
            }
            "actor_original" | "actor_promoted" | "movement_face" | "gold_movement_face" => {
                let Some(end) = end else {
                    check.equal(field, "no accepted move", "a move");
                    continue;
                };
                let token = board[end.index()];
                let (face, promoted) = token_face(token);
                match field.as_str() {
                    "actor_original" => check.equal(
                        field,
                        plain(token)[1..].trim_end_matches('+').to_owned(),
                        value.as_str().unwrap().to_owned(),
                    ),
                    "actor_promoted" => check.equal(field, promoted, value.as_bool().unwrap()),
                    _ => check.equal(field, face, value.as_str().unwrap().to_owned()),
                }
            }
            "legal_all" => {
                let mut got: Vec<String> = classic.effects().into_keys().collect();
                got.sort();
                let mut expected: Vec<String> = value
                    .as_array()
                    .unwrap()
                    .iter()
                    .map(|a| encode::<Tenjiku>(&game, &listed_action(a)).expect("encodable"))
                    .collect();
                expected.sort();
                check.equal(field, got, expected);
            }
            "status" => {
                let none = classic.effects().is_empty() && status == "in_progress";
                check.equal(field, none, value == "no_board_actions");
            }
            _ => {}
        }
    }
}

/// Legal moves and perft of a fixture diagram.
fn perft(program: &str, profile: Profile, given: &Value, want: &Value, check: &mut Check) {
    let entries: Vec<Value> = given["board"]
        .as_array()
        .unwrap()
        .iter()
        .map(|e| json!({"side": e[0], "original": e[1], "promoted": false, "at": e[2]}))
        .collect();
    let root_value = json!({"turn": given["turn"], "board": entries, "promotion_rights": []});
    let (game, setup) = root(&root_value, profile);
    let mut classic = started(program, profile, &setup);
    let moves: Vec<String> = classic.effects().into_keys().collect();
    let encode_all = |list: &Value| -> Vec<String> {
        let mut out: Vec<String> = list
            .as_array()
            .unwrap()
            .iter()
            .map(|a| encode::<Tenjiku>(&game, &listed_action(a)).expect("encodable"))
            .collect();
        out.sort();
        out
    };
    check.equal("legal_all", moves.clone(), encode_all(&want["legal_all"]));
    let mut divide = BTreeMap::new();
    for text in &moves {
        let mut child = started(program, profile, &setup);
        assert!(child.ask(&format!("play {text}")).starts_with("ok "));
        divide.insert(text.clone(), child.effects().len() as u64);
    }
    let counts = &want["perft"];
    check.equal("perft.1", moves.len() as u64, counts["1"].as_u64().unwrap());
    check.equal(
        "perft.2",
        divide.values().sum::<u64>(),
        counts["2"].as_u64().unwrap(),
    );
    let expected: BTreeMap<String, u64> = want["divide_depth2"]
        .as_array()
        .unwrap()
        .iter()
        .map(|d| {
            (
                encode::<Tenjiku>(&game, &listed_action(d)).expect("encodable"),
                d["nodes"].as_u64().unwrap(),
            )
        })
        .collect();
    check.equal("divide_depth2", divide, expected);
}

/// The standard start of the corpus.
fn setup(program: &str, profile: Profile, want: &Value, check: &mut Check) {
    let mut classic = Classic::start(program, profile);
    let state = classic.ask("state");
    let words: Vec<_> = state.split(' ').collect();
    let board: Vec<&str> = words[3].split(',').collect();
    let mut got: Vec<String> = Square::all()
        .filter(|s| board[s.index()] != ".")
        .map(|s| format!("{}{}", square_label(s), board[s.index()]))
        .collect();
    got.sort();
    let mut expected: Vec<String> = want["board"]
        .as_array()
        .unwrap()
        .iter()
        .map(|p| {
            format!(
                "{}{}{}",
                square_label(coord(&p["at"])),
                if p["side"] == "sente" { "b" } else { "w" },
                p["piece"].as_str().unwrap()
            )
        })
        .collect();
    expected.sort();
    check.equal("board", got, expected);
    check.equal("first", words[1] == "0", want["first"] == "sente");
}

/// Every applicable rules row of the corpus; returns false on a failure.
pub fn run(program: &str, profile: Profile, path: &str) -> bool {
    let corpus: Value =
        serde_json::from_str(&std::fs::read_to_string(path).expect("fixture corpus"))
            .expect("fixture json");
    let mut rows = 0;
    let mut assertions = 0;
    let mut skipped = vec![];
    let mut problems = vec![];
    for row in corpus["fixtures"].as_array().unwrap() {
        if row["scope"] != "rules" {
            continue;
        }
        let id = row["id"].as_str().unwrap();
        let given = &row["given"];
        let want = &row["expected"][profile.id()];
        let mut check = Check {
            id,
            problems: vec![],
            assertions: 0,
        };
        if id.starts_with("TEN-MOVE-") {
            geometry(program, profile, given, want, &mut check);
        } else if id == "TEN-SETUP" {
            setup(program, profile, want, &mut check);
        } else if given["query"] == "constructed_action" {
            constructed(program, profile, given, want, &mut check);
        } else if given["query"] == "full_game_legalall_perft" {
            perft(program, profile, given, want, &mut check);
        } else if given.get("root").is_some_and(Value::is_object) {
            commands(program, profile, given, want, &mut check);
        } else if id == "TEN-ZONE-INTERMEDIATE" {
            // A Lion route that enters the zone and returns
            let root_value = json!({"turn": "sente", "promotion_rights": [], "board": [
                {"side": "sente", "original": given["original"], "promoted": false,
                 "at": given["actor"]},
                {"side": "sente", "original": "K", "promoted": false, "at": [16, 16]},
                {"side": "sente", "original": "P", "promoted": false, "at": [15, 14]},
                {"side": "gote", "original": "K", "promoted": false, "at": [1, 1]},
                {"side": "gote", "original": "P", "promoted": false, "at": [2, 3]}]});
            let command = json!([{"actor": "sente", "command": {"kind": "play", "action": {
                "kind": "travel", "from": given["actor"], "route": given["route"],
                "promote": given["promote"]}}}]);
            let given = json!({"root": root_value, "commands": command});
            let want = json!({"accepted": want["eligible"],
                "movement_face": want["resulting_face"]});
            commands(program, profile, &given, &want, &mut check);
        } else {
            // Profile mixing of records and envelopes: no classic equivalent
            skipped.push(id.to_owned());
            continue;
        }
        rows += 1;
        assertions += check.assertions;
        problems.extend(check.problems);
    }
    report("fixtures", &problems);
    println!(
        "fixtures {} rows {rows} assertions {assertions} failed {} skipped {skipped:?}",
        profile.id(),
        problems.len()
    );
    problems.is_empty()
}
