# 1. A Tauri app with a separate Python service

ARAI is two programs. The desktop shell (Tauri, Rust and React) owns the windows, tray and
shortcuts. ARAI Core (Python) owns the brain, memory, permissions and activity log.

**Why.** Speech, vision and local models are best supported in Python, and the interface is best
built with web technology. Tauri uses the WebView2 that Windows already has, so ARAI doesn't ship a
second browser.

**What it costs.** Two languages to build, and an installer that carries Python and the Claude
program. The two halves talk over a WebSocket that only listens on this PC, accepts only ARAI's own
windows, and needs a random token made at each start. Closing the app closes Core, even after a
crash, because Core exits when its input closes.
