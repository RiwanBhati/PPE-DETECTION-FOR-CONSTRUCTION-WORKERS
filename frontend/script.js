// --- CONFIGURATION ---
// Change this port/url if your backend runs on a different port (e.g., http://localhost:8080)
const BACKEND_URL = (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1" || window.location.hostname === "127.0.0.2") && (window.location.port !== "5500" && window.location.protocol !== "file:")
    ? "" 
    : "http://127.0.0.1:8000";






// --- VIDEO UPLOAD & PROCESSING ---
const videoPlayer = document.getElementById('video-player');
const liveStreamFeed = document.getElementById('live-stream-feed');
const uploadOverlay = document.getElementById('upload-overlay');

// Live custom stream controls elements
const liveControlsOverlay = document.getElementById('live-controls-overlay');
const livePauseBtn = document.getElementById('live-pause-btn');
const liveStopBtn = document.getElementById('live-stop-btn');
const liveFullscreenBtn = document.getElementById('live-fullscreen-btn');
const videoContainer = document.getElementById('video-container');
const exportCsvBtn = document.getElementById('export-csv');

let pollInterval = null;
let isLivePaused = false;
let currentActiveFilename = null;

// Function to start polling stats
function runStatsPolling(uniqueFilename) {
    if (pollInterval) clearInterval(pollInterval);
    pollInterval = setInterval(async () => {
        try {
            const statsData = await fetchRealStats(uniqueFilename);
            
            // Once uvicorn finalizes the inference, it writes the detections record containing the filename.
            // When we detect this record with is_complete === 1, we know processing is complete!
            if (statsData && statsData.counts && statsData.counts.video_name === uniqueFilename && statsData.counts.is_complete === 1) {
                clearInterval(pollInterval);
                pollInterval = null;
                
                // Hide live stream and controls, and display native controls player for the saved processed video
                if (liveControlsOverlay) liveControlsOverlay.style.display = 'none';
                if (liveStreamFeed) {
                    liveStreamFeed.src = "";
                    liveStreamFeed.style.display = 'none';
                }
                
                const videoUrl = `${BACKEND_URL}/processed/processed_${uniqueFilename}`;
                if (videoPlayer) {
                    videoPlayer.src = videoUrl;
                    videoPlayer.style.display = 'block';
                    videoPlayer.play();
                }
                
                console.log("Stream complete. Switch to processed video player.");
            }
        } catch (pollErr) {
            console.error("Stats polling failed:", pollErr);
        }
    }, 300);
}

// Use event delegation on uploadOverlay because the file input is recreated dynamically
uploadOverlay.addEventListener('change', async function(event) {
    if (event.target && event.target.id === 'video-upload') {
        const file = event.target.files[0];
        if (!file) return;

        uploadOverlay.innerHTML = `
            <i class="fa-solid fa-spinner fa-spin"></i>
            <p>AI Engine Processing... Please wait.</p>
        `;
        
        videoPlayer.style.display = 'none';
        uploadOverlay.classList.remove('hidden');

        const formData = new FormData();
        formData.append("file", file);

        try {
            const response = await fetch(`${BACKEND_URL}/upload-video`, {
                method: "POST",
                body: formData
            });

            if (!response.ok) throw new Error(`HTTP System Error! Status: ${response.status}`);
            
            const data = await response.json();
            const uniqueFilename = data.video_path;
            currentActiveFilename = uniqueFilename;
            
            // Hide the upload indicator overlay and show the live MJPEG stream
            uploadOverlay.classList.add('hidden');
            if (videoPlayer) videoPlayer.style.display = 'none';
            
            if (liveStreamFeed) {
                liveStreamFeed.src = `${BACKEND_URL}/video-feed?filename=${uniqueFilename}`;
                liveStreamFeed.style.display = 'block';
            }

            // Display controls overlay and reset state
            if (liveControlsOverlay) {
                liveControlsOverlay.style.display = 'flex';
                isLivePaused = false;
                const icon = livePauseBtn ? livePauseBtn.querySelector('i') : null;
                if (icon) icon.className = 'fa-solid fa-pause';
                if (livePauseBtn) livePauseBtn.title = 'Pause Stream';
            }

            // Start polling statistics in real-time
            runStatsPolling(uniqueFilename);

            setTimeout(() => {
                uploadOverlay.innerHTML = `
                    <i class="fa-solid fa-cloud-arrow-up"></i>
                    <p>Drag & Drop or Click to Upload Video</p>
                    <input type="file" id="video-upload" accept="video/mp4, video/avi, video/mov">
                `;
            }, 2000);

        } catch (error) {
            console.error("File ingestion crashed:", error);
            uploadOverlay.innerHTML = `
                <i class="fa-solid fa-triangle-exclamation" style="color: #f43f5e;"></i>
                <p>Upload Failed. Check backend server.</p>
            `;
        }
    }
});

// --- LIVE STREAM CONTROLS BINDINGS ---
if (livePauseBtn) {
    livePauseBtn.addEventListener('click', async () => {
        const icon = livePauseBtn.querySelector('i');
        if (!isLivePaused) {
            // Pause backend processing
            try {
                const res = await fetch(`${BACKEND_URL}/pause-engine`, { method: "POST" });
                if (res.ok) {
                    isLivePaused = true;
                    if (icon) icon.className = 'fa-solid fa-play';
                    livePauseBtn.title = 'Resume Stream';
                    
                    // Stop polling stats while paused
                    if (pollInterval) {
                        clearInterval(pollInterval);
                        pollInterval = null;
                    }
                    console.log("Live stream paused.");
                }
            } catch (err) {
                console.error("Failed to pause live engine:", err);
            }
        } else {
            // Resume backend processing
            try {
                const res = await fetch(`${BACKEND_URL}/resume-engine`, { method: "POST" });
                if (res.ok) {
                    isLivePaused = false;
                    if (icon) icon.className = 'fa-solid fa-pause';
                    livePauseBtn.title = 'Pause Stream';
                    
                    // Retrieve uniqueFilename from the live stream src query parameter
                    const currentSrc = liveStreamFeed.src;
                    const urlParams = new URLSearchParams(currentSrc.split('?')[1]);
                    const uniqueFilename = urlParams.get('filename');
                    
                    if (uniqueFilename) {
                        runStatsPolling(uniqueFilename);
                    }
                    console.log("Live stream resumed.");
                }
            } catch (err) {
                console.error("Failed to resume live engine:", err);
            }
        }
    });
}

if (liveStopBtn) {
    liveStopBtn.addEventListener('click', async () => {
        if (pollInterval) {
            clearInterval(pollInterval);
            pollInterval = null;
        }

        // Release the video file and stream sources to free file locks in the browser
        if (videoPlayer) {
            videoPlayer.pause();
            videoPlayer.src = "";
            videoPlayer.load();
        }
        if (liveStreamFeed) {
            liveStreamFeed.src = "";
        }

        try {
            const response = await fetch(`${BACKEND_URL}/abort-engine`, { method: "POST" });
            if (response.ok) {
                console.log("Inference aborted. Preserving database records.");
            }
        } catch (err) {
            console.error("Error aborting engine:", err);
        }
        
        window.location.reload();
    });
}

if (liveFullscreenBtn) {
    liveFullscreenBtn.addEventListener('click', () => {
        if (!document.fullscreenElement) {
            videoContainer.requestFullscreen().catch(err => {
                console.error(`Error entering full-screen: ${err.message}`);
            });
        } else {
            document.exitFullscreen();
        }
    });
}

document.addEventListener('fullscreenchange', () => {
    const icon = liveFullscreenBtn ? liveFullscreenBtn.querySelector('i') : null;
    if (icon) {
        if (document.fullscreenElement) {
            icon.className = 'fa-solid fa-compress';
        } else {
            icon.className = 'fa-solid fa-expand';
        }
    }
});





// --- CHART RENDERING ---
Chart.defaults.color = '#94a3b8';
Chart.defaults.font.family = "'Inter', sans-serif";
Chart.defaults.borderColor = '#334155';

function setDoughnutEmpty(chart, placeholderLabel = "No Data") {
    chart.data.labels = [placeholderLabel];
    chart.data.datasets[0].data = [1];
    chart.data.datasets[0].backgroundColor = ['#334155'];
    chart.options.plugins.tooltip = { enabled: false };
    chart.update();
}

function setDoughnutData(chart, labels, data, colors) {
    chart.data.labels = labels;
    chart.data.datasets[0].data = data;
    chart.data.datasets[0].backgroundColor = colors;
    chart.options.plugins.tooltip = { enabled: true };
    chart.update();
}

const ctxPie = document.getElementById('compliancePieChart').getContext('2d');
const compliancePieChart = new Chart(ctxPie, {
    type: 'doughnut',
    data: {
        labels: ['No Data'],
        datasets: [{
            data: [1],
            backgroundColor: ['#334155'],
            borderWidth: 0,
            hoverOffset: 4
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false, // Critical for grid layout
        cutout: '70%',
        plugins: { 
            legend: { position: 'right', labels: { boxWidth: 10, padding: 10, font: { size: 11 } } },
            tooltip: { enabled: false }
        }
    }
});

const ctxViolation = document.getElementById('violationPieChart').getContext('2d');
const violationPieChart = new Chart(ctxViolation, {
    type: 'doughnut',
    data: {
        labels: ['No Violations'],
        datasets: [{
            data: [1],
            backgroundColor: ['#334155'],
            borderWidth: 0,
            hoverOffset: 4
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false, // Critical for grid layout
        cutout: '70%',
        plugins: { 
            legend: { position: 'right', labels: { boxWidth: 10, padding: 10, font: { size: 11 } } },
            tooltip: { enabled: false }
        }
    }
});

const ctxBar = document.getElementById('ppeBarChart').getContext('2d');
const ppeBarChart = new Chart(ctxBar, {
    type: 'bar',
    data: {
        labels: ['Person', 'Helmet', 'Vest'],
        datasets: [{
            data: [0, 0, 0],
            backgroundColor: ['#f8fafc', '#06b6d4', '#f59e0b'],
            borderRadius: 4,
            barThickness: 20
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false, // Critical for grid layout
        scales: {
            y: { beginAtZero: true, grid: { color: '#1e293b' }, ticks: { precision: 0 } },
            x: { grid: { display: false } }
        },
        plugins: { legend: { display: false } }
    }
});

// --- FETCH STATS ---
async function fetchRealStats(uniqueFilename) {
    const url = uniqueFilename ? `${BACKEND_URL}/get-stats?filename=${encodeURIComponent(uniqueFilename)}` : `${BACKEND_URL}/get-stats`;
    const response = await fetch(url);
    const data = await response.json();
    const counts = data.counts;

    // KPI
    if (document.getElementById('compliance-rate')) document.getElementById('compliance-rate').innerHTML = data.compliance + '<span class="pct-symbol">%</span>';
    if (document.getElementById('total-violations')) document.getElementById('total-violations').innerText = data.total_violations;


    // Charts
    if (typeof ppeBarChart !== 'undefined') {
        ppeBarChart.data.datasets[0].data = [counts.person_count, counts.helmet_count, counts.vest_count];
        ppeBarChart.update();
    }
    if (typeof compliancePieChart !== 'undefined') {
        const total = (counts.safe_workers || 0) + (counts.unsafe_workers || 0);
        if (total > 0) {
            setDoughnutData(compliancePieChart, ['Compliant', 'Non-Compliant'], [data.compliance, 100 - data.compliance], ['#10b981', '#f43f5e']);
        } else {
            setDoughnutEmpty(compliancePieChart, 'No Data');
        }
    }
    if (typeof violationPieChart !== 'undefined') {
        const noHelmet = counts.no_helmet_count || 0;
        const noVest = counts.no_vest_count || 0;
        const total = noHelmet + noVest;
        if (total > 0) {
            setDoughnutData(violationPieChart, ['Missing Helmet', 'Missing Vest'], [noHelmet, noVest], ['#f43f5e', '#f59e0b']);
        } else {
            setDoughnutEmpty(violationPieChart, 'No Violations');
        }
    }

    // Table
    const tbody = document.getElementById('incident-body');
    if (tbody) {
        tbody.innerHTML = ''; 
        if (data.incidents && data.incidents.length > 0) {
            data.incidents.forEach(inc => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td style="color: #94a3b8;">${inc.time}</td>
                    <td style="font-weight: 600; color: #f8fafc;">W-${inc.worker_id}</td>
                    <td><span class="viol-tag">${inc.violation_type}</span></td>
                    <td style="color: #06b6d4; font-weight: 600;">System Logged</td>
                `;
                tbody.appendChild(tr);
            });
        } else {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td colspan="4" style="text-align: center; color: #94a3b8; padding: 20px;">No incidents logged yet</td>
            `;
            tbody.appendChild(tr);
        }
    }
    return data;
}

// --- SYSTEM RESET / ABORT LOGIC ---
const resetBtn = document.getElementById('reset-btn');
if (resetBtn) {
    resetBtn.addEventListener("click", async () => {
        // Clear real-time stats polling interval
        if (pollInterval) {
            clearInterval(pollInterval);
            pollInterval = null;
        }

        // Release the video file and stream sources to free file locks in the browser
        if (videoPlayer) {
            videoPlayer.pause();
            videoPlayer.src = "";
            videoPlayer.load();
        }
        if (liveStreamFeed) {
            liveStreamFeed.src = "";
        }

        try {
            // Signal the backend to stop and clear database
            const response = await fetch(`${BACKEND_URL}/reset-engine`, { method: "POST" });
            if (response.ok) {
                console.log("Abort and database clear successfully completed.");
            }
        } catch (err) {
            console.error("Error resetting engine:", err);
        }
        
        // After database has been truncated, completely refresh the page.
        // This natively returns the upload screen, resets the charts, and empties metrics.
        window.location.reload();
    });
}

if (exportCsvBtn) {
    exportCsvBtn.addEventListener('click', () => {
        const url = currentActiveFilename 
            ? `${BACKEND_URL}/export-csv?filename=${encodeURIComponent(currentActiveFilename)}` 
            : `${BACKEND_URL}/export-csv`;
        window.location.href = url;
    });
}


