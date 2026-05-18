// Global State
let sensors = {};
let editingMac = null;
let currentChart = null;
let globalHistory = [];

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
    document.getElementById('location').value = data.location || '';
    
    const locationDisplay = document.getElementById('location-name');
    if (locationDisplay) {
        locationDisplay.innerText = data.location || 'System Monitor';
    }
    
    if (document.getElementById('twilio_sid')) {
        document.getElementById('twilio_sid').value = data.twilio_account_sid || '';
        document.getElementById('twilio_token').value = data.twilio_auth_token || '';
        document.getElementById('twilio_from').value = data.twilio_from_number || '';
        document.getElementById('twilio_contacts').value = data.escalation_contacts || '';
    }
}

// Save Settings
async function saveSettings(e) {
    e.preventDefault();
    const payload = {
        webhook_url: document.getElementById('webhook_url').value,
        location: document.getElementById('location').value,
        min_temp: parseFloat(document.getElementById('min_temp').value),
        max_temp: parseFloat(document.getElementById('max_temp').value),
        log_interval: parseInt(document.getElementById('log_interval').value),
        enable_local_db: true
    };
    
    if (document.getElementById('twilio_sid')) {
        payload.twilio_account_sid = document.getElementById('twilio_sid').value;
        payload.twilio_auth_token = document.getElementById('twilio_token').value;
        payload.twilio_from_number = document.getElementById('twilio_from').value;
        payload.escalation_contacts = document.getElementById('twilio_contacts').value;
    }
    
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
                    <button class="btn btn-primary btn-sm" onclick="editSensor('${mac}')" style="padding: 0.4rem 0.8rem; font-size: 0.85rem; margin-right: 0.5rem;">Edit</button>
                    <button class="btn btn-danger btn-sm" onclick="deleteSensor('${mac}')" style="padding: 0.4rem 0.8rem; font-size: 0.85rem;">Delete</button>
                </td>
            </tr>
        `;
    }
    
    const searchSelect = document.getElementById('search-mac');
    if (searchSelect) {
        searchSelect.innerHTML = '<option value="">All Sensors</option>';
        for (const [mac, details] of Object.entries(sensors)) {
            searchSelect.innerHTML += `<option value="${mac}">${details.name} (${mac})</option>`;
        }
    }
}

// Sensor Modal Logic
function showAddSensorModal() {
    editingMac = null;
    document.getElementById('sensor-modal').style.display = 'flex';
    document.getElementById('sensor-form').reset();
}

function editSensor(mac) {
    const details = sensors[mac];
    if (!details) return;
    
    editingMac = mac;
    document.getElementById('sensor_mac').value = mac;
    document.getElementById('sensor_name').value = details.name;
    document.getElementById('sensor_incubator').value = details.incubator;
    
    document.getElementById('sensor-modal').style.display = 'flex';
}

function closeModal() {
    document.getElementById('sensor-modal').style.display = 'none';
}

async function saveSensor(e) {
    e.preventDefault();
    let mac = document.getElementById('sensor_mac').value.toUpperCase().replace(/:/g, '').trim();
    const name = document.getElementById('sensor_name').value.trim();
    const incubator = document.getElementById('sensor_incubator').value.trim();
    
    // If the MAC address was edited, delete the old reference
    if (editingMac && editingMac !== mac) {
        delete sensors[editingMac];
    }
    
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
    const hours = document.getElementById('summary-timeframe').value;

    // Fetch live current readings (fast indexed query) and historical chart data in parallel.
    // If history is slow/times out, the cards still show current values from /api/live.
    const [liveRes, histRes] = await Promise.all([
        fetch('/api/live'),
        fetch(`/api/history?hours=${hours}`)
    ]);

    const liveData = await liveRes.json();
    const history = await histRes.json();
    globalHistory = history;

    // Build latestByMac from live endpoint (always up-to-date, fast)
    const latestByMac = {};
    liveData.forEach(item => { latestByMac[item.mac] = item; });
    // Fall back to history data for any sensor not in live
    history.forEach(item => {
        if (!latestByMac[item.mac]) latestByMac[item.mac] = item;
    });

    if (Object.keys(latestByMac).length === 0) {
        document.getElementById('live-stats').innerHTML = '<p style="color: var(--text-secondary); width: 100%; text-align: center; padding: 2rem;">Waiting for incoming sensor data...</p>';
        return;
    }

    const statsArray = Object.values(latestByMac);
    
    // Group by prefix (e.g. "A", "B")
    const groupedStats = {};
    statsArray.forEach(stat => {
        const name = stat.name || stat.mac;
        let prefix = 'Other';
        let num = 0;
        
        // Extract letters and numbers (e.g. A10 -> prefix A, num 10)
        const match = name.match(/^([a-zA-Z]+)\s*(\d+)?/i);
        if (match) {
            prefix = match[1].toUpperCase();
            num = match[2] ? parseInt(match[2], 10) : 0;
        }
        
        stat._num = num;
        if (!groupedStats[prefix]) groupedStats[prefix] = [];
        groupedStats[prefix].push(stat);
    });
    
    const prefixes = Object.keys(groupedStats).sort();
    let statsHtml = '';
    
    // Compute stats
    const getStats = (dataPoints) => {
        if (!dataPoints || !dataPoints.length) return {max: '--', min: '--', mean: '--', median: '--', sd: '--'};
        const sorted = [...dataPoints].filter(v => v !== null && !isNaN(v)).sort((a,b) => a-b);
        if (!sorted.length) return {max: '--', min: '--', mean: '--', median: '--', sd: '--'};
        const max = sorted[sorted.length-1];
        const min = sorted[0];
        const sum = sorted.reduce((a,b)=>a+b, 0);
        const mean = sum / sorted.length;
        let median = sorted[Math.floor(sorted.length/2)];
        if (sorted.length % 2 === 0) median = (sorted[sorted.length/2 - 1] + sorted[sorted.length/2]) / 2;
        const variance = sorted.reduce((a,b)=>a + Math.pow(b-mean, 2), 0) / Math.max(1, sorted.length-1);
        const sd = Math.sqrt(variance);
        return { max: max.toFixed(1), min: min.toFixed(1), mean: mean.toFixed(1), median: median.toFixed(1), sd: sd.toFixed(2) };
    };
    
    // Populate chart filter options while looping prefixes
    let chartFilterHtml = '<option value="ALL">All Chambers</option>';
    
    prefixes.forEach(prefix => {
        chartFilterHtml += `<optgroup label="Incubator Chamber ${prefix}">`;
        chartFilterHtml += `<option value="PREFIX_${prefix}">All Chamber ${prefix}</option>`;
        
        groupedStats[prefix].forEach(stat => {
            const incName = stat.incubator || stat.mac;
            chartFilterHtml += `<option value="MAC_${stat.mac}">  Incubator ${incName.replace(/^Incubator\s+/i, '')}</option>`;
        });
        
        chartFilterHtml += `</optgroup>`;
        
        // Compute group summary using complete history array (since history represents the selected timeframe)
        const groupDataPoints = history.filter(h => {
             const hName = h.name || h.mac;
             const hMatch = hName.match(/^([a-zA-Z]+)\s*(\d+)?/i);
             return hMatch && hMatch[1].toUpperCase() === prefix;
        }).map(h => h.temp);
        
        const stats = getStats(groupDataPoints);
        const timeOption = document.getElementById('summary-timeframe').selectedOptions[0];
        const timeText = timeOption ? timeOption.text : 'Summary';

        // Sort items inside group numerically
        groupedStats[prefix].sort((a, b) => a._num - b._num);
        
        statsHtml += `<div style="display: flex; justify-content: space-between; align-items: flex-end; margin: 1.5rem 0 1rem; border-bottom: 1px solid var(--panel-border); padding-bottom: 0.5rem; flex-wrap: wrap; gap: 1rem;">`;
        statsHtml += `<h3 style="color: var(--text-primary); letter-spacing: 0.05em; text-transform: uppercase; margin: 0;">Incubator Chamber ${prefix}</h3>`;
        statsHtml += `<div style="background: rgba(59, 130, 246, 0.1); border: 1px solid rgba(59, 130, 246, 0.2); padding: 0.4rem 0.8rem; border-radius: 6px; font-size: 0.85rem; color: #a5b4fc;">
            ${timeText}: <b>Max</b> ${stats.max}°C &nbsp;|&nbsp; <b>Min</b> ${stats.min}°C &nbsp;|&nbsp; <b>Mean</b> ${stats.mean}°C &nbsp;|&nbsp; <b>Median</b> ${stats.median}°C &nbsp;|&nbsp; <span title="Standard Deviation"><b>SD</b> ${stats.sd}</span>
        </div>`;
        statsHtml += `</div>`;
        
        statsHtml += `<div class="stats-grid">`;
        
        statsHtml += groupedStats[prefix].map(stat => {
            // Determine color based on battery
            const batt = parseInt(stat.batt) || 0;
            const temp = parseFloat(stat.temp) || 0;
            const hum = parseFloat(stat.hum) || 0;
            
            let battColor = batt < 20 ? 'var(--danger)' : 'var(--success)';
            
            // Clean up incubator name (prevent "Incubator Incubator")
            let incName = stat.incubator || "";
            if (incName && !incName.toLowerCase().startsWith("incubator")) {
                incName = "Incubator " + incName;
            }
            
            return `
                <div class="stat-card">
                    <div class="stat-header">
                        <span>${stat.name || stat.mac}</span>
                        <span>${incName}</span>
                    </div>
                    <div class="stat-value" style="color: ${temp > 39 || temp < 35 ? 'var(--danger)' : 'var(--text-primary)'}">
                        ${temp.toFixed(1)}<span class="stat-unit">°C</span>
                    </div>
                    <div class="stat-sub">
                        <span>Humidity: ${hum.toFixed(1)}%</span>
                        <span style="color: ${battColor}">Batt: ${batt}%</span>
                    </div>
                    <div style="font-size: 0.75rem; color: rgba(255,255,255,0.3); margin-top: 0.5rem;">
                        Last updated: ${new Date(stat.timestamp.endsWith('Z') ? stat.timestamp : stat.timestamp + 'Z').toLocaleTimeString([], {hour: '2-digit', minute:'2-digit', second:'2-digit'})}
                    </div>
                </div>
            `;
        }).join('');
        
        statsHtml += `</div>`;
    });
    
    const filterEl = document.getElementById('chart-filter');
    const currentFilter = filterEl.value;
    filterEl.innerHTML = chartFilterHtml;
    // Retain filter selection across refreshes
    if (Array.from(filterEl.options).some(o => o.value === currentFilter)) {
        filterEl.value = currentFilter;
    }
    
    document.getElementById('live-stats').innerHTML = statsHtml;
    
    // Draw Chart
    renderFilteredChart();
}

function renderFilteredChart() {
    drawChart(globalHistory);
}

function drawChart(history) {
    const filterVal = document.getElementById('chart-filter').value;
    const ctx = document.getElementById('mainChart').getContext('2d');
    
    // Group history by MAC
    const grouped = {};
    history.forEach(item => {
        const name = item.name || item.mac;
        let prefix = 'Other';
        const match = name.match(/^([a-zA-Z]+)\s*(\d+)?/i);
        if (match) prefix = match[1].toUpperCase();

        if (filterVal === 'ALL') {
            // Include everything
        } else if (filterVal.startsWith('PREFIX_')) {
            const tgtPrefix = filterVal.split('_')[1];
            if (prefix !== tgtPrefix) return;
        } else if (filterVal.startsWith('MAC_')) {
            const tgtMac = filterVal.split('_')[1];
            if (item.mac !== tgtMac) return;
        } else {
            // Fallback for old select values if browser cached it
            if (filterVal !== prefix) return;
        }

        let ts = item.timestamp;
        if (!ts.endsWith('Z') && !ts.includes('+') && !ts.includes('-0')) {
            ts += 'Z'; // Treat naive timestamps as UTC
        }
        if(!grouped[item.mac]) grouped[item.mac] = { name: name, data: [] };
        grouped[item.mac].data.push({ x: new Date(ts), y: item.temp });
    });
    
    const datasets = Object.values(grouped).map((group, index) => {
        const colors = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#ef4444', '#06b6d4', '#84cc16', '#f97316', '#14b8a6'];
        group.data.sort((a, b) => a.x - b.x);  // Sort by time so lines connect properly
        return {
            label: group.name,
            data: group.data,
            borderColor: colors[index % colors.length],
            backgroundColor: 'transparent',
            borderWidth: 2,
            tension: 0.3,
            pointRadius: 2,
            showLine: true,
            fill: false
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

// Search History Logic
async function executeSearch(e) {
    if(e) e.preventDefault();
    const mac = document.getElementById('search-mac').value;
    let startLocal = document.getElementById('search-start').value;
    let endLocal = document.getElementById('search-end').value;
    const tbody = document.getElementById('search-table-body');
    const cnt = document.getElementById('search-results-count');
    
    tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; color: var(--text-secondary);">Querying database...</td></tr>';
    
    let qParts = [];
    if (mac) qParts.push(`mac=${mac}`);
    if (startLocal) {
        // Enforce the start of the selected day (mid-night local)
        const d = new Date(startLocal + "T00:00:00");
        qParts.push(`start=${d.toISOString()}`);
    }
    if (endLocal) {
        // Enforce the end of the selected day (23:59:59 local)
        const d = new Date(endLocal + "T23:59:59");
        qParts.push(`end=${d.toISOString()}`);
    }
    
    // Enforce safety limits
    let url = '/api/history?limit=1000'; 
    if (qParts.length > 0) url = `/api/history?${qParts.join('&')}&limit=5000`;
    
    try {
        const res = await fetch(url);
        const data = await res.json();
        
        cnt.innerText = `Results (${data.length})`;
        if (data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; color: var(--text-secondary);">No records found.</td></tr>';
            return;
        }
        
        tbody.innerHTML = data.map(stat => {
            let ts = stat.timestamp;
            if (!ts.endsWith('Z') && !ts.includes('+') && !ts.includes('-0')) ts += 'Z';
            return `<tr>
                <td style="font-size: 0.85rem; color: var(--text-secondary);">${new Date(ts).toLocaleString()}</td>
                <td>${stat.name || stat.mac} (Incubator ${stat.incubator})</td>
                <td style="color: ${stat.temp > 39 || stat.temp < 35 ? 'var(--danger)' : 'inherit'}">${stat.temp.toFixed(1)}</td>
                <td>${stat.hum.toFixed(1)}</td>
                <td>${stat.batt}%</td>
            </tr>`;
        }).join('');
    } catch(err) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; color: var(--danger);">Error fetching data. Check connection.</td></tr>';
    }
}

function exportCSV() {
    const table = document.getElementById("search-table-body");
    const rows = Array.from(table.rows);
    if(rows.length === 0 || rows[0].cells.length === 1) return alert('No data to export!');
    
    let csvContent = "data:text/csv;charset=utf-8,Time,Sensor,Temperature,Humidity,Battery\n";
    rows.forEach(row => {
        const rowData = Array.from(row.cells).map(cell => cell.innerText.replace(/,/g, ''));
        csvContent += rowData.join(",") + "\n";
    });
    
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `bluemaestro_historical_${new Date().toISOString().substring(0,10)}.csv`);
    document.body.appendChild(link);
    link.click();
    link.remove();
}

function applyDatePreset() {
    const days = document.getElementById('search-preset').value;
    if (!days) return;
    
    const end = new Date();
    const start = new Date();
    start.setDate(end.getDate() - parseInt(days));
    
    const fmt = (d) => {
        const mm = String(d.getMonth() + 1).padStart(2, '0');
        const dd = String(d.getDate()).padStart(2, '0');
        return `${d.getFullYear()}-${mm}-${dd}`;
    };
    
    document.getElementById('search-start').value = fmt(start);
    document.getElementById('search-end').value = fmt(end);
}

// Init
loadSettings();
loadSensors();
loadDashboard();
// Auto-refresh dashboard every 10 seconds
setInterval(loadDashboard, 10000);
