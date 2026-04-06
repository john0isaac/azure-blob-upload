# Azure Blob Storage File Uploader — Python (FastAPI)

A FastAPI backend with a plain HTML/CSS/JavaScript frontend for uploading and managing files in Azure Blob Storage. Supports multiple file uploads with real-time progress tracking via WebSocket, file listing, download, and URL copying.

## Prerequisites

- [Python 3.12+](https://www.python.org/downloads/)
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- An Azure Storage account with blob access (or [Azure Developer CLI](https://aka.ms/azd-install) to provision one)

## Project Structure

```txt
src/python-fastapi/
├── app/
│   ├── api/
│   │   ├── files.py          # REST endpoints (list files, download)
│   │   └── upload.py         # WebSocket endpoint (file upload with progress)
│   ├── services/
│   │   └── blob.py           # Azure Blob Storage operations (list, download, upload)
│   ├── static/
│   │   ├── css/app.css       # Upload table styles
│   │   ├── js/upload.js      # Client-side upload, progress, file listing
│   │   └── index.html        # Main page
│   ├── config.py             # Environment-based settings & constants
│   ├── dependencies.py       # FastAPI dependency injection (credentials)
│   ├── main.py               # App factory, lifespan, static files, routing
│   └── utils.py              # Utility functions
├── tests/
│   ├── test_api.py           # API endpoint tests
│   └── test_services.py      # Service & utility unit tests
├── pyproject.toml            # Project config, dependencies, tool settings
└── startup.sh                # Uvicorn startup script for Azure App Service
```

## Installation

```bash
cd src/python-fastapi
uv sync --all-groups
```

This installs both runtime and dev dependencies into a `.venv` virtual environment.

## Configuration

Set the required environment variable:

```bash
export AZURE_STORAGE_ENDPOINT="https://<your-storage-account>.blob.core.windows.net"
```

| Variable                 | Description                                          | Required |
|--------------------------|------------------------------------------------------|----------|
| `AZURE_STORAGE_ENDPOINT` | The blob endpoint URL of your Azure Storage account. | Yes      |

Authentication uses `ChainedTokenCredential` which tries (in order): Azure CLI, Azure Developer CLI, and Managed Identity. No connection strings needed.

### Configurable Constants (`app/config.py`)

| Constant               | Default            | Description                                   |
|------------------------|--------------------|-----------------------------------------------|
| `MAX_FILE_SIZE`        | 2 GiB              | Maximum allowed file size per upload.         |
| `MAX_FILE_COUNT`       | 5                  | Maximum number of files per request.          |
| `MAX_CONCURRENCY`      | 2                  | Concurrent transfer operations to blob.       |
| `INITIAL_TRANSFER_SIZE`| 4 MiB              | Initial upload chunk size.                    |
| `MAX_TRANSFER_SIZE`    | 4 MiB              | Maximum upload chunk size.                    |
| `DEFAULT_CONTAINER`    | `"uploads"`        | Default blob container name.                  |
| `DEFAULT_FOLDER`       | `"default"`        | Default folder prefix inside the container.   |

## Run Locally

```bash
cd src/python-fastapi
uv run uvicorn "app.main:create_app" --factory --host 0.0.0.0 --port 8000 --reload
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

## Run Tests

```bash
uv run pytest tests/ -v
```

With coverage:

```bash
uv run pytest tests/ -v --cov=app --cov-report=term-missing
```

## Lint & Format

```bash
uv run ruff check app/ tests/
uv run ruff format app/ tests/
```

## Deploy to Azure

Using [Azure Developer CLI](https://aka.ms/azd-install) from the repo root:

```bash
azd env set AZURE_FRAMEWORK python
azd up
```

This provisions an App Service and Storage Account, configures the `AZURE_STORAGE_ENDPOINT` app setting, and deploys the app using the `startup.sh` Uvicorn entrypoint.

## Architecture

- **Backend**: FastAPI with async endpoints. File uploads are handled via a WebSocket at `/ws/upload`, with blob writes running in a thread pool (`asyncio.to_thread`). File listing (`GET /api/files`) and downloading (`GET /api/download`) are REST endpoints.
- **WebSocket Progress**: A progress callback pushes events to an in-memory `asyncio.Queue`, which the WebSocket handler polls and forwards to the browser in real time.
- **Frontend**: Plain HTML + Bootstrap 5 with vanilla JavaScript. On page load, existing files are fetched and displayed with preview, copy URL, and download buttons. Uploads use a WebSocket connection with 64 KB binary chunks and a live progress bar.
- **Dependency Injection**: `BlobServiceClient` is created once during the app lifespan and shared across requests via FastAPI's state.
