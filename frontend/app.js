// App States & Configuration Cache
let currentStep = 1;
let setupImage = null; // Image object for background ROI configuration
let scaleX = 1.0; // scale factor between canvas size and original image
let scaleY = 1.0;
let originalWidth = 1280;
let originalHeight = 720;
let activeCameraId = 'camera_videoplayback';

// Geometries & Rules Store
let drawnRegions = {}; // regionName -> array of coordinates [[x,y], [x,y]]
let activePoints = []; // coordinates currently being clicked to build a polygon
let draggingVertex = null; // { regionName, pointIndex, isActivePoints: boolean }
let isDragging = false;
let dragStartPos = { x: 0, y: 0 };
let hasMovedSignificantDistance = false;

// Preset Region ID Selector badging
function setRegionIdPreset(presetName) {
    const input = document.getElementById('active-region-type');
    if (input) {
        input.value = presetName;
        // Stylize active / inactive chips dynamically
        document.querySelectorAll('.preset-chip').forEach(chip => {
            if (chip.textContent === presetName) {
                chip.style.transform = 'scale(1.04)';
                chip.style.boxShadow = '0 0 8px currentColor';
                chip.style.borderColor = 'currentColor';
                chip.style.fontWeight = '700';
            } else {
                chip.style.transform = 'none';
                chip.style.boxShadow = 'none';
                chip.style.fontWeight = '500';
                if (chip.textContent === 'boundaries') {
                    chip.style.borderColor = 'rgba(239, 68, 68, 0.25)';
                } else if (chip.textContent === 'R5') {
                    chip.style.borderColor = 'rgba(245, 158, 11, 0.25)';
                } else {
                    chip.style.borderColor = 'rgba(6, 182, 212, 0.25)';
                }
            }
        });
    }
}


// Visual Charts, Leaflet Map and Search Filters State
let activeLoadChart = null;
let classDistChart = null;
let liveCameraMap = null;
let cameraMapMarker = null;
const maxHistoryPoints = 15;

// Selectors
const canvas = document.getElementById('roi-canvas');
const ctx = canvas.getContext('2d');
const placeholder = document.getElementById('canvas-placeholder');
const selectRegionType = document.getElementById('active-region-type');
const polygonListContainer = document.getElementById('polygon-list-container');
const btnCapture = document.getElementById('btn-capture-frame');

// Set Preset Ingestion Value
function setPreset(url) {
    document.getElementById('rtsp-url-input').value = url;
    handleUrlOrPresetChange();
}

// Generate dynamic camera ID based on filename to prevent config collisions
function getCameraId(url) {
    if (!url) return "camera_general";
    const basename = url.split('/').pop().split('\\').pop();
    const parts = basename.split('.');
    if (parts.length > 1) {
        parts.pop();
    }
    const name = parts.join('_').replace(/[^a-zA-Z0-9_]/g, '');
    return "camera_" + (name || "general");
}

// Automatically fetch and load settings matching stream URL
function handleUrlOrPresetChange() {
    const rtspUrl = document.getElementById('rtsp-url-input').value.trim();
    if (!rtspUrl) return;
    const cameraId = getCameraId(rtspUrl);
    loadConfigFromBackend(cameraId);
}

// Navigation Controls
function initNavigation() {
    const buttons = document.querySelectorAll('.step-btn');
    buttons.forEach(btn => {
        btn.addEventListener('click', () => {
            const targetStep = parseInt(btn.getAttribute('data-step'));
            switchStep(targetStep);
        });
    });

    document.getElementById('btn-next-to-rules').addEventListener('click', () => {
        switchStep(3);
    });

    document.getElementById('btn-next-to-alerts').addEventListener('click', () => {
        switchStep(4);
    });
}

function switchStep(stepNum) {
    currentStep = stepNum;

    // Toggle navigation classes
    document.querySelectorAll('.step-btn').forEach(btn => {
        const step = parseInt(btn.getAttribute('data-step'));
        if (step === stepNum) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });

    // Toggle content visibility
    document.querySelectorAll('.step-content').forEach(content => {
        content.classList.remove('active');
    });
    const targetEl = document.getElementById(`step-${stepNum}-content`);
    if (targetEl) {
        targetEl.classList.add('active');
    }

    // Toggle display panel
    if (stepNum === 5) {
        document.getElementById('canvas-drawing-card').classList.remove('active');
        document.getElementById('dashboard-running-card').classList.add('active');
    } else {
        document.getElementById('canvas-drawing-card').classList.add('active');
        document.getElementById('dashboard-running-card').classList.remove('active');
    }
}

// Ingestion: Grab Setup Frame
async function captureSetupFrame() {
    const rtspUrl = document.getElementById('rtsp-url-input').value.trim();
    if (!rtspUrl) {
        alert("Please enter a stream or video file source URL.");
        return;
    }

    btnCapture.disabled = true;
    btnCapture.querySelector('span').innerText = "Extracting frame...";

    try {
        const response = await fetch('/api/capture-frame', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ rtsp_url: rtspUrl })
        });

        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || "Failed to grab setup frame.");
        }

        const data = await response.json();
        originalWidth = data.width;
        originalHeight = data.height;

        // Load image as canvas background
        setupImage = new Image();
        setupImage.onload = () => {
            placeholder.style.display = 'none';
            resizeCanvas();
            drawCanvas();

            // Enable steps
            document.getElementById('nav-btn-step2').disabled = false;
            document.getElementById('nav-btn-step3').disabled = false;
            document.getElementById('nav-btn-step4').disabled = false;

            // Auto switch to step 2 drawing
            switchStep(2);

            // Fetch and load existing configurations for this camera ID
            const cameraId = getCameraId(document.getElementById('rtsp-url-input').value);
            loadConfigFromBackend(cameraId);
        };
        setupImage.src = data.image;

    } catch (error) {
        alert("Extraction Error: " + error.message);
    } finally {
        btnCapture.disabled = false;
        btnCapture.querySelector('span').innerText = "Extracting Setup Frame";
    }
}

