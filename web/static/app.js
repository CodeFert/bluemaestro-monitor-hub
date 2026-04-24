// Global State
let sensors = {};
let currentChart = null;
let infertilityAnswers = {};

const infertilityQuestions = [
    { id: 'patient_name', label: 'Patient Full Name', type: 'text', required: true },
    { id: 'patient_dob', label: 'Date of Birth', type: 'date', required: true },
    { id: 'partner_type', label: 'Do you have a partner contributing sperm?', type: 'select', required: true, options: ['Yes', 'No', 'Using donor sperm'] },
    { id: 'reason_for_visit', label: 'Reason for visit', type: 'multiselect', options: ['Infertility evaluation', 'Sperm insemination', 'Cycle planning', 'Other'] },
    { id: 'months_trying', label: 'How many months have you been trying to conceive?', type: 'number', required: true, min: 0 },
    { id: 'prior_pregnancy', label: 'Have you ever been pregnant?', type: 'yesno', required: true },
    { id: 'pregnancies_total', label: 'Total number of pregnancies', type: 'number', min: 0, showIf: (a) => a.prior_pregnancy === 'Yes' },
    { id: 'miscarriages', label: 'Number of miscarriages (<20 weeks)', type: 'number', min: 0, showIf: (a) => a.prior_pregnancy === 'Yes' },
    { id: 'ectopic', label: 'Any ectopic/tubal pregnancy?', type: 'yesno', showIf: (a) => a.prior_pregnancy === 'Yes' },
    { id: 'menstrual_pattern', label: 'Menstrual pattern', type: 'select', required: true, options: ['Regular periods', 'Irregular periods', 'No periods'] },
    { id: 'cycle_days', label: 'Typical cycle length (days)', type: 'number', min: 0, showIf: (a) => a.menstrual_pattern !== 'No periods' },
    { id: 'painful_periods', label: 'Severe cramping/pelvic pain with periods?', type: 'yesno' },
    { id: 'std_history', label: 'Prior sexually transmitted infections?', type: 'yesno' },
    { id: 'std_types', label: 'If yes, select all that apply', type: 'multiselect', options: ['Chlamydia', 'Gonorrhea', 'Syphilis', 'Herpes', 'HPV/genital warts', 'HIV', 'Hepatitis'], showIf: (a) => a.std_history === 'Yes' },
    { id: 'prior_testing', label: 'Have you had prior infertility testing/treatment?', type: 'yesno' },
    { id: 'prior_testing_types', label: 'Prior tests/treatments completed', type: 'multiselect', options: ['Ovulation kit tracking', 'Day 3 labs/FSH', 'HSG', 'Laparoscopy', 'IUI', 'IVF', 'Frozen embryo transfer'], showIf: (a) => a.prior_testing === 'Yes' },
    { id: 'medical_conditions', label: 'Any current medical problems?', type: 'yesno' },
    { id: 'medical_conditions_detail', label: 'List current medical problems', type: 'textarea', showIf: (a) => a.medical_conditions === 'Yes' },
    { id: 'surgery_history', label: 'Any prior surgeries?', type: 'yesno' },
    { id: 'surgery_detail', label: 'List surgeries and years', type: 'textarea', showIf: (a) => a.surgery_history === 'Yes' },
    { id: 'family_history', label: 'Family history relevant to fertility/genetics?', type: 'yesno' },
    { id: 'family_history_detail', label: 'Please describe family history', type: 'textarea', showIf: (a) => a.family_history === 'Yes' },
    { id: 'smoker', label: 'Do you smoke?', type: 'yesno' },
    { id: 'smoker_amount', label: 'How many cigarettes/day?', type: 'number', min: 0, showIf: (a) => a.smoker === 'Yes' },
    { id: 'alcohol', label: 'Do you drink alcohol?', type: 'yesno' },
    { id: 'alcohol_amount', label: 'Approximate drinks/week', type: 'number', min: 0, showIf: (a) => a.alcohol === 'Yes' },
    { id: 'male_eval', label: 'Has the male partner had a semen analysis?', type: 'yesno', showIf: (a) => a.partner_type === 'Yes' },
    { id: 'male_sti_history', label: 'Male partner STI history?', type: 'yesno', showIf: (a) => a.partner_type === 'Yes' },
    { id: 'male_health_issues', label: 'Male partner diagnosed with reproductive/urologic issues?', type: 'yesno', showIf: (a) => a.partner_type === 'Yes' },
    { id: 'goals', label: 'What would you most like help with right now?', type: 'textarea', required: true }
];

