import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import DEFAULT_CONTAINER, DEFAULT_FOLDER, MAX_FILE_COUNT, MAX_FILE_SIZE
from app.services.blob import upload_file_sync
from app.utils import format_file_size

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/upload")
async def ws_upload(websocket: WebSocket):
    await websocket.accept()

    blob_service_client = websocket.state.blob_service_client
    if blob_service_client is None:
        await websocket.send_json({"type": "error", "error": "Blob storage not configured."})
        await websocket.close()
        return

    try:
        msg = await websocket.receive_json()
        if msg.get("type") != "start":
            await websocket.send_json({"type": "error", "error": "Expected start message."})
            await websocket.close()
            return

        await _handle_upload_session(websocket, blob_service_client, msg)
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception:
        logger.exception("WebSocket error")


async def _handle_upload_session(websocket, blob_client, start_msg):
    files_meta = start_msg.get("files", [])
    folder = start_msg.get("folder", DEFAULT_FOLDER)
    container = start_msg.get("container", DEFAULT_CONTAINER)

    if len(files_meta) > MAX_FILE_COUNT:
        await websocket.send_json(
            {
                "type": "error",
                "error": f"You can upload a maximum of {MAX_FILE_COUNT} files.",
            }
        )
        return

    await websocket.send_json({"type": "ack", "file_count": len(files_meta)})

    results = []

    for _meta in files_meta:
        # Wait for file_start message
        msg = await websocket.receive_json()
        if msg.get("type") != "file_start":
            await websocket.send_json({"type": "error", "error": "Expected file_start message."})
            return

        file_name = msg["name"]
        content_type = msg.get("content_type", "application/octet-stream")

        # Receive binary chunks until file_end
        chunks = []
        while True:
            data = await websocket.receive()
            if "text" in data:
                text_msg = json.loads(data["text"])
                if text_msg.get("type") == "file_end":
                    break
            elif "bytes" in data:
                chunks.append(data["bytes"])

        content = b"".join(chunks)
        actual_size = len(content)

        if actual_size > MAX_FILE_SIZE:
            error_msg = f"File {file_name} exceeds the maximum allowed size of {format_file_size(MAX_FILE_SIZE)}."
            await websocket.send_json({"type": "file_error", "file": file_name, "error": error_msg})
            results.append({"name": file_name, "error": error_msg})
            continue

        await websocket.send_json(
            {
                "type": "progress",
                "file": file_name,
                "progress": 0,
                "state": "uploading",
            }
        )

        # Upload to blob storage with progress forwarding over WebSocket
        progress_queue = asyncio.Queue()

        try:
            upload_future = asyncio.ensure_future(
                asyncio.to_thread(
                    upload_file_sync,
                    blob_client,
                    content,
                    file_name,
                    content_type,
                    actual_size,
                    container,
                    folder,
                    progress_queue,
                )
            )

            # Forward progress events to WebSocket while upload runs
            while not upload_future.done():
                try:
                    event = await asyncio.wait_for(progress_queue.get(), timeout=0.2)
                    await websocket.send_json(event)
                except TimeoutError:
                    continue

            # Drain remaining progress events
            while not progress_queue.empty():
                event = progress_queue.get_nowait()
                await websocket.send_json(event)

            url = upload_future.result()

            await websocket.send_json(
                {
                    "type": "uploaded",
                    "file": file_name,
                    "progress": 100,
                    "state": "uploaded",
                    "url": url,
                }
            )
            results.append(
                {
                    "name": file_name,
                    "url": url,
                    "size": actual_size,
                    "content_type": content_type,
                }
            )
        except Exception as e:
            logger.exception("Upload failed for %s", file_name)
            error_msg = f"Error uploading file {file_name}: {e}"
            await websocket.send_json({"type": "file_error", "file": file_name, "error": error_msg})
            results.append({"name": file_name, "error": error_msg})

    await websocket.send_json({"type": "complete", "results": results})