// Resize Canvas keeping aspect ratio
function resizeCanvas() {
    if (!setupImage) return;
    const wrapper = canvas.parentElement;
    const wrapperWidth = wrapper.clientWidth - 10;
    const wrapperHeight = wrapper.clientHeight - 10;

    const imgAspect = originalWidth / originalHeight;
    const wrapperAspect = wrapperWidth / wrapperHeight;

    if (imgAspect > wrapperAspect) {
        canvas.width = wrapperWidth;
        canvas.height = wrapperWidth / imgAspect;
    } else {
        canvas.height = wrapperHeight;
        canvas.width = wrapperHeight * imgAspect;
    }

    scaleX = originalWidth / canvas.width;
    scaleY = originalHeight / canvas.height;
}

let mouseX = 0;
let mouseY = 0;

// Canvas Drawing Engine
function closeActivePolygon() {
    if (!setupImage || activePoints.length < 3) return;
    const regionName = selectRegionType.value.trim();
    if (!regionName) {
        alert("Please enter a valid Region ID before closing.");
        return;
    }

    // Convert canvas coordinates to original frame scale coordinates
    const scaledPoints = activePoints.map(pt => [
        Math.round(pt[0] * scaleX),
        Math.round(pt[1] * scaleY)
    ]);

    drawnRegions[regionName] = scaledPoints;
    activePoints = [];
    drawCanvas();
    updateRegionsList();
}

function initCanvasDrawing() {
    // Mousedown listener to grab vertices
    canvas.addEventListener('mousedown', (e) => {
        if (!setupImage) return;

        const rect = canvas.getBoundingClientRect();
        const x = Math.round(e.clientX - rect.left);
        const y = Math.round(e.clientY - rect.top);

        dragStartPos = { x, y };
        hasMovedSignificantDistance = false;

        const vertexThreshold = 12;

        // Check active points first
        for (let i = 0; i < activePoints.length; i++) {
            if (Math.hypot(x - activePoints[i][0], y - activePoints[i][1]) < vertexThreshold) {
                draggingVertex = { regionName: null, pointIndex: i, isActivePoints: true };
                isDragging = true;
                return;
            }
        }

        // Check already completed regions
        for (const [regionName, points] of Object.entries(drawnRegions)) {
            for (let i = 0; i < points.length; i++) {
                const px = points[i][0] / scaleX;
                const py = points[i][1] / scaleY;
                if (Math.hypot(x - px, y - py) < vertexThreshold) {
                    draggingVertex = { regionName, pointIndex: i, isActivePoints: false };
                    isDragging = true;
                    return;
                }
            }
        }
    });

    // Click handler to place vertices
    canvas.addEventListener('click', (e) => {
        if (!setupImage) return;
        if (hasMovedSignificantDistance) return; // Prevent node additions during slide releases

        const rect = canvas.getBoundingClientRect();
        const x = Math.round(e.clientX - rect.left);
        const y = Math.round(e.clientY - rect.top);

        // Check if clicking near the first point to close loop (within 15px)
        if (activePoints.length >= 3) {
            const dist = Math.hypot(x - activePoints[0][0], y - activePoints[0][1]);
            if (dist < 15) {
                closeActivePolygon();
                return;
            }
        }

        // Add coordinate
        activePoints.push([x, y]);
        mouseX = x;
        mouseY = y;
        drawCanvas();
    });

    canvas.addEventListener('mousemove', (e) => {
        if (!setupImage) return;
        const rect = canvas.getBoundingClientRect();
        mouseX = Math.round(e.clientX - rect.left);
        mouseY = Math.round(e.clientY - rect.top);

        if (isDragging && draggingVertex) {
            hasMovedSignificantDistance = true;
            if (draggingVertex.isActivePoints) {
                activePoints[draggingVertex.pointIndex] = [mouseX, mouseY];
            } else {
                // Convert back to original scale coordinates
                drawnRegions[draggingVertex.regionName][draggingVertex.pointIndex] = [
                    Math.round(mouseX * scaleX),
                    Math.round(mouseY * scaleY)
                ];
            }
            drawCanvas();
            return;
        }

        // Hover cursor check
        let isHoveringNode = false;
        const hoverThreshold = 12;

        for (let i = 0; i < activePoints.length; i++) {
            if (Math.hypot(mouseX - activePoints[i][0], mouseY - activePoints[i][1]) < hoverThreshold) {
                isHoveringNode = true;
                break;
            }
        }

        if (!isHoveringNode) {
            for (const [regionName, points] of Object.entries(drawnRegions)) {
                for (let i = 0; i < points.length; i++) {
                    const px = points[i][0] / scaleX;
                    const py = points[i][1] / scaleY;
                    if (Math.hypot(mouseX - px, mouseY - py) < hoverThreshold) {
                        isHoveringNode = true;
                        break;
                    }
                }
                if (isHoveringNode) break;
            }
        }

        if (isHoveringNode) {
            canvas.style.cursor = 'move';
        } else if (activePoints.length >= 3 && Math.hypot(mouseX - activePoints[0][0], mouseY - activePoints[0][1]) < 15) {
            canvas.style.cursor = 'pointer';
        } else if (activePoints.length > 0) {
            canvas.style.cursor = 'crosshair';
        } else {
            canvas.style.cursor = 'default';
        }

        drawCanvas();
    });

    const stopDraggingNode = () => {
        if (isDragging) {
            isDragging = false;
            draggingVertex = null;
            updateRegionsList();
            drawCanvas();
        }
    };

    canvas.addEventListener('mouseup', stopDraggingNode);
    canvas.addEventListener('mouseleave', stopDraggingNode);

    canvas.addEventListener('dblclick', (e) => {
        closeActivePolygon();
    });

    document.getElementById('btn-clear-active-region').addEventListener('click', () => {
        const regionName = selectRegionType.value.trim();
        delete drawnRegions[regionName];
        activePoints = [];
        drawCanvas();
        updateRegionsList();
    });

    document.getElementById('btn-reset-all-regions').addEventListener('click', () => {
        drawnRegions = {};
        activePoints = [];
        drawCanvas();
        updateRegionsList();
    });

    window.addEventListener('resize', () => {
        resizeCanvas();
        drawCanvas();
    });
}


