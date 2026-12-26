# Network Packets Analyser

A React JSX frontend and Python backend for visualizing packet metadata on systems and networks you are authorized to monitor.

The dashboard starts paused in demo mode by default so the Start and Pause buttons behave predictably. Use Start Capture to begin demo traffic, then switch to live capture from the dashboard when you are ready.

## What it does

- Shows inbound, outbound, and internal traffic trends.
- Summarizes protocol mix, top talkers, and recent packet headers.
- Falls back to a demo stream when live packet capture is unavailable.
- Avoids payload inspection and focuses on safe metadata visibility.

## Stack

- Frontend: React + Vite
- Backend: Starlette ASGI app
- Packet capture: Scapy when available

## Backend setup

```powershell
cd "C:\path\to\network packages analysiser"
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python backend\serve.py
```

The API starts on `http://127.0.0.1:8000`.

If you are already inside the `backend` folder, use:

```powershell
python -m pip install -r requirements.txt
python serve.py
```

If `python` is not on your PATH, replace it with `py`.

The import path must match your current folder:

- From the project root, `backend.app:app` works.
- From inside `backend`, use `app:app`.
- Running `backend.app:app` while you are already inside `backend` raises `ModuleNotFoundError: No module named 'backend'`.

If you prefer launching Uvicorn directly, these are the correct equivalents:

```powershell
# From the project root
python -m uvicorn backend.app:app --reload

# From inside the backend folder
python -m uvicorn app:app --reload
```

If Windows Application Control blocks compiled Python extensions on your machine, this project now avoids FastAPI and `psutil` during normal startup. Reinstalling from `requirements.txt` keeps the demo-mode backend on a pure-Python dependency path.

## Frontend setup

```powershell
cd frontend
npm install
npm.cmd run dev
```

The dashboard starts on `http://127.0.0.1:5173`.

## Capture modes

- `Demo traffic` is the default. It keeps the dashboard populated even when packet-capture drivers are missing.
- The backend starts in a paused state, so use the Start button in the dashboard first.
- `Live capture` can be enabled from the dashboard or by setting `PACKET_ANALYSER_MODE=live` before starting the backend.
- If live capture shows no packets on Windows, run the backend shell as Administrator and install Npcap.

## Live capture notes

- On Windows, real packet sniffing usually requires Administrator privileges.
- Install Npcap if Scapy cannot access your network interfaces.
- Set `PACKET_ANALYSER_MODE=demo` if you want to force demo traffic.
- Set `PACKET_ANALYSER_MODE=live` if you want the backend to prefer real packet capture on startup.

## Safety

Use this only on devices, labs, and networks that you own or have explicit permission to assess. This starter app is designed for defensive visibility and does not decode payload contents.
