#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod core_process;

use core_process::{core_connection, CoreProcess};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::webview::{PermissionKind, PermissionResponse};
use tauri::{AppHandle, Emitter, Manager, RunEvent, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};

const COMPACT_SHORTCUT: &str = "Ctrl+Shift+Space";
const TALK_SHORTCUT: &str = "Ctrl+Alt+A";
const STOP_SHORTCUT: &str = "Ctrl+Shift+F12";

fn show(app: &AppHandle, label: &str) {
    if let Some(window) = app.get_webview_window(label) {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn is_visible(app: &AppHandle, label: &str) -> bool {
    app.get_webview_window(label).is_some_and(|window| {
        window.is_visible().unwrap_or(false) && !window.is_minimized().unwrap_or(false)
    })
}

#[tauri::command]
fn show_window(app: AppHandle, label: String) {
    show(&app, &label);
}

#[tauri::command]
fn hide_compact(app: AppHandle) {
    if let Some(window) = app.get_webview_window("compact") {
        let _ = window.hide();
    }
}

/// The same as closing the dashboard: it stays in the tray, and lets go of the camera.
#[tauri::command]
fn hide_dashboard(app: AppHandle) {
    if let Some(window) = app.get_webview_window("dashboard") {
        let _ = window.hide();
        let _ = window.emit_to("dashboard", "dashboard-hidden", ());
    }
}

/// Leave ARAI's own windows out of a picture of the screen, so it shows what is behind them.
#[tauri::command]
fn leave_out_of_pictures(app: AppHandle, on: bool) {
    for window in app.webview_windows().values() {
        let _ = window.set_content_protected(on);
    }
}

/// Bring up the small window if a request for approval would otherwise go unseen.
#[tauri::command]
fn need_attention(app: AppHandle) {
    if !is_visible(&app, "dashboard") && !is_visible(&app, "compact") {
        if let Some(window) = app.get_webview_window("compact") {
            let _ = window.show();
        }
    }
}

fn toggle_compact(app: &AppHandle) {
    if is_visible(app, "compact") {
        hide_compact(app.clone());
    } else {
        show(app, "compact");
    }
}

fn set_up_shortcuts(app: &AppHandle) {
    let shortcuts = app.global_shortcut();
    let compact = shortcuts.on_shortcut(COMPACT_SHORTCUT, |app, _, event| {
        if event.state == ShortcutState::Pressed {
            toggle_compact(app);
        }
    });
    let talk = shortcuts.on_shortcut(TALK_SHORTCUT, |app, _, event| {
        let name = match event.state {
            ShortcutState::Pressed => "talk-down",
            ShortcutState::Released => "talk-up",
        };
        let _ = app.emit_to("dashboard", name, ());
    });
    let stop = shortcuts.on_shortcut(STOP_SHORTCUT, |app, _, event| {
        if event.state == ShortcutState::Pressed {
            let _ = app.emit("stop-everything", ());
        }
    });
    // Another app may own a shortcut. The tray menu and buttons still work.
    for problem in [compact.err(), talk.err(), stop.err()].into_iter().flatten() {
        eprintln!("A keyboard shortcut is unavailable: {problem}");
    }
}

fn set_up_tray(app: &tauri::App) -> tauri::Result<()> {
    let menu = Menu::with_items(
        app,
        &[
            &MenuItem::with_id(app, "dashboard", "Open ARAI", true, None::<&str>)?,
            &MenuItem::with_id(app, "compact", "Compact window", true, None::<&str>)?,
            &MenuItem::with_id(app, "stop", "Stop what ARAI is doing", true, None::<&str>)?,
            &MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?,
        ],
    )?;
    let mut tray = TrayIconBuilder::new()
        .tooltip("ARAI")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "dashboard" => show(app, "dashboard"),
            "compact" => show(app, "compact"),
            "stop" => {
                let _ = app.emit("stop-everything", ());
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show(tray.app_handle(), "dashboard");
            }
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    Ok(())
}

fn main() {
    let app = tauri::Builder::default()
        // Must come first, so a second launch only brings up the first one.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app, "dashboard")))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            core_connection,
            show_window,
            hide_compact,
            hide_dashboard,
            need_attention,
            leave_out_of_pictures
        ])
        .setup(|app| {
            // Windows ask for ARAI Core as soon as they load, so it has to be there first.
            app.manage(CoreProcess::start(app.handle()));
            for config in &app.config().app.windows {
                WebviewWindowBuilder::from_config(app.handle(), config)?
                    .on_permission_request(|webview, kind| match kind {
                        // ARAI's own voice and camera settings are the question; this lets the answer count.
                        PermissionKind::Microphone | PermissionKind::Camera
                            if webview.label() == "dashboard" =>
                        {
                            PermissionResponse::Allow
                        }
                        _ => PermissionResponse::Deny,
                    })
                    .build()?;
            }
            set_up_tray(app)?;
            set_up_shortcuts(app.handle());
            Ok(())
        })
        .on_window_event(|window, event| {
            // Closing a window keeps ARAI in the tray. Quit is in the tray menu.
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
            // The camera must not keep running behind a window nobody can see.
            let gone = matches!(event, WindowEvent::CloseRequested { .. })
                || matches!(event, WindowEvent::Resized(_)) && window.is_minimized().unwrap_or(false);
            if gone && window.label() == "dashboard" {
                let _ = window.emit_to("dashboard", "dashboard-hidden", ());
            }
        })
        .build(tauri::generate_context!())
        .expect("ARAI could not start");
    app.run(|app, event| {
        if let RunEvent::Exit = event {
            app.state::<CoreProcess>().stop();
        }
    });
}