function drawCanvas() {
    if (!setupImage) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // Draw background image
    ctx.drawImage(setupImage, 0, 0, canvas.width, canvas.height);

    // Draw saved regions
    for (const [regionName, points] of Object.entries(drawnRegions)) {
        if (points.length === 0) continue;

        ctx.beginPath();
        // Scale back to canvas coords for drawing
        const canvasPoints = points.map(pt => [pt[0] / scaleX, pt[1] / scaleY]);

        ctx.moveTo(canvasPoints[0][0], canvasPoints[0][1]);
        for (let i = 1; i < canvasPoints.length; i++) {
            ctx.lineTo(canvasPoints[i][0], canvasPoints[i][1]);
        }
        ctx.closePath();

        // Theme colors BGR -> RGB formats
        let isBoundaries = regionName === 'boundaries';
        let isR5 = regionName === 'R5';
        let themeColor = isBoundaries ? '#ef4444' : (isR5 ? '#f59e0b' : '#06b6d4');
        let fillStyle = isBoundaries ? 'rgba(239, 68, 68, 0.1)' : (isR5 ? 'rgba(245, 158, 11, 0.15)' : 'rgba(6, 182, 212, 0.1)');

        ctx.strokeStyle = themeColor;
        ctx.fillStyle = fillStyle;
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.fill();

        // Draw label text
        ctx.font = '10px Outfit';
        ctx.fillStyle = '#fff';
        ctx.fillText(regionName, canvasPoints[0][0] + 5, canvasPoints[0][1] + 15);

        // Draw vertex handles for finalized polygons
        canvasPoints.forEach((pt, idx) => {
            const isHovered = !isDragging && (Math.hypot(mouseX - pt[0], mouseY - pt[1]) < 10);

            if (isHovered) {
                // Pulsing snap guide halo
                ctx.strokeStyle = 'rgba(59, 130, 246, 0.8)';
                ctx.fillStyle = 'rgba(59, 130, 246, 0.3)';
                ctx.lineWidth = 2;
                ctx.beginPath();
                ctx.arc(pt[0], pt[1], 10, 0, Math.PI * 2);
                ctx.stroke();
                ctx.fill();
            }

            ctx.fillStyle = '#ffffff';
            ctx.strokeStyle = themeColor;
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            ctx.arc(pt[0], pt[1], isHovered ? 6 : 4, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
        });
    }

    // Draw active drawing points
    if (activePoints.length > 0) {
        ctx.strokeStyle = '#22c55e';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(activePoints[0][0], activePoints[0][1]);
        for (let i = 1; i < activePoints.length; i++) {
            ctx.lineTo(activePoints[i][0], activePoints[i][1]);
        }

        // Proximity detection for starting point snapping (Roboflow style closure attachment)
        let snapX = mouseX;
        let snapY = mouseY;
        let isHoveringStart = false;

        if (activePoints.length >= 3) {
            const dist = Math.hypot(mouseX - activePoints[0][0], mouseY - activePoints[0][1]);
            if (dist < 15) {
                snapX = activePoints[0][0];
                snapY = activePoints[0][1];
                isHoveringStart = true;
            }
        }

        // Visualize rubber-band connection line to cursor / snapped root node
        ctx.lineTo(snapX, snapY);
        if (activePoints.length >= 2 && !isHoveringStart) {
            ctx.lineTo(activePoints[0][0], activePoints[0][1]);
        }
        ctx.stroke();

        // Draw floating region label near first point
        const regionName = selectRegionType.value.trim();
        if (regionName) {
            ctx.font = 'bold 12px Outfit';
            ctx.fillStyle = '#22c55e';
            ctx.fillText("Drawing: " + regionName, activePoints[0][0] + 8, activePoints[0][1] - 8);
        }

        // Draw vertex handles & start target ring
        activePoints.forEach((pt, index) => {
            if (index === 0) {
                // Pulsing/Target ring around first point
                ctx.strokeStyle = isHoveringStart ? '#3b82f6' : '#22c55e';
                ctx.fillStyle = isHoveringStart ? 'rgba(59, 130, 246, 0.4)' : 'rgba(34, 197, 94, 0.2)';
                ctx.lineWidth = isHoveringStart ? 3 : 2;
                ctx.beginPath();
                ctx.arc(pt[0], pt[1], isHoveringStart ? 16 : 12, 0, Math.PI * 2);
                ctx.stroke();
                ctx.fill();

                // Red/Blue core node dot
                ctx.fillStyle = isHoveringStart ? '#3b82f6' : '#ef4444';
                ctx.beginPath();
                ctx.arc(pt[0], pt[1], isHoveringStart ? 7 : 5, 0, Math.PI * 2);
                ctx.fill();
            } else {
                const isHovered = !isDragging && (Math.hypot(mouseX - pt[0], mouseY - pt[1]) < 10);
                if (isHovered) {
                    ctx.strokeStyle = 'rgba(59, 130, 246, 0.8)';
                    ctx.fillStyle = 'rgba(59, 130, 246, 0.3)';
                    ctx.lineWidth = 2;
                    ctx.beginPath();
                    ctx.arc(pt[0], pt[1], 10, 0, Math.PI * 2);
                    ctx.stroke();
                    ctx.fill();
                }
                ctx.fillStyle = '#ffffff';
                ctx.strokeStyle = '#22c55e';
                ctx.lineWidth = 1.5;
                ctx.beginPath();
                ctx.arc(pt[0], pt[1], isHovered ? 6 : 4, 0, Math.PI * 2);
                ctx.fill();
                ctx.stroke();
            }
        });
    }
}


function updateRegionsList() {
    polygonListContainer.innerHTML = '';

    const keys = Object.keys(drawnRegions);
    if (keys.length === 0) {
        polygonListContainer.innerHTML = '<li class="empty-list-text">No regions drawn yet.</li>';
        return;
    }

    keys.forEach(key => {
        const li = document.createElement('li');
        li.className = 'polygon-item';
        li.innerHTML = `
            <span><strong>${key}</strong>: ${drawnRegions[key].length} vertices</span>
            <div style="display: flex; gap: 4px;">
                <button class="btn btn-secondary btn-sm" onclick="editRegion('${key}')" style="padding: 2px 6px; font-size: 11px;">Edit</button>
                <button class="btn btn-secondary btn-sm" onclick="deleteRegion('${key}')" style="padding: 2px 6px; font-size: 11px; background-color: #ef4444; border-color: #ef4444; color: white;">Delete</button>
            </div>
        `;
        polygonListContainer.appendChild(li);
    });
}

function deleteRegion(regionName) {
    delete drawnRegions[regionName];
    drawCanvas();
    updateRegionsList();
}

async function editRegion(regionName) {
    if (activePoints.length > 0) {
        if (!confirm("Discard current drawing and edit " + regionName + "?")) {
            return;
        }
    }
    const scaledPoints = drawnRegions[regionName];
    if (!scaledPoints) return;

    // Load scaled points back to activePoints (canvas coords)
    activePoints = scaledPoints.map(pt => [
        pt[0] / scaleX,
        pt[1] / scaleY
    ]);

    selectRegionType.value = regionName;
    delete drawnRegions[regionName];

    drawCanvas();
    updateRegionsList();
}

async function loadConfigFromBackend(cameraId) {
    try {
        const res = await fetch(`/api/config?camera_id=${cameraId}`);
        if (!res.ok) return;
        const data = await res.json();

        // 1. Populate RTSP URL if provided
        if (data.rtsp_url) {
            document.getElementById('rtsp-url-input').value = data.rtsp_url;
        }

        // 2. Populate regions
        if (data.regions) {
            drawnRegions = {};
            for (const [name, pts] of Object.entries(data.regions)) {
                drawnRegions[name] = pts;
            }
            drawCanvas();
            updateRegionsList();
        }

        // 3. Populate rules
        if (data.rules) {
            if (data.rules.stationary && data.rules.stationary.duration_threshold) {
                document.getElementById('stationary-timeout').value = data.rules.stationary.duration_threshold;
            }
            if (data.rules.congestion) {
                // If there is any entry, extract the threshold
                const firstKey = Object.keys(data.rules.congestion)[0];
                if (firstKey && data.rules.congestion[firstKey].threshold) {
                    document.getElementById('congestion-threshold-input').value = data.rules.congestion[firstKey].threshold;
                }
            }
            if (data.rules.wrong_way && data.rules.wrong_way.invalid_sequence) {
                document.getElementById('wrong-way-sequence').value = data.rules.wrong_way.invalid_sequence.join(', ');
            }
        }

        // 4. Populate integration config
        if (data.mongodb_uri) {
            document.getElementById('mongodb-uri-input').value = data.mongodb_uri;
        }
        document.getElementById('push-to-mongodb-checkbox').checked = !!data.push_to_mongodb;
        document.getElementById('push-to-local-json-checkbox').checked = !!data.push_to_local_json;
        document.getElementById('save-images-checkbox').checked = !!data.save_images;
        document.getElementById('enable-risk-prediction-checkbox').checked = !!data.enable_risk_prediction;

        // 5. Populate Multi-Source switcher
        window.enableMultiSource = !!data.enable_multi_source;
        const selectorContainer = document.getElementById('camera-selector-container');
        if (selectorContainer) {
            if (window.enableMultiSource) {
                selectorContainer.style.display = 'flex';
                const selectEl = document.getElementById('camera-select');
                if (selectEl && data.available_cameras) {
                    // Cache selected index
                    const prevValue = selectEl.value;
                    selectEl.innerHTML = '';
                    data.available_cameras.forEach(cam => {
                        const opt = document.createElement('option');
                        opt.value = cam;
                        opt.innerText = cam.replace('camera_', '').toUpperCase();
                        selectEl.appendChild(opt);
                    });
                    if (data.available_cameras.includes(cameraId)) {
                        selectEl.value = cameraId;
                    } else if (data.available_cameras.includes(prevValue)) {
                        selectEl.value = prevValue;
                    } else if (data.available_cameras.length > 0) {
                        selectEl.value = data.available_cameras[0];
                    }
                }
            } else {
                selectorContainer.style.display = 'none';
            }
        }

    } catch (e) {
        console.error("Failed to load camera configuration:", e);
    }
}

// Configuration Deploy & Stream Start
async function deployConfiguration() {
    const rtspUrl = document.getElementById('rtsp-url-input').value.trim();
    const cameraId = getCameraId(rtspUrl);

    // 1. Regions configuration structure
    const regionsConfig = {};
    for (const [k, v] of Object.entries(drawnRegions)) {
        regionsConfig[k] = v;
    }

    // 2. Rules configuration structure
    const rulesConfig = {
        congestion: {},
        wrong_way: {},
        stationary: {
            duration_threshold: parseInt(document.getElementById('stationary-timeout').value) || 15
        }
    };

    // Populate lane details dynamically based on drawn R1, R2 polygons
    for (const key of Object.keys(drawnRegions)) {
        if (key !== 'boundaries' && key !== 'R5') {
            rulesConfig.congestion[key] = {
                threshold: parseInt(document.getElementById('congestion-threshold-input').value) || 5
            };
        }
    }

    // Wrong Way sequence
    const wwSeq = document.getElementById('wrong-way-sequence').value.split(',').map(s => s.trim()).filter(Boolean);
    if (wwSeq.length > 0) {
        rulesConfig.wrong_way = {
            invalid_sequence: wwSeq
        };
    }

    // Integrate with alert and database variables
    const mongodbUri = document.getElementById('mongodb-uri-input').value.trim();
    const pushToMongodb = document.getElementById('push-to-mongodb-checkbox').checked;
    const pushToLocalJson = document.getElementById('push-to-local-json-checkbox').checked;
    const saveImages = document.getElementById('save-images-checkbox').checked;
    const enableRiskPrediction = document.getElementById('enable-risk-prediction-checkbox').checked;

    const payload = {
        camera_id: cameraId,
        rtsp_url: rtspUrl,
        regions: regionsConfig,
        rules: rulesConfig,
        mongodb_uri: mongodbUri,
        push_to_mongodb: pushToMongodb,
        push_to_local_json: pushToLocalJson,
        save_images: saveImages,
        enable_risk_prediction: enableRiskPrediction
    };

    try {
        activeCameraId = cameraId;

        // Save configurations to Backend
        const saveRes = await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (!saveRes.ok) throw new Error("Failed to deploy configuration parameters.");

        // Start stream analysis engine thread
        const startRes = await fetch('/api/stream/start', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: cameraId, rtsp_url: rtspUrl })
        });
        if (!startRes.ok) throw new Error("Failed to boot analytic processing engine.");

        // Switch to Dashboard View
        switchStep(5);

        // Point live preview element to backend preview streaming router
        const streamImageElement = document.getElementById('live-stream-image');
        streamImageElement.src = `/api/stream/preview?camera_id=${cameraId}&t=${Date.now()}`;

        // Point live raw stream element to raw streaming router
        const rawStreamImageElement = document.getElementById('raw-stream-image');
        if (rawStreamImageElement) {
            rawStreamImageElement.src = `/api/stream/live-raw?camera_id=${cameraId}&t=${Date.now()}`;
        }

        // Begin polling status
        startStatusPolling(cameraId);

    } catch (err) {
        alert("Deployment Error: " + err.message);
    }
}

