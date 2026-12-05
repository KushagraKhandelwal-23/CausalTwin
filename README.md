# CausalTwin

An offline hackathon prototype for a simulated bread packaging line. A bagger
slowdown makes bread accumulate. The twin compares candidate upstream speed
adjustments and recommends the smallest one that meets a jam-risk target and
a minimum throughput.

## Run in VS Code on Windows

Open this folder in VS Code. The folder you open must contain
`requirements.txt`, `backend`, and `frontend`. Use Python 3.12 or 3.13 and
install the Python extension by Microsoft if you want editor and debugger
integration. The following commands go in VS Code's PowerShell terminal:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Press Ctrl+C in the terminal to stop the server.
For F5 debugging, install the Microsoft Python Debugger extension, select the
.venv interpreter, and choose **CausalTwin local server**. Use either F5 or the
terminal server so the chosen port is available. If port 8000 is busy, run the
terminal command with `--port 8001` and open http://127.0.0.1:8001.

The install requires internet access for Python packages. Dashboard operation
requires no cloud account, JavaScript package manager, or external assets.
API documentation is at /docs. The Swagger UI may require internet access
for its assets.

## Flowchart

```mermaid
flowchart TD
    A["Synthetic plant"] --> B["Telemetry and event CSVs"]
    B --> C["Join records by run and minute"]
    C --> D["Fit lagged equations on training batches"]
    D --> E["Update causal graph and edge evidence"]
    D --> F["Compare baseline with speed interventions"]
    F --> G["Search 0 to 20 percent reductions"]
    G --> H["Smallest feasible change and explanation"]
    E --> I["FastAPI dashboard"]
    H --> I
    C --> J["Evaluate on 30 unseen plant runs"]
    J --> I
```

## Files

| Path | Purpose |
| --- | --- |
| backend/main.py | FastAPI endpoints, parameter validation, and frontend hosting |
| backend/plant.py | Seeded synthetic dataset generator and holdout reference simulator |
| backend/engine.py | CSV ingestion, causal model fitting, forecasting, search, bootstrap, and holdout validation |
| backend/__init__.py | Python package marker |
| frontend/index.html | Dashboard controls and panels |
| frontend/styles.css | Responsive dashboard styling |
| frontend/dashboard.js | API calls, charts, graph, replay, and form handling |
| data/telemetry.csv | Timestamped by run and simulation minute, 2,880 rows |
| data/events.csv | Slowdowns, randomized tests, and synthetic jam events |
| requirements.txt | Pinned Python dependencies |
| .vscode/settings.json | Project interpreter default |
| .vscode/launch.json | Optional F5 server configuration |

## Demo sequence

1. Open the dashboard at the default state. Under a 25% risk target and a
   62 loaves/min floor, the fit on 90 training runs recommends 3%. The 2%
   reduction leaves the minute-five risk above the target.
2. Set the speed reduction field to 3 and click **Run simulation** to show
   that recommendation on the chart. Try 2 for comparison.
3. Click **Simulate +2 A sensor bias**. The displayed current moves while
   the fitted risk remains the same because the sensor reading is downstream.
4. Click **Replay training updates** to see successive 30, 60, and 90-run
   graph estimates. Click **Replay slowdown** to watch a held-out incident.
5. Click **Use snapshot in forecast** during replay to use the current queue,
   infeed and capacity as a new scenario.

## Model and evaluation

The plant generator and learned engine are separate. The engine joins sensor
samples with jam events by run and minute. It fits a lagged queue transition,
a queue-to-current regression, and a logistic jam model. Candidate directions
come from the process design. Randomized synthetic speed trials provide
intervention evidence for the speed control. Graph updates refit weights and
re-estimate evidence on growing data prefixes. The dashboard uses precomputed
batch fits for a reproducible demo.

Each intervention sets the infeed value in the fitted equations. Paired
forecasts use the same shock draws, and a speed grid is searched in 1-point
increments under a throughput floor and a risk limit at the ending minute.
Throughput is planned average output given the modeled queue, infeed, and bagger
capacity. The simplified model does not simulate downtime after a jam.
A 90% episode bootstrap interval reflects rough model-fit uncertainty for
the selected effect under this simulator, using 20 resamples. The search
uses point estimates. Holdout MAE compares probabilities to expectations
from the synthetic plant on 30 unseen runs, including paired 10% interventions.
These results describe simulation performance. The demo is advisory.

Data are bundled. To regenerate the same two CSVs, stop the server and run:

```powershell
.\.venv\Scripts\python.exe -m backend.plant
```
