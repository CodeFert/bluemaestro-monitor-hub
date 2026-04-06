// Global State
let sensors = {};
let currentChart = null;

// Tab Switching logic
function switchTab(tabId) {
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    
    document.getElementById(tabId).classList.add('active');
    event.currentTarget.classList.add('active');
}

// Fetch and Render Settings
async function loadSettings() {
    const res = await fetch('/api/settings');
    const data = await res.json();
    
    document.getElementById('webhook_url').value = data.webhook_url || '';
    document.getElementById('min_temp').value = data.min_temp;
    document.getElementById('max_temp').value = data.max_temp;
    document.getElementById('log_interval').value = data.log_interval;
}

// Save Settings
async function saveSettings(e) {
    e.preventDefault();
    const payload = {
        webhook_url: document.getElementById('webhook_url').value,
        min_temp: parseFloat(document.getElementById('min_temp').value),
        max_temp: parseFloat(document.getElementById('max_temp').value),
        log_interval: parseInt(document.getElementById('log_interval').value),
        enable_local_db: true
    };
    
    await fetch('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    });
    alert('Configuration saved!');
}

// Fetch and Render Sensors
async function loadSensors() {
    const res = await fetch('/api/sensors');
    sensors = await res.json();
    
    const tbody = document.getElementById('sensors-table-body');
    tbody.innerHTML = '';
    
    for (const [mac, details] of Object.entries(sensors)) {
        tbody.innerHTML += `
            <tr>
                <td style="font-family: monospace;">${mac}</td>
                <td>${details.name}</td>
                <td>Incubator ${details.incubator}</td>
                <td>
                    <button class="btn btn-danger btn-sm" onclick="deleteSensor('${mac}')" style="padding: 0.4rem 0.8rem; font-size: 0.85rem;">Delete</button>
                </td>
            </tr>
        `;
    }
}

// Sensor Modal Logic
function showAddSensorModal() {
    document.getElementById('sensor-modal').style.display = 'flex';
    document.getElementById('sensor-form').reset();
}

function closeModal() {
    document.getElementById('sensor-modal').style.display = 'none';
}

async function saveSensor(e) {
    e.preventDefault();
    let mac = document.getElementById('sensor_mac').value.toUpperCase().replace(/:/g, '');
    const name = document.getElementById('sensor_name').value;
    const incubator = document.getElementById('sensor_incubator').value;
    
    sensors[mac] = { name, incubator };
    
    await fetch('/api/sensors', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(sensors)
    });
    
    closeModal();
    loadSensors();
}

async function deleteSensor(mac) {
    if(confirm('Remove this sensor?')) {
        delete sensors[mac];
        await fetch('/api/sensors', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(sensors)
        });
        loadSensors();
    }
}

// Fetch and Render Dashboard (History Mode)
async function loadDashboard() {
    const res = await fetch('/api/history?limit=200');
    const history = await res.json();
    
    if (history.length === 0) {
        document.getElementById('live-stats').innerHTML = '<p style="color: var(--text-secondary); width: 100%; text-align: center; padding: 2rem;">Waiting for incoming sensor data...</p>';
        return;
    }
    
    // Group by MAC to get latest stats
    const latestByMac = {};
    history.forEach(item => {
        latestByMac[item.mac] = item; // Overwrites until the end of loop
    });
    
    const statsHtml = Object.values(latestByMac).map(stat => {
        // Determine color based on battery
        let battColor = stat.batt < 20 ? 'var(--danger)' : 'var(--success)';
        return `
            <div class="stat-card">
                <div class="stat-header">
                    <span>${stat.name || stat.mac}</span>
                    <span>Incubator ${stat.incubator}</span>
                </div>
                <div class="stat-value" style="color: ${stat.temp > 39 || stat.temp < 35 ? 'var(--danger)' : 'var(--text-primary)'}">
                    ${stat.temp.toFixed(1)}<span class="stat-unit">°C</span>
                </div>
                <div class="stat-sub">
                    <span>Humidity: ${stat.hum.toFixed(1)}%</span>
                    <span style="color: ${battColor}">Batt: ${stat.batt}%</span>
                </div>
                <div style="font-size: 0.75rem; color: rgba(255,255,255,0.3); margin-top: 0.5rem;">
                    Last updated: ${new Date(stat.timestamp).toLocaleTimeString()}
                </div>
            </div>
        `;
    }).join('');
    
    document.getElementById('live-stats').innerHTML = statsHtml;
    
    // Draw Chart
    drawChart(history);
}

function drawChart(history) {
    const ctx = document.getElementById('mainChart').getContext('2d');
    
    // Group history by MAC
    const grouped = {};
    history.forEach(item => {
        if(!grouped[item.mac]) grouped[item.mac] = { name: item.name || item.mac, data: [] };
        grouped[item.mac].data.push({ x: new Date(item.timestamp), y: item.temp });
    });
    
    const datasets = Object.values(grouped).map((group, index) => {
        const colors = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899'];
        return {
            label: group.name,
            data: group.data,
            borderColor: colors[index % colors.length],
            backgroundColor: 'transparent',
            borderWidth: 2,
            tension: 0.4,
            pointRadius: 1
        };
    });
    
    if (currentChart) {
        currentChart.destroy();
    }
    
    currentChart = new Chart(ctx, {
        type: 'line',
        data: { datasets: datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    type: 'time',
                    time: { unit: 'minute' },
                    grid: { color: 'rgba(255,255,255,0.05)' },
                    ticks: { color: '#9da3ad' }
                },
                y: {
                    grid: { color: 'rgba(255,255,255,0.05)' },
                    ticks: { color: '#9da3ad' }
                }
            },
            plugins: {
                legend: { labels: { color: '#f0f2f5' } }
            }
        }
    });
}

// Init
loadSettings();
loadSensors();
loadDashboard();
// Auto-refresh dashboard every 10 seconds
setInterval(loadDashboard, 10000);