// Telemetry Polling Loop
let pollingInterval = null;
let seenEventIds = new Set();

function startStatusPolling(cameraId) {
    if (pollingInterval) clearInterval(pollingInterval);

    // Reset indicators
    document.getElementById('system-status-dot').className = 'pulse-dot active';
    document.getElementById('system-status-text').innerText = 'Pipeline Online';

    const targetCameraId = cameraId || activeCameraId || '';

    pollingInterval = setInterval(async () => {
        try {
            const url = '/api/stream/status' + (targetCameraId ? `?camera_id=${targetCameraId}` : '');
            const res = await fetch(url);
            if (!res.ok) return;

            const data = await res.json();

            // Update Dashboard Counters
            document.getElementById('dashboard-vehicle-count').innerText = data.activeVehiclesCount;
            document.getElementById('dashboard-fps').innerText = data.fps + ' FPS';

            // Risk Preds
            const riskLvl = data.riskLevel || 'Low';
            const riskIndicator = document.getElementById('dashboard-risk-level');
            riskIndicator.innerText = riskLvl;
            riskIndicator.className = 'm-value risk-level-indicator ' + riskLvl;

            document.getElementById('dashboard-risk-score').innerText = 'Score: ' + data.riskScore;
            document.getElementById('dashboard-explanations').innerText = data.riskExplanations || 'No features active';

            // Update Region Densities
            const regionListContainer = document.getElementById('dashboard-regions-list');
            if (regionListContainer && data.regionOccupancies) {
                const keys = Object.keys(data.regionOccupancies).filter(k => k !== 'boundaries' && !k.startsWith('_'));
                if (keys.length > 0) {
                    regionListContainer.innerHTML = '';
                    keys.forEach(k => {
                        const count = data.regionOccupancies[k];
                        const item = document.createElement('div');
                        item.className = 'region-density-item';
                        item.style.display = 'flex';
                        item.style.justifyContent = 'space-between';
                        item.style.borderBottom = '1px solid rgba(255,255,255,0.05)';
                        item.style.padding = '2px 0';
                        let indColor = '#06b6d4'; // Cyan
                        if (k === 'R5') indColor = '#f59e0b'; // Orange
                        item.innerHTML = `
                            <span style="display: flex; align-items: center; gap: 6px;">
                                <span style="display: inline-block; width: 8px; height: 8px; border-radius: 50%; background-color: ${indColor};"></span>
                                ${k}
                            </span>
                            <span style="font-weight: bold;">${count}</span>
                        `;
                        regionListContainer.appendChild(item);
                    });
                } else {
                    regionListContainer.innerHTML = '<span class="empty-list-text" style="font-size: 0.75rem;">No active regions</span>';
                }
            }

            // Update Gate Traffic Volumes
            const gateListContainer = document.getElementById('dashboard-gates-list');
            if (gateListContainer && data.gateCounts) {
                const gateKeys = Object.keys(data.gateCounts);
                if (gateKeys.length > 0) {
                    gateListContainer.innerHTML = '';
                    gateKeys.forEach(k => {
                        const counts = data.gateCounts[k];
                        const item = document.createElement('div');
                        item.className = 'region-density-item';
                        item.style.display = 'flex';
                        item.style.justifyContent = 'space-between';
                        item.style.borderBottom = '1px solid rgba(255,255,255,0.05)';
                        item.style.padding = '2px 0';
                        item.innerHTML = `
                            <span>${k}</span>
                            <span style="font-weight: bold; font-size: 0.75rem;">
                                In: <span style="color:#10b981;">${counts.in || 0}</span> | 
                                Out: <span style="color:#ef4444;">${counts.out || 0}</span>
                            </span>
                        `;
                        gateListContainer.appendChild(item);
                    });
                } else {
                    gateListContainer.innerHTML = '<span class="empty-list-text" style="font-size: 0.75rem;">No gate traffic yet</span>';
                }
            }

            // Update Parking Occupancy
            const parkingListContainer = document.getElementById('dashboard-parking-list');
            if (parkingListContainer && data.parkingCounts) {
                const parkKeys = Object.keys(data.parkingCounts);
                if (parkKeys.length > 0) {
                    parkingListContainer.innerHTML = '';
                    parkKeys.forEach(k => {
                        const count = data.parkingCounts[k];
                        const item = document.createElement('div');
                        item.className = 'region-density-item';
                        item.style.display = 'flex';
                        item.style.justifyContent = 'space-between';
                        item.style.borderBottom = '1px solid rgba(255,255,255,0.05)';
                        item.style.padding = '2px 0';
                        item.innerHTML = `
                            <span>${k}</span>
                            <span style="font-weight: bold; color: #10b981;">${count} vehicles</span>
                        `;
                        parkingListContainer.appendChild(item);
                    });
                } else {
                    parkingListContainer.innerHTML = '<span class="empty-list-text" style="font-size: 0.75rem;">No parked vehicles</span>';
                }
            }

            // Check if processor crashed
            if (!data.isRunning) {
                document.getElementById('system-status-dot').className = 'pulse-dot';
                document.getElementById('system-status-text').innerText = 'Pipeline Stopped';
                clearInterval(pollingInterval);
            }

            // Update Charts
            if (activeLoadChart && classDistChart) {
                const nowStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                activeLoadChart.data.labels.push(nowStr);
                activeLoadChart.data.datasets[0].data.push(data.activeVehiclesCount);
                if (activeLoadChart.data.labels.length > maxHistoryPoints) {
                    activeLoadChart.data.labels.shift();
                    activeLoadChart.data.datasets[0].data.shift();
                }
                activeLoadChart.update();

                // Compute class distributions
                const counts = { car: 0, truck: 0, bus: 0, motorcycle: 0, bicycle: 0 };
                if (data.activeVehicles && data.activeVehicles.length > 0) {
                    data.activeVehicles.forEach(v => {
                        const type = (v.vehicleType || '').toLowerCase();
                        if (counts[type] !== undefined) {
                            counts[type]++;
                        } else if (type === 'motorbike') {
                            counts.motorcycle++;
                        }
                    });
                }
                classDistChart.data.datasets[0].data = [counts.car, counts.truck, counts.bus, counts.motorcycle, counts.bicycle];
                classDistChart.update();
            }


            // Update Active Vehicles table with search text filter
            const activeVehiclesBody = document.getElementById('dashboard-active-vehicles-body');
            const filterInput = document.getElementById('vehicle-filter-input');
            const filterVal = filterInput ? filterInput.value.toLowerCase().trim() : '';
            if (activeVehiclesBody) {
                let list = data.activeVehicles || [];
                if (filterVal) {
                    list = list.filter(v =>
                        (v.vehicleType || '').toLowerCase().includes(filterVal) ||
                        (v.detectedRegion || '').toLowerCase().includes(filterVal) ||
                        (v.movementStatus || '').toLowerCase().includes(filterVal) ||
                        String(v.vehicleId).includes(filterVal)
                    );
                }

                if (list.length > 0) {
                    activeVehiclesBody.innerHTML = '';
                    list.forEach(v => {
                        const row = document.createElement('tr');
                        row.innerHTML = `
                            <td>#${v.vehicleId}</td>
                            <td><strong>${v.vehicleType}</strong></td>
                            <td>${(v.confidence * 100).toFixed(0)}%</td>
                            <td>${v.detectedRegion || 'boundaries'}</td>
                            <td>
                                <span class="badge" style="background: ${v.movementStatus === 'Static' ? 'rgba(239,68,68,0.15)' : 'rgba(16,185,129,0.15)'}; color: ${v.movementStatus === 'Static' ? '#ef4444' : '#10b981'}; padding: 2px 6px; border-radius: 4px; font-size: 0.7rem; font-weight: 600;">
                                    ${v.movementStatus || 'Unknown'}
                                </span>
                            </td>
                        `;
                        activeVehiclesBody.appendChild(row);
                    });
                } else {
                    activeVehiclesBody.innerHTML = `
                        <tr>
                            <td colspan="5" class="empty-table-text">No vehicles detected in scene.</td>
                        </tr>
                    `;
                }
            }

            // Append events
            if (data.lastEvents && data.lastEvents.length > 0) {
                const logsBody = document.getElementById('dashboard-event-logs-body');

                // Clear wait text if new events arrive
                const waitingRow = logsBody.querySelector('.empty-table-text');
                if (waitingRow) logsBody.innerHTML = '';

                data.lastEvents.forEach(ev => {
                    if (!seenEventIds.has(ev.eventId)) {
                        seenEventIds.add(ev.eventId);

                        const row = document.createElement('tr');
                        row.innerHTML = `
                            <td>${ev.timestamp}</td>
                            <td><strong>${ev.eventType}</strong></td>
                            <td>${ev.location}</td>
                            <td><span style="color: ${ev.severity === 'Critical' ? '#ef4444' : ev.severity === 'High' ? '#f59e0b' : '#3b82f6'}">${ev.severity}</span></td>
                            <td>${ev.description}</td>
                        `;
                        // Trigger Map Alert Flashing
                        if (ev.severity === 'Critical' || ev.severity === 'High') {
                            triggerMapAlert(ev.severity);
                        }

                        // Insert at top
                        logsBody.insertBefore(row, logsBody.firstChild);
                    }
                });
            }
        } catch (e) {
            console.error("Status polling failed:", e);
        }
    }, 1000);
}

