//! Batch training interface. The product has no dependency on this module.
mod chess;

use mshogi_search::chess_model::Evaluator;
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
                .map(|(opening, seed)| {
                    chess::play(opening, seed, &settings, &Evaluator::Classical, false)
                })
                .collect::<chess::Result<Vec<_>>>()
        })
        .map_err(invalid)?;
    pythonize(py, &games).map_err(invalid)
}

/// Generate trajectories with the named model on both sides. Labels are deferred until sampling.
#[pyfunction]
fn learned_games<'py>(
    py: Python<'py>,
    openings: &Bound<'py, PyAny>,
    seeds: Vec<u64>,
    settings: &Bound<'py, PyAny>,
    model: &[u8],
    sha256: &str,
) -> PyResult<Bound<'py, PyAny>> {
    let openings: Vec<chess::Opening> = depythonize(openings).map_err(invalid)?;
    let limits: chess::Settings = depythonize(settings).map_err(invalid)?;
    limits.validate().map_err(invalid)?;
    let evaluator = chess::learned(model, sha256).map_err(invalid)?;
    if seeds.len() != openings.len() {
        return Err(invalid("one seed per opening required"));
    }
    let games = py
        .detach(|| {
            openings
                .iter()
                .zip(seeds)
                .map(|(op, seed)| chess::play(op, seed, &limits, &evaluator, true))
                .collect::<chess::Result<Vec<_>>>()
        })
        .map_err(invalid)?;
    pythonize(py, &games).map_err(invalid)
}

/// The exact model, root/history and completed iteration accompany every score.
#[pyfunction]
fn judge_roots<'py>(
    py: Python<'py>,
    requests: &Bound<'py, PyAny>,
    model: &[u8],
    sha256: &str,
) -> PyResult<Bound<'py, PyAny>> {
    let evaluator = chess::learned(model, sha256).map_err(invalid)?;
    judge_with(py, requests, evaluator)
}

#[pyfunction]
fn judge_classical_roots<'py>(
    py: Python<'py>,
    requests: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    judge_with(py, requests, Evaluator::Classical)
}

fn judge_with<'py>(
    py: Python<'py>,
    requests: &Bound<'py, PyAny>,
    evaluator: mshogi_search::chess_model::Evaluator,
) -> PyResult<Bound<'py, PyAny>> {
    let requests: Vec<(chess::Opening, u16, u64)> = depythonize(requests).map_err(invalid)?;
    let rows = py
        .detach(|| {
            requests
                .iter()
                .map(|(op, depth, nodes)| chess::judgment(op, *depth, *nodes, &evaluator))
                .collect::<chess::Result<Vec<_>>>()
        })
        .map_err(invalid)?;
    pythonize(py, &rows).map_err(invalid)
}

/// Research-only action proposals and leaf labels, always with an explicit learned model.
#[pyfunction]
fn project_roots<'py>(
    py: Python<'py>,
    requests: &Bound<'py, PyAny>,
    model: &[u8],
    sha256: &str,
) -> PyResult<Bound<'py, PyAny>> {
    let requests: Vec<(chess::Opening, u16, u64, bool)> = depythonize(requests).map_err(invalid)?;
    let evaluator = chess::learned(model, sha256).map_err(invalid)?;
    let rows = py
        .detach(|| {
            requests
                .iter()
                .map(|(op, depth, nodes, trace)| {
                    chess::project(op, *depth, *nodes, *trace, &evaluator)
                })
                .collect::<chess::Result<Vec<_>>>()
        })
        .map_err(invalid)?;
    pythonize(py, &rows).map_err(invalid)
}

#[pyfunction]
fn encode_trajectories<'py>(
    py: Python<'py>,
    rows: &Bound<'py, PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    use mshogi_core::chess::Action;
    let rows: Vec<(chess::Opening, Vec<Action>, Vec<usize>)> =
        depythonize(rows).map_err(invalid)?;
    let inputs = py
        .detach(|| {
            rows.iter()
                .map(|(opening, moves, plies)| chess::trajectory_inputs(opening, moves, plies))
                .collect::<chess::Result<Vec<_>>>()
        })
        .map_err(invalid)?;
    pythonize(py, &inputs).map_err(invalid)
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
    m.add_function(wrap_pyfunction!(learned_games, m)?)?;
    m.add_function(wrap_pyfunction!(judge_roots, m)?)?;
    m.add_function(wrap_pyfunction!(project_roots, m)?)?;
    m.add_function(wrap_pyfunction!(judge_classical_roots, m)?)?;
    m.add_function(wrap_pyfunction!(encode_trajectories, m)?)?;
    Ok(())
}
