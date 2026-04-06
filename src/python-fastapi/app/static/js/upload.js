const IMAGE_EXTENSIONS = new Set([".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"]);
const VIDEO_EXTENSIONS = new Set([".mp4", ".avi", ".mov", ".wmv"]);
const MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024; // 2 GiB
const CHUNK_SIZE = 64 * 1024; // 64 KB chunks over WebSocket

// Track uploaded files per section (persists across multiple uploads in same session)
const sectionFiles = {};

function getFileType(filename) {
    const ext = filename.substring(filename.lastIndexOf(".")).toLowerCase();
    if (IMAGE_EXTENSIONS.has(ext)) return "image";
    if (VIDEO_EXTENSIONS.has(ext)) return "video";
    return "file";
}

function formatFileSize(size) {
    if (size < 1024) return size + " bytes";
    if (size < 1024 * 1024) return (size / 1024).toFixed(2) + " KB";
    if (size < 1024 * 1024 * 1024) return (size / (1024 * 1024)).toFixed(2) + " MB";
    return (size / (1024 * 1024 * 1024)).toFixed(2) + " GB";
}

function triggerFileInput(sectionId) {
    document.getElementById(sectionId + "-input").click();
}

function handleFileUpload(input, sectionId) {
    const section = document.getElementById(sectionId);
    const maxFiles = parseInt(section.dataset.maxFiles, 10);
    const files = Array.from(input.files);
    const errorContainer = section.querySelector(".error-container");

    errorContainer.innerHTML = "";

    if (files.length === 0) return;

    if (files.length > maxFiles) {
        errorContainer.innerHTML = `<div class="alert alert-danger">You can upload a maximum of ${maxFiles} files.</div>`;
        input.value = "";
        return;
    }

    // Validate file sizes
    for (const file of files) {
        if (file.size > MAX_FILE_SIZE) {
            errorContainer.innerHTML = `<div class="alert alert-danger">File ${file.name} exceeds the maximum allowed size of ${formatFileSize(MAX_FILE_SIZE)}.</div>`;
            input.value = "";
            return;
        }
    }

    if (!sectionFiles[sectionId]) {
        sectionFiles[sectionId] = [];
    }

    // Add files to tracking with Preparing state
    const newFiles = files.map((file) => ({
        file: file,
        name: file.name,
        lastModified: new Date(file.lastModified).toLocaleString(),
        size: file.size,
        contentType: file.type || "application/octet-stream",
        url: "",
        progress: 0,
        state: "Preparing",
        error: "",
    }));

    sectionFiles[sectionId].push(...newFiles);
    renderTable(sectionId);

    // Open WebSocket
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${location.host}/ws/upload`);
    ws.binaryType = "arraybuffer";

    ws.onopen = function () {
        // Send start message with file metadata
        ws.send(JSON.stringify({
            type: "start",
            files: newFiles.map((f) => ({
                name: f.name,
                size: f.size,
                content_type: f.contentType,
            })),
        }));
    };

    ws.onmessage = function (event) {
        const data = JSON.parse(event.data);

        if (data.type === "error") {
            errorContainer.innerHTML = `<div class="alert alert-danger">${escapeHtml(data.error)}</div>`;
            ws.close();
            return;
        }

        if (data.type === "ack") {
            // Server acknowledged — start sending file data
            sendFiles(ws, newFiles, sectionId);
            return;
        }

        if (data.type === "complete") {
            if (sectionId === "single-upload" && data.results) {
                const successResult = data.results.find((r) => r.url);
                if (successResult) {
                    document.getElementById("single-url-input").value = successResult.url;
                }
            }
            sectionFiles[sectionId] = [];
            renderTable(sectionId);
            loadExistingFiles();
            ws.close();
            return;
        }

        // Handle progress / uploaded / file_error
        const fileEntry = sectionFiles[sectionId].find(
            (f) => f.name === data.file && f.state !== "Uploaded"
        );
        if (fileEntry) {
            if (data.type === "progress") {
                fileEntry.state = "Uploading";
                fileEntry.progress = data.progress;
            } else if (data.type === "uploaded") {
                fileEntry.state = "Uploaded";
                fileEntry.progress = 100;
                fileEntry.url = data.url || "";
            } else if (data.type === "file_error") {
                fileEntry.state = "Error";
                fileEntry.error = data.error || "Upload failed";
            }
            renderTable(sectionId);
        }
    };

    ws.onerror = function () {
        errorContainer.innerHTML = '<div class="alert alert-danger">WebSocket connection error.</div>';
    };

    input.value = "";
}

async function sendFiles(ws, fileEntries, sectionId) {
    for (const entry of fileEntries) {
        // Send file_start header
        ws.send(JSON.stringify({
            type: "file_start",
            name: entry.name,
            size: entry.size,
            content_type: entry.contentType,
        }));

        // Read and send file in chunks
        const file = entry.file;
        let offset = 0;

        while (offset < file.size) {
            const slice = file.slice(offset, offset + CHUNK_SIZE);
            const buffer = await slice.arrayBuffer();
            ws.send(buffer);
            offset += buffer.byteLength;
        }

        // Signal end of this file
        ws.send(JSON.stringify({ type: "file_end", name: entry.name }));
    }
}

function renderTable(sectionId) {
    const section = document.getElementById(sectionId);
    const tableContainer = section.querySelector(".table-container");
    const files = sectionFiles[sectionId] || [];

    if (files.length === 0) {
        tableContainer.innerHTML = "";
        return;
    }

    let html = `
        <table class="upload-table table table-bordered table-condensed">
            <tr>
                <th>Name</th>
                <th>Last Modified</th>
                <th>Size</th>
                <th>Content Type</th>
                <th>Preview</th>
                <th>Url</th>
                <th>State</th>
            </tr>`;

    for (const file of files) {
        const fileType = getFileType(file.name);
        let previewHtml;

        if (fileType === "image" && file.url) {
            previewHtml = `<a href="${escapeHtml(file.url)}" target="_blank"><img src="${escapeHtml(file.url)}" width="100"></a>`;
        } else if (fileType === "video") {
            previewHtml = '<i class="bi bi-file-earmark-play-fill file-icon"></i>';
        } else {
            previewHtml = '<i class="bi bi-file-earmark file-icon"></i>';
        }

        let urlHtml = "";
        if (file.url) {
            urlHtml = `<a href="${escapeHtml(file.url)}">Url</a>`;
        }

        let stateHtml = `<div>${escapeHtml(file.state)}</div>`;
        if (file.state === "Uploading") {
            stateHtml += `
                <div class="progress">
                    <div class="progress-bar progress-bar-striped progress-bar-animated"
                         role="progressbar"
                         style="width: ${file.progress}%"
                         aria-valuenow="${file.progress}"
                         aria-valuemin="0"
                         aria-valuemax="100">
                        ${file.progress}%
                    </div>
                </div>`;
        }
        if (file.error) {
            stateHtml += `<div class="alert alert-danger mt-2">${escapeHtml(file.error)}</div>`;
        }

        html += `
            <tr>
                <td>${escapeHtml(file.name)}</td>
                <td>${escapeHtml(file.lastModified)}</td>
                <td>${formatFileSize(file.size)}</td>
                <td>${escapeHtml(file.contentType)}</td>
                <td>${previewHtml}</td>
                <td>${urlHtml}</td>
                <td>${stateHtml}</td>
            </tr>`;
    }

    html += "</table>";
    tableContainer.innerHTML = html;
}

function escapeHtml(str) {
    if (!str) return "";
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

function copyUrl(btn, url) {
    navigator.clipboard.writeText(url).then(() => {
        const original = btn.innerHTML;
        btn.innerHTML = '<i class="bi bi-check"></i> Copied';
        setTimeout(() => { btn.innerHTML = original; }, 1500);
    });
}

async function loadExistingFiles() {
    const container = document.getElementById("existing-files");
    try {
        const resp = await fetch("/api/files");
        if (!resp.ok) {
            container.innerHTML = '<p class="text-danger">Failed to load files.</p>';
            return;
        }
        const data = await resp.json();
        const files = data.files || [];

        if (files.length === 0) {
            container.innerHTML = '<p class="text-muted">No files uploaded yet.</p>';
            return;
        }

        let html = `
            <table class="upload-table table table-bordered table-condensed">
                <tr>
                    <th>Name</th>
                    <th>Size</th>
                    <th>Content Type</th>
                    <th>Last Modified</th>
                    <th>Preview</th>
                    <th>Url</th>
                </tr>`;

        for (const file of files) {
            const fileType = getFileType(file.name);
            let previewHtml;
            if (fileType === "image" && file.url) {
                previewHtml = `<a href="${escapeHtml(file.url)}" target="_blank"><img src="${escapeHtml(file.url)}" width="100"></a>`;
            } else if (fileType === "video") {
                previewHtml = '<i class="bi bi-file-earmark-play-fill file-icon"></i>';
            } else {
                previewHtml = '<i class="bi bi-file-earmark file-icon"></i>';
            }

            const urlHtml = file.url ? `<button class="btn btn-sm btn-outline-secondary" onclick="copyUrl(this, '${escapeHtml(file.url)}')"><i class="bi bi-clipboard"></i> Copy URL</button>` : "";
            const downloadHtml = file.url ? `<a href="/api/download?name=${encodeURIComponent(file.name)}" class="btn btn-sm btn-outline-primary"><i class="bi bi-download"></i> Download</a>` : "";

            html += `
                <tr>
                    <td>${escapeHtml(file.name)}</td>
                    <td>${formatFileSize(file.size)}</td>
                    <td>${escapeHtml(file.content_type)}</td>
                    <td>${escapeHtml(file.last_modified ? new Date(file.last_modified).toLocaleString() : "")}</td>
                    <td>${previewHtml}</td>
                    <td>${urlHtml} ${downloadHtml}</td>
                </tr>`;
        }

        html += "</table>";
        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = '<p class="text-danger">Failed to load files.</p>';
    }
}
