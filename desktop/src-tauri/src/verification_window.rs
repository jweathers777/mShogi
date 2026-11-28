//! Window sizes used by the verification host and its native menu.
use super::VerificationState;
use tauri::{
    AppHandle, LogicalSize, Manager, Wry,
    menu::{MenuItem, Submenu},
};

struct Preset {
    id: &'static str,
    name: &'static str,
    width: u32,
    height: u32,
}

const PRESETS: [Preset; 4] = [
    Preset {
        id: "mshogi-verification-window-size-minimum",
        name: "minimum",
        width: 760,
        height: 650,
    },
    Preset {
        id: "mshogi-verification-window-size-narrow",
        name: "narrow",
        width: 960,
        height: 720,
    },
    Preset {
        id: "mshogi-verification-window-size-tall",
        name: "tall inspection",
        width: 960,
        height: 1000,
    },
    Preset {
        id: "mshogi-verification-window-size-default",
        name: "default",
        width: 1180,
        height: 820,
    },
];

pub(super) fn menu(app: &AppHandle) -> tauri::Result<Submenu<Wry>> {
    let menu = Submenu::new(app, "Verification window size", true)?;
    for preset in &PRESETS {
        let label = format!(
            "{} × {} logical content ({})",
            preset.width, preset.height, preset.name
        );
        menu.append(&MenuItem::with_id(
            app,
            preset.id,
            label,
            true,
            None::<&str>,
        )?)?;
    }
    Ok(menu)
}

fn verification_window_size(menu_id: &str) -> Option<LogicalSize<f64>> {
    let preset = PRESETS.iter().find(|preset| preset.id == menu_id)?;
    Some(LogicalSize::new(preset.width.into(), preset.height.into()))
}

pub(super) fn handle_menu(app: &AppHandle, menu_id: &str) -> bool {
    let Some(size) = verification_window_size(menu_id) else {
        return false;
    };
    if let Err(error) = resize(app, size) {
        eprintln!("Verification window size failed: {error}");
    }
    true
}

fn verification_window_title(
    fixture: &str,
    size: tauri::LogicalSize<f64>,
    frame: tauri::LogicalSize<f64>,
) -> String {
    format!(
        "mShogi Verification — {fixture} (test state) — content {:.1} × {:.1} logical · frame {:.1} × {:.1} logical",
        size.width, size.height, frame.width, frame.height
    )
}
pub(super) fn update_title(app: &AppHandle) -> tauri::Result<()> {
    if let (Some(verification), Some(window)) = (
        app.try_state::<VerificationState>(),
        app.get_webview_window("main"),
    ) {
        // Report actual content dimensions, including OS constraints and DPI.
        let size = window
            .inner_size()?
            .to_logical::<f64>(window.scale_factor()?);
        let frame = window
            .outer_size()?
            .to_logical::<f64>(window.scale_factor()?);
        window.set_title(&verification_window_title(
            &verification.fixture,
            size,
            frame,
        ))?;
    }
    Ok(())
}
fn resize(app: &AppHandle, size: tauri::LogicalSize<f64>) -> Result<(), String> {
    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "Verification window unavailable".to_string())?;
    window
        .set_fullscreen(false)
        .map_err(|error| error.to_string())?;
    window.unmaximize().map_err(|error| error.to_string())?;
    window.set_size(size).map_err(|error| error.to_string())?;
    // A subsequent Resized event updates this after deferred OS changes.
    update_title(app).map_err(|error| error.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn verification_size_title_reports_measured_content_and_preserves_fixture_identity() {
        let physical = tauri::PhysicalSize::new(1520_u32, 1300_u32);
        let measured = physical.to_logical::<f64>(2.0);
        assert_eq!(
            verification_window_size("mshogi-verification-window-size-minimum"),
            Some(measured)
        );
        assert_eq!(
            verification_window_size("mshogi-verification-window-size-default"),
            Some(tauri::LogicalSize::new(1180.0, 820.0))
        );
        assert_eq!(
            verification_window_size("mshogi-verification-window-size-narrow"),
            Some(tauri::LogicalSize::new(960.0, 720.0))
        );
        assert_eq!(
            verification_window_size("mshogi-verification-window-size-tall"),
            Some(tauri::LogicalSize::new(960.0, 1000.0))
        );
        assert_eq!(verification_window_size("mshogi-quit"), None);
        assert_eq!(
            verification_window_title("synthetic", measured, tauri::LogicalSize::new(760.0, 678.0)),
            "mShogi Verification — synthetic (test state) — content 760.0 × 650.0 logical · frame 760.0 × 678.0 logical"
        );
        let constrained = tauri::LogicalSize::new(1000.0, 700.0);
        assert!(
            verification_window_title("claim", constrained, tauri::LogicalSize::new(1000.0, 728.0))
                .contains("content 1000.0 × 700.0 logical · frame 1000.0 × 728.0 logical")
        );
    }
}
