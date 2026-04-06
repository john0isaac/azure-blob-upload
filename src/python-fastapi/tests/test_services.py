import asyncio
from unittest.mock import MagicMock

import pytest

from app.utils import format_file_size


class TestFormatFileSize:
    def test_bytes(self):
        assert format_file_size(500) == "500 bytes"

    def test_zero_bytes(self):
        assert format_file_size(0) == "0 bytes"

    def test_kilobytes(self):
        result = format_file_size(2048)
        assert "KB" in result
        assert "2.00" in result

    def test_megabytes(self):
        result = format_file_size(5 * 1024 * 1024)
        assert "MB" in result
        assert "5.00" in result

    def test_gigabytes(self):
        result = format_file_size(2 * 1024 * 1024 * 1024)
        assert "GB" in result
        assert "2.00" in result


class TestGetAzureCredential:
    @pytest.mark.anyio
    async def test_returns_chained_credential(self):
        from azure.identity import ChainedTokenCredential

        from app.dependencies import get_azure_credential

        credential = await get_azure_credential()
        assert isinstance(credential, ChainedTokenCredential)


class TestUploadFileSync:
    def test_calls_blob_upload(self):
        from app.services.blob import upload_file_sync

        mock_client = MagicMock()
        mock_container = MagicMock()
        mock_blob = MagicMock()
        mock_blob.url = "https://storage.blob.core.windows.net/uploads/default/test.txt"
        mock_client.get_container_client.return_value = mock_container
        mock_container.exists.return_value = True
        mock_container.get_blob_client.return_value = mock_blob

        queue = asyncio.Queue()
        url = upload_file_sync(
            client=mock_client,
            file_content=b"hello",
            file_name="test.txt",
            content_type="text/plain",
            file_size=5,
            container="uploads",
            folder="default",
            progress_queue=queue,
        )

        assert url == mock_blob.url
        mock_blob.upload_blob.assert_called_once()
        mock_container.get_blob_client.assert_called_with("default/test.txt")

    def test_creates_container_if_missing(self):
        from app.services.blob import upload_file_sync

        mock_client = MagicMock()
        mock_container = MagicMock()
        mock_blob = MagicMock()
        mock_blob.url = "https://example.com/blob"
        mock_client.get_container_client.return_value = mock_container
        mock_container.exists.return_value = False
        mock_container.get_blob_client.return_value = mock_blob

        queue = asyncio.Queue()
        upload_file_sync(
            client=mock_client,
            file_content=b"data",
            file_name="file.bin",
            content_type="application/octet-stream",
            file_size=4,
            container="my-container",
            folder="folder",
            progress_queue=queue,
        )

        mock_container.create_container.assert_called_once()
