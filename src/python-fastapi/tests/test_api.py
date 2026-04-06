from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    mock_blob = MagicMock()
    with TestClient(app) as c:
        app.state.blob_service_client = mock_blob
        yield c, mock_blob


def test_index_returns_html(client):
    c, _ = client
    response = c.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Azure Blob Storage File Uploader" in response.text


def test_ws_upload_success(client):
    c, _ = client
    mock_url = "https://storage.blob.core.windows.net/uploads/default/test.txt"

    with patch("app.api.upload.upload_file_sync", return_value=mock_url):
        with c.websocket_connect("/ws/upload") as ws:
            ws.send_json(
                {
                    "type": "start",
                    "files": [{"name": "test.txt", "size": 11, "content_type": "text/plain"}],
                }
            )
            msg = ws.receive_json()
            assert msg["type"] == "ack"
            assert msg["file_count"] == 1

            ws.send_json(
                {
                    "type": "file_start",
                    "name": "test.txt",
                    "size": 11,
                    "content_type": "text/plain",
                }
            )
            ws.send_bytes(b"hello world")
            ws.send_json({"type": "file_end", "name": "test.txt"})

            # Receive progress and uploaded messages
            messages = []
            while True:
                msg = ws.receive_json()
                messages.append(msg)
                if msg["type"] == "complete":
                    break

            uploaded_msgs = [m for m in messages if m["type"] == "uploaded"]
            assert len(uploaded_msgs) == 1
            assert uploaded_msgs[0]["url"] == mock_url

            complete_msg = messages[-1]
            assert complete_msg["type"] == "complete"
            assert len(complete_msg["results"]) == 1
            assert complete_msg["results"][0]["name"] == "test.txt"


def test_ws_upload_exceeds_max_file_count(client):
    c, _ = client
    with c.websocket_connect("/ws/upload") as ws:
        ws.send_json(
            {
                "type": "start",
                "files": [{"name": f"file{i}.txt", "size": 5} for i in range(6)],
            }
        )
        msg = ws.receive_json()
        assert msg["type"] == "error"
        assert "maximum of 5" in msg["error"]


def test_ws_upload_file_too_large(client):
    c, _ = client
    with patch("app.api.upload.MAX_FILE_SIZE", 10):
        with c.websocket_connect("/ws/upload") as ws:
            ws.send_json(
                {
                    "type": "start",
                    "files": [{"name": "big.txt", "size": 100, "content_type": "text/plain"}],
                }
            )
            msg = ws.receive_json()
            assert msg["type"] == "ack"

            ws.send_json({"type": "file_start", "name": "big.txt", "size": 100, "content_type": "text/plain"})
            ws.send_bytes(b"x" * 100)
            ws.send_json({"type": "file_end", "name": "big.txt"})

            messages = []
            while True:
                msg = ws.receive_json()
                messages.append(msg)
                if msg["type"] == "complete":
                    break

            error_msgs = [m for m in messages if m["type"] == "file_error"]
            assert len(error_msgs) == 1
            assert "exceeds" in error_msgs[0]["error"]


def test_ws_upload_blob_failure(client):
    c, _ = client
    with patch("app.api.upload.upload_file_sync", side_effect=Exception("Connection refused")):
        with c.websocket_connect("/ws/upload") as ws:
            ws.send_json(
                {
                    "type": "start",
                    "files": [{"name": "fail.txt", "size": 4, "content_type": "text/plain"}],
                }
            )
            msg = ws.receive_json()
            assert msg["type"] == "ack"

            ws.send_json({"type": "file_start", "name": "fail.txt", "size": 4, "content_type": "text/plain"})
            ws.send_bytes(b"data")
            ws.send_json({"type": "file_end", "name": "fail.txt"})

            messages = []
            while True:
                msg = ws.receive_json()
                messages.append(msg)
                if msg["type"] == "complete":
                    break

            error_msgs = [m for m in messages if m["type"] == "file_error"]
            assert len(error_msgs) == 1
            assert "Connection refused" in error_msgs[0]["error"]


def test_ws_no_blob_configured():
    with TestClient(app) as c:
        app.state.blob_service_client = None
        with c.websocket_connect("/ws/upload") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "error"
            assert "not configured" in msg["error"]


def test_static_css_served(client):
    c, _ = client
    response = c.get("/static/css/app.css")
    assert response.status_code == 200
    assert "upload-table" in response.text


def test_static_js_served(client):
    c, _ = client
    response = c.get("/static/js/upload.js")
    assert response.status_code == 200
    assert "handleFileUpload" in response.text
