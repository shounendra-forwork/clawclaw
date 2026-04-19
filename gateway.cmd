@echo off
rem OpenClaw Gateway (v2026.4.11)
set "TMPDIR=C:\Users\DELL\AppData\Local\Temp"
set "OPENCLAW_GATEWAY_PORT=18789"
set "OPENCLAW_SYSTEMD_UNIT=openclaw-gateway.service"
set "OPENCLAW_WINDOWS_TASK_NAME=OpenClaw Gateway"
set "OPENCLAW_SERVICE_MARKER=openclaw"
set "OPENCLAW_SERVICE_KIND=gateway"
set "OPENCLAW_SERVICE_VERSION=2026.4.11"
"C:\Program Files\nodejs\node.exe" C:\Users\DELL\AppData\Roaming\npm\node_modules\openclaw\dist\index.js gateway --port 18789