// Stop Stream
async function stopStreamingPipeline() {
    try {
        const res = await fetch('/api/stream/stop', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: activeCameraId })
        });
        if (res.ok) {
            if (pollingInterval) {
                clearInterval(pollingInterval);
                pollingInterval = null;
            }
            document.getElementById('system-status-dot').className = 'pulse-dot';
            document.getElementById('system-status-text').innerText = 'Pipeline Offline';

            // Reset preview
            document.getElementById('live-stream-image').src = '';
            const rawStreamImageElement = document.getElementById('raw-stream-image');
            if (rawStreamImageElement) {
                rawStreamImageElement.src = '';
            }

            // Reset active vehicles table
            const activeVehiclesBody = document.getElementById('dashboard-active-vehicles-body');
            if (activeVehiclesBody) {
                activeVehiclesBody.innerHTML = `
                    <tr>
                        <td colspan="6" class="empty-table-text">No vehicles detected in scene.</td>
                    </tr>
                `;
            }

            // Switch back to setup config
            switchStep(1);
        }
    } catch (e) {
        alert("Stop Error: " + e.message);
    }
}

// Global initialization
document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initCanvasDrawing();

    // Bind buttons defensively
    const btnCaptureEl = document.getElementById('btn-capture-frame');
    if (btnCaptureEl) btnCaptureEl.addEventListener('click', captureSetupFrame);

    const btnSaveDeployEl = document.getElementById('btn-save-deploy-config');
    if (btnSaveDeployEl) btnSaveDeployEl.addEventListener('click', deployConfiguration);

    const btnStopEl = document.getElementById('btn-stop-streaming');
    if (btnStopEl) btnStopEl.addEventListener('click', stopStreamingPipeline);

    // Bind collapse/expand wizard buttons with absolute cache-immune JS styling
    const btnCollapse = document.getElementById('btn-collapse-wizard');
    const btnExpand = document.getElementById('btn-expand-wizard');
    const appLayout = document.querySelector('.app-layout');
    const sidebar = document.getElementById('wizard-sidebar');

    if (btnCollapse && btnExpand && appLayout && sidebar) {
        btnCollapse.addEventListener('click', () => {
            appLayout.style.gridTemplateColumns = '1fr';
            appLayout.style.gap = '0';
            sidebar.style.display = 'none';
            btnExpand.style.display = 'inline-flex';
        });
        btnExpand.addEventListener('click', () => {
            appLayout.style.gridTemplateColumns = '380px 1fr';
            appLayout.style.gap = '24px';
            sidebar.style.display = 'flex';
            btnExpand.style.display = 'none';
        });
    }

    // Close active polygon on button click
    const btnCloseActive = document.getElementById('btn-close-active-region');
    if (btnCloseActive) {
        btnCloseActive.addEventListener('click', closeActivePolygon);
    }

    // Keyboard shortcut to close active polygon (Enter key)
    window.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            closeActivePolygon();
        }
    });

    // Auto-load config on startup and bind to URL input edits
    document.getElementById('rtsp-url-input').addEventListener('input', handleUrlOrPresetChange);
    handleUrlOrPresetChange();
    setRegionIdPreset('R1');

    // Bind Camera Switcher dropdown listeners
    const cameraSelectEl = document.getElementById('camera-select');
    if (cameraSelectEl) {
        cameraSelectEl.addEventListener('change', async (e) => {
            const selectedCameraId = e.target.value;
            activeCameraId = selectedCameraId;

            // Switch polling to this camera
            if (pollingInterval) clearInterval(pollingInterval);

            // Load configuration matching this camera
            await loadConfigFromBackend(selectedCameraId);

            // Re-point live preview URLs
            const streamImg = document.getElementById('live-stream-image');
            if (streamImg) {
                streamImg.src = `/api/stream/preview?camera_id=${selectedCameraId}&t=${Date.now()}`;
            }
            const rawStreamImg = document.getElementById('raw-stream-image');
            if (rawStreamImg) {
                rawStreamImg.src = `/api/stream/live-raw?camera_id=${selectedCameraId}&t=${Date.now()}`;
            }

            // Start polling status for this camera
            startStatusPolling(selectedCameraId);
        });
    }

    // Map, Charts and Visual configs Initialization
    initAnalyticsCharts();
    initCameraMap();

    const congestionInput = document.getElementById('congestion-threshold-input');
    const congestionBadge = document.getElementById('congestion-threshold-badge');
    if (congestionInput && congestionBadge) {
        congestionInput.addEventListener('input', (e) => {
            congestionBadge.innerText = e.target.value + ' Vehicles';
        });
    }

    const stationaryInput = document.getElementById('stationary-timeout');
    const stationaryBadge = document.getElementById('stationary-timeout-badge');
    if (stationaryInput && stationaryBadge) {
        stationaryInput.addEventListener('input', (e) => {
            stationaryBadge.innerText = e.target.value + ' Seconds';
        });
    }
});

