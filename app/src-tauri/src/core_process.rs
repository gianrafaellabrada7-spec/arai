//! Starts ARAI Core and makes sure it never outlives the app.

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};
use tokio::sync::watch;

const START_TIMEOUT: Duration = Duration::from_secs(60);
const STOP_TIMEOUT: Duration = Duration::from_secs(8);

#[derive(Clone, Serialize)]
pub struct Connection {
    port: u16,
    token: String,
}

#[derive(Clone)]
enum Status {
    Starting,
    Ready(Connection),
    Failed(String),
}

pub struct CoreProcess {
    child: Mutex<Option<(Child, ChildStdin)>>,
    status: watch::Receiver<Status>,
}

fn new_token() -> Result<String, String> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).map_err(|error| error.to_string())?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}

fn command(app: &AppHandle) -> Result<Command, String> {
    if cfg!(debug_assertions) {
        let project = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../core");
        let mut command = Command::new("uv");
        command.arg("run").arg("--project").arg(project);
        command.args(["python", "-m", "arai", "--development"]);
        return Ok(command);
    }
    let name = if cfg!(windows) { "arai-core.exe" } else { "arai-core" };
    let folder = app.path().resource_dir().map_err(|error| error.to_string())?;
    Ok(Command::new(folder.join("core").join(name)))
}

impl CoreProcess {
    pub fn start(app: &AppHandle) -> Self {
        let (sender, status) = watch::channel(Status::Starting);
        let child = match Self::spawn(app, sender.clone()) {
            Ok(parts) => Some(parts),
            Err(error) => {
                sender.send_replace(Status::Failed(format!("ARAI Core didn't start: {error}")));
                None
            }
        };
        Self { child: Mutex::new(child), status }
    }

    fn spawn(
        app: &AppHandle,
        sender: watch::Sender<Status>,
    ) -> Result<(Child, ChildStdin), String> {
        let token = new_token()?;
        let mut command = command(app)?;
        command
            .env("ARAI_TOKEN", &token)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(if cfg!(debug_assertions) { Stdio::inherit() } else { Stdio::null() });
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            command.creation_flags(CREATE_NO_WINDOW);
        }
        let mut child = command.spawn().map_err(|error| error.to_string())?;
        let stdin = child.stdin.take().ok_or("no input pipe")?;
        let stdout = child.stdout.take().ok_or("no output pipe")?;
        let app = app.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                let port = line
                    .strip_prefix("ARAI_READY ")
                    .and_then(|json| serde_json::from_str::<serde_json::Value>(json).ok())
                    .and_then(|value| value["port"].as_u64())
                    .and_then(|port| u16::try_from(port).ok());
                if let Some(port) = port {
                    let connection = Connection { port, token: token.clone() };
                    sender.send_replace(Status::Ready(connection));
                }
            }
            let message = "ARAI Core stopped. Quit ARAI from the tray and open it again.";
            sender.send_replace(Status::Failed(message.into()));
            let _ = app.emit("core-stopped", message);
        });
        Ok((child, stdin))
    }

    /// Closing its input asks ARAI Core to finish; it is ended by force only if it hangs.
    pub fn stop(&self) {
        let Some((mut child, stdin)) = self.child.lock().ok().and_then(|mut held| held.take())
        else {
            return;
        };
        drop(stdin);
        let deadline = Instant::now() + STOP_TIMEOUT;
        while Instant::now() < deadline {
            if !matches!(child.try_wait(), Ok(None)) {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

#[tauri::command]
pub async fn core_connection(app: AppHandle) -> Result<Connection, String> {
    let mut status = app.state::<CoreProcess>().status.clone();
    let settled = status.wait_for(|status| !matches!(status, Status::Starting));
    let outcome = tokio::time::timeout(START_TIMEOUT, settled).await;
    match outcome {
        Ok(Ok(status)) => match &*status {
            Status::Ready(connection) => Ok(connection.clone()),
            Status::Failed(message) => Err(message.clone()),
            Status::Starting => Err("ARAI Core is still starting.".into()),
        },
        _ => Err("ARAI Core is taking too long to start.".into()),
    }
}
