//! Resolve a Chess model by its content identity in the product resource directory.
use mshogi_search::chess_model::{Evaluator, MAX_BYTES, Model};
use serde::{Deserialize, Serialize};
use std::{
    fmt,
    fs::File,
    io::Read,
    path::{Path, PathBuf},
    str::FromStr,
    sync::Arc,
};

/// Exact SHA-256 of a learned Chess model. The wire representation is lowercase hex.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct ChessModelId([u8; 32]);
impl FromStr for ChessModelId {
    type Err = String;
    fn from_str(text: &str) -> Result<Self, String> {
        if text.len() != 64
            || !text
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        {
            return Err("Chess model identity must be a 64-digit lowercase SHA-256".into());
        }
        let mut bytes = [0; 32];
        for (i, byte) in bytes.iter_mut().enumerate() {
            *byte = u8::from_str_radix(&text[2 * i..2 * i + 2], 16).expect("checked hex");
        }
        Ok(Self(bytes))
    }
}
impl TryFrom<String> for ChessModelId {
    type Error = String;
    fn try_from(s: String) -> Result<Self, String> {
        s.parse()
    }
}
impl fmt::Display for ChessModelId {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        for byte in self.0 {
            write!(f, "{byte:02x}")?;
        }
        Ok(())
    }
}
impl From<ChessModelId> for String {
    fn from(id: ChessModelId) -> Self {
        id.to_string()
    }
}
impl ChessModelId {
    /// Resolve a candidate or bundled model. Only its digest can select a file.
    pub fn path(self) -> Result<PathBuf, String> {
        let directory = if let Some(dir) = std::env::var_os("MSHOGI_MODEL_DIR") {
            PathBuf::from(dir)
        } else {
            let exe = std::env::current_exe().map_err(|e| e.to_string())?;
            exe.parent()
                .ok_or("missing engine directory")?
                .join("models")
        };
        Ok(directory.join(format!("{self}.nnue")))
    }
    /// Read at most one supported export, then verify its exact contents.
    pub fn load_from(self, path: &Path) -> Result<Evaluator, String> {
        let mut bytes = Vec::new();
        File::open(path)
            .and_then(|f| f.take((MAX_BYTES + 1) as u64).read_to_end(&mut bytes))
            .map_err(|e| format!("Chess model {}: {e}", path.display()))?;
        Ok(Evaluator::Learned(Arc::new(Model::from_bytes(
            &bytes,
            &self.to_string(),
        )?)))
    }
    /// Select classical evaluation or load a verified resource.
    pub fn select(id: Option<Self>) -> Result<Evaluator, String> {
        match id {
            None => Ok(Evaluator::Classical),
            Some(id) => id.load_from(&id.path()?),
        }
    }
}