// Analytics Chart.js Initialization
function initAnalyticsCharts() {
    const activeCtx = document.getElementById('active-load-chart');
    const distCtx = document.getElementById('class-dist-chart');
    if (!activeCtx || !distCtx) return;

    activeLoadChart = new Chart(activeCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [{
                label: 'Vehicles in Scene',
                data: [],
                borderColor: '#06b6d4',
                backgroundColor: 'rgba(6, 182, 212, 0.1)',
                tension: 0.3,
                fill: true,
                borderWidth: 2,
                pointRadius: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { grid: { color: 'rgba(255, 255, 255, 0.05)' }, ticks: { color: '#94a3b8', font: { size: 9 } } },
                y: { grid: { color: 'rgba(255, 255, 255, 0.05)' }, ticks: { color: '#94a3b8', font: { size: 9 }, stepSize: 1 }, min: 0 }
            }
        }
    });

    classDistChart = new Chart(distCtx, {
        type: 'doughnut',
        data: {
            labels: ['Car', 'Truck', 'Bus', 'Motorcycle', 'Bicycle'],
            datasets: [{
                data: [0, 0, 0, 0, 0],
                backgroundColor: ['#06b6d4', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899'],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'right',
                    labels: { color: '#94a3b8', font: { size: 9 }, boxWidth: 8 }
                }
            },
            cutout: '65%'
        }
    });
}

