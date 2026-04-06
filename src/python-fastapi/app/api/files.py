import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.config import DEFAULT_CONTAINER, DEFAULT_FOLDER
from app.services.blob import download_blob_sync, list_blobs_sync

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/files")
async def list_files(request: Request, container: str = DEFAULT_CONTAINER, folder: str = DEFAULT_FOLDER):
    blob_service_client = request.state.blob_service_client
    blobs = await asyncio.to_thread(list_blobs_sync, blob_service_client, container, folder)
    return {"files": blobs}


@router.get("/api/download")
async def download_file(
    request: Request,
    name: str,
    container: str = DEFAULT_CONTAINER,
    folder: str = DEFAULT_FOLDER,
):
    blob_service_client = request.state.blob_service_client
    result = await asyncio.to_thread(download_blob_sync, blob_service_client, name, container, folder)
    return Response(
        content=result["data"],
        media_type=result["content_type"],
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
