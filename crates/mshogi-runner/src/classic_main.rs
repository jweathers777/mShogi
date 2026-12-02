//! `mshogi-classic internal-search`: the internal engine protocol in front of
//! the historical C++ engine (`mshogi-classic-engine` beside this executable).
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    if args != ["internal-search"] {
        eprintln!("usage: mshogi-classic internal-search");
        return ExitCode::from(2);
    }
    let engine = match std::env::current_exe() {
        Ok(path) => path.with_file_name(format!(
            "{}{}",
            mshogi_runner::classic::ENGINE_NAME,
            std::env::consts::EXE_SUFFIX
        )),
        Err(error) => {
            eprintln!("cannot locate the adapter executable: {error}");
            return ExitCode::FAILURE;
        }
    };
    let stdin = std::io::stdin();
    let stdout = std::io::stdout();
    match mshogi_runner::classic::serve(engine, vec![], stdin.lock(), stdout.lock()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("{error}");
            ExitCode::FAILURE
        }
    }
}
