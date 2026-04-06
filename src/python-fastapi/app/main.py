import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TypedDict

import fastapi
from azure.storage.blob import BlobServiceClient
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import INITIAL_TRANSFER_SIZE, MAX_TRANSFER_SIZE
from app.dependencies import get_azure_credential

logger = logging.getLogger(__name__)


class State(TypedDict):
    blob_service_client: BlobServiceClient


@asynccontextmanager
async def lifespan(app: fastapi.FastAPI) -> AsyncIterator[State]:
    azure_storage_endpoint = os.environ.get("AZURE_STORAGE_ENDPOINT", "")
    if not azure_storage_endpoint:
        raise ValueError("AZURE_STORAGE_ENDPOINT environment variable is not set")
    azure_credential = await get_azure_credential()
    blob_service_client = BlobServiceClient(
        azure_storage_endpoint,
        credential=azure_credential,
        max_single_put_size=INITIAL_TRANSFER_SIZE,
        max_block_size=MAX_TRANSFER_SIZE,
    )
    yield {"blob_service_client": blob_service_client}
    blob_service_client.close()


def create_app(testing: bool = False):
    if not testing:
        from dotenv import load_dotenv

        load_dotenv(override=True)
        logging.basicConfig(level=logging.INFO)

    app = fastapi.FastAPI(title="Azure Blob Upload", lifespan=lifespan)

    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    from app.api.files import router as files_router
    from app.api.upload import router as upload_router

    app.include_router(files_router)
    app.include_router(upload_router)

    @app.get("/", response_class=HTMLResponse)
    async def index():
        index_path = static_dir / "index.html"
        return HTMLResponse(content=index_path.read_text())

    return app