// Leaflet Geolocation Map Initialization
function initCameraMap() {
    const mapElement = document.getElementById('live-camera-map');
    if (!mapElement) return;
    if (liveCameraMap) return;

    liveCameraMap = L.map('live-camera-map', {
        zoomControl: false,
        attributionControl: false
    }).setView([51.524, -0.082], 15);

    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        maxZoom: 20
    }).addTo(liveCameraMap);

    const cameraIcon = L.divIcon({
        className: 'custom-div-icon',
        html: `<div style="background-color: #06b6d4; width: 12px; height: 12px; border-radius: 50%; box-shadow: 0 0 10px #06b6d4; border: 2px solid #fff;"></div>`,
        iconSize: [12, 12]
    });

    cameraMapMarker = L.marker([51.524, -0.082], { icon: cameraIcon }).addTo(liveCameraMap);
    cameraMapMarker.bindPopup('<strong style="color:#0b0f19;">Intersection Camera Node</strong>').openPopup();
}

// Flash Map marker on Alert events
function triggerMapAlert(severity) {
    if (!liveCameraMap || !cameraMapMarker) return;
    const alertColor = severity === 'Critical' || severity === 'High' ? '#ef4444' : '#f59e0b';
    const originalHtml = `<div style="background-color: #06b6d4; width: 12px; height: 12px; border-radius: 50%; box-shadow: 0 0 10px #06b6d4; border: 2px solid #fff;"></div>`;
    cameraMapMarker.setIcon(L.divIcon({
        className: 'custom-div-icon',
        html: `<div style="background-color: ${alertColor}; width: 18px; height: 18px; border-radius: 50%; box-shadow: 0 0 20px ${alertColor}; border: 2px solid #fff; animation: pulse 1s infinite;"></div>`,
        iconSize: [18, 18]
    }));
    setTimeout(() => {
        cameraMapMarker.setIcon(L.divIcon({
            className: 'custom-div-icon',
            html: originalHtml,
            iconSize: [12, 12]
        }));
    }, 5000);
}