// Tab Switching logic
function switchTab(tabId, evt) {
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    
    document.getElementById(tabId).classList.add('active');
    if (evt && evt.currentTarget) {
        evt.currentTarget.classList.add('active');
    }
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
    
    prefixes.forEach(prefix => {
        // Sort items inside group numerically
        groupedStats[prefix].sort((a, b) => a._num - b._num);
        
        statsHtml += `<h3 style="margin: 1.5rem 0 1rem; color: var(--text-primary); border-bottom: 1px solid var(--panel-border); padding-bottom: 0.5rem; letter-spacing: 0.05em; text-transform: uppercase;">Incubator Chamber ${prefix}</h3>`;
        statsHtml += `<div class="stats-grid">`;
        
        statsHtml += groupedStats[prefix].map(stat => {
            // Determine color based on battery
            let battColor = stat.batt < 20 ? 'var(--danger)' : 'var(--success)';
            
            // Clean up incubator name (prevent "Incubator Incubator")
            let incName = stat.incubator || "";
            if (!incName.toLowerCase().startsWith("incubator")) {
                incName = "Incubator " + incName;
            }
            
            return `
                <div class="stat-card">
                    <div class="stat-header">
                        <span>${stat.name || stat.mac}</span>
                        <span>${incName}</span>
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
        
        statsHtml += `</div>`;
    });
    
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

function isQuestionVisible(question, answers) {
    if (!question.showIf) {
        return true;
    }
    return question.showIf(answers);
}

function handleInfertilityInputChange(id, type, value) {
    if (type === 'multiselect') {
        infertilityAnswers[id] = value;
    } else {
        infertilityAnswers[id] = value;
    }
    renderInfertilityForm();
}

function renderQuestion(question) {
    const value = infertilityAnswers[question.id];
    const requiredAsterisk = question.required ? ' <span style="color: var(--danger)">*</span>' : '';

    if (question.type === 'textarea') {
        return `
            <div class="form-group logic-question">
                <label for="${question.id}">${question.label}${requiredAsterisk}</label>
                <textarea id="${question.id}" rows="3" oninput="handleInfertilityInputChange('${question.id}', '${question.type}', this.value)">${value || ''}</textarea>
            </div>
        `;
    }

    if (question.type === 'yesno') {
        return `
            <div class="form-group logic-question">
                <label>${question.label}${requiredAsterisk}</label>
                <div class="choice-group">
                    ${['Yes', 'No'].map(opt => `
                        <label class="choice-chip">
                            <input type="radio" name="${question.id}" value="${opt}" ${value === opt ? 'checked' : ''} onchange="handleInfertilityInputChange('${question.id}', '${question.type}', this.value)">
                            <span>${opt}</span>
                        </label>
                    `).join('')}
                </div>
            </div>
        `;
    }

    if (question.type === 'select') {
        return `
            <div class="form-group logic-question">
                <label for="${question.id}">${question.label}${requiredAsterisk}</label>
                <select id="${question.id}" onchange="handleInfertilityInputChange('${question.id}', '${question.type}', this.value)">
                    <option value="">Select one</option>
                    ${question.options.map(opt => `<option value="${opt}" ${value === opt ? 'selected' : ''}>${opt}</option>`).join('')}
                </select>
            </div>
        `;
    }

    if (question.type === 'multiselect') {
        const selectedValues = Array.isArray(value) ? value : [];
        return `
            <div class="form-group logic-question">
                <label>${question.label}${requiredAsterisk}</label>
                <div class="choice-group">
                    ${question.options.map(opt => `
                        <label class="choice-chip">
                            <input type="checkbox" value="${opt}" ${selectedValues.includes(opt) ? 'checked' : ''} onchange="updateMultiselect('${question.id}')">
                            <span>${opt}</span>
                        </label>
                    `).join('')}
                </div>
            </div>
        `;
    }

    return `
        <div class="form-group logic-question">
            <label for="${question.id}">${question.label}${requiredAsterisk}</label>
            <input id="${question.id}" type="${question.type}" min="${question.min || ''}" value="${value || ''}" oninput="handleInfertilityInputChange('${question.id}', '${question.type}', this.value)">
        </div>
    `;
}

function updateMultiselect(id) {
    const checkboxes = document.querySelectorAll(`input[type="checkbox"][onchange="updateMultiselect('${id}')"]`);
    const values = Array.from(checkboxes).filter(cb => cb.checked).map(cb => cb.value);
    handleInfertilityInputChange(id, 'multiselect', values);
}

function renderInfertilityForm() {
    const container = document.getElementById('infertility-form-fields');
    if (!container) {
        return;
    }

    const visibleQuestions = infertilityQuestions.filter((q) => isQuestionVisible(q, infertilityAnswers));
    container.innerHTML = visibleQuestions.map(renderQuestion).join('');

    const answered = visibleQuestions.filter((q) => {
        const value = infertilityAnswers[q.id];
        if (Array.isArray(value)) {
            return value.length > 0;
        }
        return value !== undefined && value !== null && String(value).trim() !== '';
    }).length;

    const progressNode = document.getElementById('form-progress');
    if (progressNode) {
        progressNode.textContent = `Progress: ${answered}/${visibleQuestions.length} answered`;
    }
}

function resetInfertilityForm() {
    infertilityAnswers = {};
    renderInfertilityForm();
}

// Init
loadSettings();
loadSensors();
loadDashboard();
renderInfertilityForm();
// Auto-refresh dashboard every 10 seconds
setInterval(loadDashboard, 10000);
