//! Search components, independent of UI, console I/O and Python.
//!
//! All six games use the shared alpha-beta core with private search positions.
//! Adapters retain session authority for actual roots, actions, histories and
//! results. Private analysis can use documented approximations; static scores
//! never establish a real game outcome.

pub mod alphabeta;
pub mod chess_bitboard;
pub mod chess_engine;
pub mod chess_eval;
pub mod chess_features;
mod chess_kpk;
pub mod chess_model;
pub mod chu;
pub mod learned;
mod repetition;
pub mod root;
pub mod shogi;
mod square_set;
pub mod tenjiku;
pub mod texel;
pub mod tori;
pub mod xiangqi;

pub mod search;

pub mod coordination;
