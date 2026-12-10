use std::{path::PathBuf, process::Command};

fn git(args: &[&str]) -> String {
    let output = Command::new("git").args(args).output().expect("run Git");
    assert!(output.status.success(), "Git failed: {args:?}");
    String::from_utf8(output.stdout).unwrap().trim().to_owned()
}

fn main() {
    println!("cargo:rerun-if-env-changed=MSHOGI_REVISION");
    // A container build from an exported commit names that commit.
    if let Ok(revision) = std::env::var("MSHOGI_REVISION") {
        assert!(
            revision.len() == 40 && revision.bytes().all(|b| b.is_ascii_hexdigit()),
            "MSHOGI_REVISION must be a full commit"
        );
        println!("cargo:rustc-env=ENGINE_REVISION={revision}");
        return;
    }
    // Stamp the compiled engine, not the checkout from which Python later runs.
    let head = git(&["rev-parse", "--git-path", "HEAD"]);
    println!("cargo:rerun-if-changed={head}");
    let head_text = std::fs::read_to_string(PathBuf::from(head)).unwrap();
    if let Some(branch) = head_text.trim().strip_prefix("ref: ") {
        println!(
            "cargo:rerun-if-changed={}",
            git(&["rev-parse", "--git-path", branch])
        );
    }
    for source in [
        "../../../crates/mshogi-core",
        "../../../crates/mshogi-search",
        "src",
        "Cargo.toml",
        "Cargo.lock",
        "build.rs",
    ] {
        println!("cargo:rerun-if-changed={source}");
    }
    let status = git(&[
        "status",
        "--porcelain",
        "--untracked-files=normal",
        "--",
        ".",
        "../../../crates/mshogi-core",
        "../../../crates/mshogi-search",
    ]);
    println!(
        "cargo:rustc-env=ENGINE_REVISION={}{}",
        git(&["rev-parse", "HEAD"]),
        if status.is_empty() { "" } else { "-dirty" }
    );
}
