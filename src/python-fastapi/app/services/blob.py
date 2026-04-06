import asyncio

from azure.storage.blob import BlobServiceClient, ContentSettings

from app.config import (
    MAX_CONCURRENCY,
)


def list_blobs_sync(
    client: BlobServiceClient,
    container: str,
    folder: str,
) -> list[dict]:
    """List blobs in a container/folder (synchronous, runs in thread)."""
    container_client = client.get_container_client(container)
    if not container_client.exists():
        return []

    prefix = f"{folder}/" if folder else ""
    blobs = []
    for blob in container_client.list_blobs(name_starts_with=prefix):
        blob_client = container_client.get_blob_client(blob.name)
        blobs.append(
            {
                "name": blob.name.removeprefix(prefix),
                "size": blob.size,
                "content_type": blob.content_settings.content_type if blob.content_settings else "",
                "last_modified": blob.last_modified.isoformat() if blob.last_modified else "",
                "url": blob_client.url,
            }
        )
    return blobs


def download_blob_sync(
    client: BlobServiceClient,
    file_name: str,
    container: str,
    folder: str,
) -> dict:
    """Download a blob from Azure Blob Storage (synchronous, runs in thread)."""
    container_client = client.get_container_client(container)
    blob_name = f"{folder}/{file_name}" if folder else file_name
    blob_client = container_client.get_blob_client(blob_name)
    download = blob_client.download_blob()
    content_type = download.properties.content_settings.content_type or "application/octet-stream"
    return {"data": download.readall(), "content_type": content_type}


def upload_file_sync(
    client: BlobServiceClient,
    file_content: bytes,
    file_name: str,
    content_type: str,
    file_size: int,
    container: str,
    folder: str,
    progress_queue: asyncio.Queue,
) -> str:
    """Upload a file to Azure Blob Storage (synchronous, runs in thread)."""
    container_client = client.get_container_client(container)

    if not container_client.exists():
        container_client.create_container()

    blob_name = f"{folder}/{file_name}"
    blob_client = container_client.get_blob_client(blob_name)

    def progress_hook(bytes_transferred: int, _total: int | None = None):
        if file_size > 0:
            progress = round(bytes_transferred / file_size * 100, 1)
        else:
            progress = 100.0
        try:
            progress_queue.put_nowait(
                {"type": "progress", "file": file_name, "progress": progress, "state": "uploading"}
            )
        except asyncio.QueueFull:
            pass

    blob_client.upload_blob(
        file_content,
        overwrite=True,
        content_settings=ContentSettings(content_type=content_type),
        max_concurrency=MAX_CONCURRENCY,
        progress_hook=progress_hook,
    )

    return blob_client.url
