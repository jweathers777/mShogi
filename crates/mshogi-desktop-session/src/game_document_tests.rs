//! The minimal saved document (MSH-228): game, sides and settings only.
use super::*;
use crate::game_adapter::Tori;
use mshogi_core::tori as t;
use serde_json::{Value, json};

type Doc = ValidatedGameDocument<Tori>;

fn standard() -> Doc {
    Doc::new(
        t::GameRecord::from_game(&t::Game::standard()).unwrap(),
        t::Side::Sente,
    )
    .unwrap()
}
fn first_move(doc: &Doc) -> t::GameCommand {
    let game = doc.record().to_game().unwrap();
    t::GameCommand::Play {
        action: game.legal_actions()[0],
    }
}
fn value(doc: &Doc) -> Value {
    serde_json::from_slice(doc.bytes()).unwrap()
}
fn decode(v: &Value) -> Result<Doc, GameDocumentError> {
    Doc::decode(&serde_json::to_vec(v).unwrap(), &mut || false)
}

#[test]
fn the_payload_holds_only_the_game_sides_and_settings() {
    let v = value(&standard());
    let mut keys: Vec<_> = v["payload"].as_object().unwrap().keys().cloned().collect();
    keys.sort();
    assert_eq!(keys, ["human", "record", "settings"]);
}

#[test]
fn commands_rewind_and_settings_round_trip_through_saved_bytes() {
    let doc = standard();
    let moved = doc
        .with_command(t::Side::Sente, first_move(&doc), &mut || false)
        .unwrap();
    assert_eq!(moved.record().event_count(), 1);
    let reopened = Doc::decode(moved.bytes(), &mut || false).unwrap();
    assert_eq!(reopened.record(), moved.record());
    assert_eq!(reopened.bytes(), moved.bytes());
    // Undo and Take back cut the command list; nothing else is kept.
    let cut = moved.with_rewind(0, &mut || false).unwrap();
    assert_eq!(cut.record(), doc.record());
    assert!(cut.with_rewind(0, &mut || false).is_err());
    let flipped = moved
        .with_settings(GameSettings {
            orientation: t::Side::Gote,
            ..*doc.settings()
        })
        .unwrap();
    assert_eq!(
        Doc::decode(flipped.bytes(), &mut || false)
            .unwrap()
            .settings()
            .orientation,
        t::Side::Gote
    );
}

#[test]
fn the_rules_core_refuses_an_illegal_command_and_a_play_mode_change() {
    let doc = standard();
    assert!(
        doc.with_command(t::Side::Gote, first_move(&doc), &mut || false)
            .is_err()
    );
    assert!(
        doc.with_settings(GameSettings {
            play_mode: crate::PlayMode::TwoHumans,
            ..*doc.settings()
        })
        .is_err()
    );
}

#[test]
fn opening_refuses_wrong_shape_game_profile_and_records() {
    let good = value(&standard());
    assert!(decode(&good).is_ok());
    let mut extra = good.clone();
    extra["payload"]["controls"] = json!([]);
    assert!(decode(&extra).is_err(), "unknown field");
    let mut missing = good.clone();
    missing["payload"].as_object_mut().unwrap().remove("human");
    assert!(decode(&missing).is_err(), "missing field");
    let mut kind = good.clone();
    kind["game_kind"] = json!("chu");
    assert!(decode(&kind).is_err(), "wrong game");
    let mut record = good.clone();
    record["payload"]["record"]["events"] =
        json!([{"index": 0, "actor": "gote", "command": {"kind": "resign"}}]);
    assert!(decode(&record).is_err(), "record that does not replay");
}

#[test]
fn opening_checks_the_stop() {
    let doc = standard();
    let error = Doc::decode(doc.bytes(), &mut || true).unwrap_err();
    assert!(error.stopped);
}

#[test]
fn decoded_documents_return_the_validated_game_for_every_generic_game() {
    use crate::game_adapter::{Chu, GameAdapter, Shogi, Tenjiku, Xiangqi};
    use mshogi_core::{chu, shogi, tenjiku, xiangqi};

    fn check<G: GameAdapter>(game: G::Game, events: usize) {
        let doc = ValidatedGameDocument::<G>::new(G::from_game(&game).unwrap(), G::SIDES[1])
            .unwrap()
            .with_command(G::SIDES[0], G::resign(), &mut || false)
            .unwrap();
        let (decoded, game) =
            ValidatedGameDocument::<G>::decode_with_game(doc.bytes(), &mut || false).unwrap();
        assert!(G::concluded(&game));
        assert_eq!(G::events(&game), events);
        assert_eq!(G::from_game(&game).unwrap(), *decoded.record());
        assert_eq!(decoded.human(), G::SIDES[1]);
        assert_eq!(decoded.settings(), doc.settings());
        assert_eq!(decoded.bytes(), doc.bytes());
    }

    check::<Tori>(t::Game::standard(), 1);
    check::<Chu>(chu::Game::standard(), 1);
    check::<Shogi>(shogi::Game::new(), 1);
    // Xiangqi records Resigned and Concluded as separate events of one command.
    check::<Xiangqi>(
        xiangqi::Game::standard(xiangqi::ClaimPolicy::Explicit).unwrap(),
        2,
    );
    for profile in tenjiku::Profile::ALL {
        check::<Tenjiku>(tenjiku::Game::standard(profile), 1);
    }
}

#[test]
fn chess_document_preserves_the_model_and_other_games_reject_it() {
    use crate::{chess_record::ChessRecord, game_adapter::Chess};
    use mshogi_core::chess::{AdjudicatedGame, ClaimPolicy, Color};
    let id = Some(
        "00d019343c9a2f868d134a6682f8457155f15259d1e22b751b4c9e5759c1a2c6"
            .parse()
            .unwrap(),
    );
    let record = AdjudicatedGame::new(ClaimPolicy::ExplicitOnly).record();
    let doc = ValidatedGameDocument::<Chess>::new(ChessRecord::new(&record), Color::White).unwrap();
    let promoted = Some(mshogi_engine::ChessModelId::promoted());
    assert_eq!(doc.settings().chess_model, promoted);
    let reopened = ValidatedGameDocument::<Chess>::decode(doc.bytes(), &mut || false).unwrap();
    assert_eq!(reopened.settings().chess_model, promoted);
    assert!(standard().settings().chess_model.is_none());
    let selected = doc
        .with_settings(GameSettings {
            chess_model: id,
            ..*doc.settings()
        })
        .unwrap();
    let reopened = ValidatedGameDocument::<Chess>::decode(selected.bytes(), &mut || false).unwrap();
    assert_eq!(reopened.settings().chess_model, id);
    let doc = standard();
    assert!(
        doc.with_settings(GameSettings {
            chess_model: id,
            ..*doc.settings()
        })
        .is_err()
    );
}
