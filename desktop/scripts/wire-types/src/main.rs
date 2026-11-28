//! Generate the checked-in desktop TypeScript boundary from Rust source.
mod catalog;
mod schema;

use std::{env, fs, path::Path, process::ExitCode};

fn main() -> ExitCode {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let target = root.join("desktop/src/wire.generated.ts");
    let output = catalog::generate(&root);
    match env::args().nth(1).as_deref() {
        Some("--write") => {
            fs::write(target, output).unwrap();
            ExitCode::SUCCESS
        }
        Some("--check")
            if fs::read_to_string(&target).is_ok_and(|s| s.replace("\r\n", "\n") == output) =>
        {
            ExitCode::SUCCESS
        }
        Some("--check") => {
            eprintln!(
                "Stale desktop/src/wire.generated.ts. Run the wire-types generator with --write."
            );
            ExitCode::FAILURE
        }
        _ => {
            eprintln!("Pass --write or --check");
            ExitCode::FAILURE
        }
    }
}
