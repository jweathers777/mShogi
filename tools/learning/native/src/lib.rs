//! Batch training interface. The product has no dependency on this module.
mod chess;

use pyo3::{exceptions::PyValueError, prelude::*};
use pythonize::{depythonize, pythonize};

fn invalid(error: impl std::fmt::Display) -> PyErr {
    PyValueError::new_err(error.to_string())
}

#[pyfunction]
fn encode_roots<'py>(py: Python<'py>, openings: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    let openings: Vec<chess::Opening> = depythonize(openings).map_err(invalid)?;
    let inputs = openings
        .iter()
        .map(|opening| {
            let game = opening.replay()?;
            Ok(mshogi_search::chess_features::encode(game.position()))
        })
        .collect::<chess::Result<Vec<_>>>()
        .map_err(invalid)?;
    pythonize(py, &inputs).map_err(invalid)
}

#[pyfunction]
fn generate_games<'py>(
    py: Python<'py>,
    openings: &Bound<'py, PyAny>,
    seeds: Vec<u64>,
    settings: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let openings: Vec<chess::Opening> = depythonize(openings).map_err(invalid)?;
    let settings: chess::Settings = depythonize(settings).map_err(invalid)?;
    settings.validate().map_err(invalid)?;
    if seeds.len() != openings.len() {
        return Err(invalid("one seed per opening required"));
    }
    let games = py
        .detach(|| {
            openings
                .iter()
                .zip(seeds)
                .map(|(opening, seed)| chess::play(opening, seed, &settings))
                .collect::<chess::Result<Vec<_>>>()
        })
        .map_err(invalid)?;
    pythonize(py, &games).map_err(invalid)
}

#[pymodule]
fn mshogi_learning(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("GAME", "chess")?;
    m.add("PROFILE", mshogi_core::CHESS_MATCH_PROFILE_ID)?;
    m.add("FEATURES", mshogi_search::chess_features::ENCODING)?;
    m.add("REVISION", env!("ENGINE_REVISION"))?;
    m.add("EVALUATOR", mshogi_search::chess_eval::EVALUATOR_ID)?;
    m.add("SEARCH", mshogi_search::chess_engine::SEARCH_ID)?;
    m.add_function(wrap_pyfunction!(encode_roots, m)?)?;
    m.add_function(wrap_pyfunction!(generate_games, m)?)?;
    Ok(())
}
