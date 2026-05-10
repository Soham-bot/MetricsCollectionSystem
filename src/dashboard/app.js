/**
 * MetricsHub — Dashboard Application
 * ═══════════════════════════════════════════════════════════════
 * Real-time metrics visualization, alerting, and query explorer
 */

// ── Constants ────────────────────────────────────────────────────────────────
const API_BASE = '';
const REFRESH_INTERVAL = 5000;  // Dashboard refresh every 5 seconds
const CHART_MAX_POINTS = 60;    // Max data points per chart series

// ── Chart Color Palette ──────────────────────────────────────────────────────
const COLORS = {
    blue:   { line: '#3b82f6', fill: 'rgba(59, 130, 246, 0.1)' },
    purple: { line: '#8b5cf6', fill: 'rgba(139, 92, 246, 0.1)' },
    cyan:   { line: '#06b6d4', fill: 'rgba(6, 182, 212, 0.1)' },
    green:  { line: '#10b981', fill: 'rgba(16, 185, 129, 0.1)' },
    amber:  { line: '#f59e0b', fill: 'rgba(245, 158, 11, 0.1)' },
    red:    { line: '#ef4444', fill: 'rgba(239, 68, 68, 0.1)' },
    pink:   { line: '#ec4899', fill: 'rgba(236, 72, 153, 0.1)' },
};

const SERVICE_COLORS = {
    'api-gateway':       COLORS.blue,
    'auth-service':      COLORS.purple,
    'payment-service':   COLORS.amber,
    'database-primary':  COLORS.cyan,
    'cache-server':      COLORS.green,
};

// ── Global State ─────────────────────────────────────────────────────────────
let charts = {};
let queryChart = null;
let refreshTimer = null;
let startTime = Date.now();
let chartRanges = { cpu: 300, memory: 300, latency: 300, error: 300 };

// ══════════════════════════════════════════════════════════════════════════════
//  INITIALIZATION
// ══════════════════════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initCharts();
    loadDashboard();

    // Start auto-refresh
    refreshTimer = setInterval(loadDashboard, REFRESH_INTERVAL);

    // Start uptime counter
    setInterval(updateUptime, 1000);
});

// ── Navigation ───────────────────────────────────────────────────────────────
function initNavigation() {
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            const tabName = tab.dataset.tab;
            switchTab(tabName);
        });
    });
}

function switchTab(tabName) {
    // Update nav buttons
    document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
    document.querySelector(`[data-tab="${tabName}"]`).classList.add('active');

    // Update content
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    document.getElementById(`tab-${tabName}`).classList.add('active');

    // Load tab-specific data
    if (tabName === 'alerts') loadAlerts();
    if (tabName === 'services') loadServices();
    if (tabName === 'charts') loadChartsData();
}

// ── Uptime Display ───────────────────────────────────────────────────────────
function updateUptime() {
    const el = document.getElementById('uptime-display');
    if (!el || !window._serverUptime) return;

    const uptime = window._serverUptime + (Date.now() - window._lastFetch) / 1000;
    const hours = Math.floor(uptime / 3600);
    const mins = Math.floor((uptime % 3600) / 60);
    const secs = Math.floor(uptime % 60);
    el.textContent = `Uptime: ${String(hours).padStart(2, '0')}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

// ══════════════════════════════════════════════════════════════════════════════
//  DATA FETCHING
// ══════════════════════════════════════════════════════════════════════════════

async function apiFetch(endpoint) {
    try {
        const res = await fetch(`${API_BASE}${endpoint}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return await res.json();
    } catch (err) {
        console.error(`API Error [${endpoint}]:`, err);
        return null;
    }
}

async function loadDashboard() {
    const data = await apiFetch('/api/dashboard');
    if (!data) return;

    window._serverUptime = data.stats.uptime_seconds;
    window._lastFetch = Date.now();

    // Update stats
    updateStats(data.stats);

    // Update overview charts with latest metrics
    updateOverviewCharts(data.latest_metrics);

    // Update alert badge
    const firingCount = data.stats.firing_alerts;
    const badge = document.getElementById('alert-badge');
    if (firingCount > 0) {
        badge.style.display = 'inline';
        badge.textContent = firingCount;
    } else {
        badge.style.display = 'none';
    }
}

function updateStats(stats) {
    animateValue('stat-total-metrics', stats.total_metrics);
    animateValue('stat-data-points', formatNumber(stats.total_data_points));
    animateValue('stat-services', stats.total_services);
    animateValue('stat-ingestion-rate', `${stats.ingestion_rate}/s`);
    animateValue('stat-alerts', stats.total_alerts);

    const firingEl = document.getElementById('stat-firing');
    firingEl.textContent = stats.firing_alerts;
    firingEl.style.color = stats.firing_alerts > 0 ? '#ef4444' : '#10b981';
}

function animateValue(elementId, value) {
    const el = document.getElementById(elementId);
    if (el) el.textContent = value;
}

function formatNumber(num) {
    if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M';
    if (num >= 1000) return (num / 1000).toFixed(1) + 'K';
    return num.toString();
}

// ══════════════════════════════════════════════════════════════════════════════
//  CHARTS
// ══════════════════════════════════════════════════════════════════════════════

// ── Chart.js Global Defaults ─────────────────────────────────────────────────
Chart.defaults.color = '#94a3b8';
Chart.defaults.borderColor = 'rgba(255,255,255,0.06)';
Chart.defaults.font.family = "'Inter', sans-serif";
Chart.defaults.font.size = 11;
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.legend.labels.pointStyleWidth = 8;
Chart.defaults.plugins.legend.labels.boxHeight = 6;
Chart.defaults.animation.duration = 600;

function createTimeSeriesChart(canvasId, label, color, yLabel = '', suggestedMax = null) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;

    const config = {
        type: 'line',
        data: {
            datasets: []
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: {
                    position: 'top',
                    align: 'end',
                    labels: { padding: 12 }
                },
                tooltip: {
                    backgroundColor: 'rgba(17, 24, 39, 0.95)',
                    borderColor: 'rgba(255,255,255,0.1)',
                    borderWidth: 1,
                    padding: 10,
                    titleFont: { weight: '600' },
                    bodyFont: { family: "'JetBrains Mono', monospace", size: 12 },
                    callbacks: {
                        label: function(ctx) {
                            return `${ctx.dataset.label}: ${ctx.parsed.y.toFixed(2)}${yLabel ? ' ' + yLabel : ''}`;
                        }
                    }
                }
            },
            scales: {
                x: {
                    type: 'time',
                    time: {
                        unit: 'minute',
                        displayFormats: { minute: 'HH:mm', second: 'HH:mm:ss' },
                        tooltipFormat: 'HH:mm:ss'
                    },
                    grid: { display: false },
                    ticks: { maxTicksLimit: 8 }
                },
                y: {
                    beginAtZero: true,
                    suggestedMax: suggestedMax,
                    grid: {
                        color: 'rgba(255,255,255,0.04)',
                        drawBorder: false
                    },
                    ticks: {
                        callback: (value) => `${value}${yLabel}`
                    }
                }
            },
            elements: {
                point: { radius: 0, hitRadius: 10, hoverRadius: 4 },
                line: { tension: 0.35, borderWidth: 2 }
            }
        }
    };

    return new Chart(ctx, config);
}

function initCharts() {
    // Overview charts
    charts.overviewCpu = createTimeSeriesChart('overview-cpu-chart', 'CPU', COLORS.blue, '%', 100);
    charts.overviewMemory = createTimeSeriesChart('overview-memory-chart', 'Memory', COLORS.green, '%', 100);

    // Detailed charts
    charts.cpu = createTimeSeriesChart('chart-cpu', 'CPU', COLORS.blue, '%', 100);
    charts.memory = createTimeSeriesChart('chart-memory', 'Memory', COLORS.green, '%', 100);
    charts.latency = createTimeSeriesChart('chart-latency', 'Latency', COLORS.amber, 'ms');
    charts.error = createTimeSeriesChart('chart-error', 'Error Rate', COLORS.red, '%');
}

function updateOverviewCharts(latestMetrics) {
    if (!latestMetrics || latestMetrics.length === 0) return;

    const now = new Date();

    // Group by service
    const cpuByService = {};
    const memByService = {};

    latestMetrics.forEach(m => {
        const service = m.labels.service || 'unknown';
        if (m.metric_name === 'cpu_usage') cpuByService[service] = m.value;
        if (m.metric_name === 'memory_usage') memByService[service] = m.value;
    });

    // Update overview CPU chart
    updateRealtimeChart(charts.overviewCpu, cpuByService, now);
    updateRealtimeChart(charts.overviewMemory, memByService, now);
}

function updateRealtimeChart(chart, serviceValues, timestamp) {
    if (!chart) return;

    const serviceNames = Object.keys(serviceValues);

    serviceNames.forEach(service => {
        let dataset = chart.data.datasets.find(d => d.label === service);

        if (!dataset) {
            const color = SERVICE_COLORS[service] || COLORS.purple;
            dataset = {
                label: service,
                data: [],
                borderColor: color.line,
                backgroundColor: color.fill,
                fill: true,
            };
            chart.data.datasets.push(dataset);
        }

        dataset.data.push({ x: timestamp, y: serviceValues[service] });

        // Trim old points
        if (dataset.data.length > CHART_MAX_POINTS) {
            dataset.data.shift();
        }
    });

    chart.update('none');
}

// ── Detailed Charts ──────────────────────────────────────────────────────────

async function loadChartsData() {
    const metricMap = {
        cpu: 'cpu_usage',
        memory: 'memory_usage',
        latency: 'request_latency_ms',
        error: 'error_rate'
    };

    for (const [chartKey, metricName] of Object.entries(metricMap)) {
        const chart = charts[chartKey];
        if (!chart) continue;

        const range = chartRanges[chartKey] || 300;
        const now = Date.now() / 1000;
        const start = now - range;
        const interval = Math.max(10, Math.floor(range / 60));

        const services = ['api-gateway', 'auth-service', 'payment-service', 'database-primary', 'cache-server'];

        chart.data.datasets = [];

        for (const service of services) {
            const data = await apiFetch(
                `/api/query?metric_name=${metricName}&aggregation=avg&interval=${interval}&start_time=${start}&end_time=${now}&service=${service}`
            );

            if (data && data.data_points && data.data_points.length > 0) {
                const color = SERVICE_COLORS[service] || COLORS.purple;
                chart.data.datasets.push({
                    label: service,
                    data: data.data_points.map(p => ({ x: new Date(p.timestamp * 1000), y: p.value })),
                    borderColor: color.line,
                    backgroundColor: color.fill,
                    fill: true,
                });
            }
        }

        chart.update();
    }
}

function updateChartRange(chartKey, range, btnEl) {
    chartRanges[chartKey] = range;

    // Update button styles
    btnEl.parentElement.querySelectorAll('.chart-btn').forEach(b => b.classList.remove('active'));
    btnEl.classList.add('active');

    loadChartsData();
}

// ══════════════════════════════════════════════════════════════════════════════
//  SERVICES
// ══════════════════════════════════════════════════════════════════════════════

async function loadServices() {
    const [services, latestMetrics] = await Promise.all([
        apiFetch('/api/services'),
        apiFetch('/api/metrics/latest')
    ]);

    const grid = document.getElementById('services-grid');
    if (!services || services.length === 0) {
        grid.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">🖥️</div>
                <div class="empty-state-text">No services reporting yet. Wait a few seconds...</div>
            </div>`;
        return;
    }

    // Group latest metrics by service
    const metricsByService = {};
    if (latestMetrics) {
        latestMetrics.forEach(m => {
            const svc = m.labels.service;
            if (!svc) return;
            if (!metricsByService[svc]) metricsByService[svc] = {};
            metricsByService[svc][m.metric_name] = m.value;
        });
    }

    grid.innerHTML = services.map(svc => {
        const metrics = metricsByService[svc.service_name] || {};
        const cpu = metrics.cpu_usage;
        const mem = metrics.memory_usage;

        let statusClass = 'healthy';
        let statusText = 'Healthy';
        if (cpu > 80 || mem > 90) { statusClass = 'critical'; statusText = 'Critical'; }
        else if (cpu > 60 || mem > 75) { statusClass = 'warning'; statusText = 'Warning'; }

        const lastSeen = timeSince(svc.last_seen);

        return `
            <div class="service-card slide-up" id="service-card-${svc.service_name}">
                <div class="service-header">
                    <div class="service-name">🖥️ ${svc.service_name}</div>
                    <span class="service-status ${statusClass}">${statusText}</span>
                </div>
                <div class="service-metrics">
                    <div class="service-metric">
                        <span class="service-metric-label">CPU</span>
                        <span class="service-metric-value" style="color: ${getMetricColor(cpu, 80, 60)}">${cpu != null ? cpu.toFixed(1) + '%' : '—'}</span>
                    </div>
                    <div class="service-metric">
                        <span class="service-metric-label">Memory</span>
                        <span class="service-metric-value" style="color: ${getMetricColor(mem, 90, 75)}">${mem != null ? mem.toFixed(1) + '%' : '—'}</span>
                    </div>
                    <div class="service-metric">
                        <span class="service-metric-label">Metrics</span>
                        <span class="service-metric-value">${svc.metrics_count}</span>
                    </div>
                    <div class="service-metric">
                        <span class="service-metric-label">Last Seen</span>
                        <span class="service-metric-value">${lastSeen}</span>
                    </div>
                </div>
            </div>`;
    }).join('');
}

function getMetricColor(value, critThreshold, warnThreshold) {
    if (value == null) return '#94a3b8';
    if (value > critThreshold) return '#ef4444';
    if (value > warnThreshold) return '#f59e0b';
    return '#10b981';
}

function timeSince(timestamp) {
    const seconds = Math.floor(Date.now() / 1000 - timestamp);
    if (seconds < 5) return 'just now';
    if (seconds < 60) return `${seconds}s ago`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
    return `${Math.floor(seconds / 3600)}h ago`;
}

// ══════════════════════════════════════════════════════════════════════════════
//  ALERTS
// ══════════════════════════════════════════════════════════════════════════════

async function loadAlerts() {
    const [alerts, recentEvents] = await Promise.all([
        apiFetch('/api/alerts'),
        apiFetch('/api/alerts/recent')
    ]);

    renderAlertRules(alerts);
    renderAlertHistory(recentEvents);
}

function renderAlertRules(alerts) {
    const container = document.getElementById('alerts-list');
    if (!alerts || alerts.length === 0) {
        container.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">🔔</div>
                <div class="empty-state-text">No alert rules configured</div>
            </div>`;
        return;
    }

    container.innerHTML = alerts.map(alert => `
        <div class="alert-rule-card ${alert.status}" id="alert-${alert.alert_id}">
            <div class="alert-info">
                <div class="alert-name">
                    ${alert.status === 'firing' ? '🔥' : alert.status === 'resolved' ? '✅' : '✓'}
                    ${alert.alert_name}
                </div>
                <div class="alert-condition">
                    ${alert.metric_name} ${alert.condition} ${alert.threshold}
                    ${alert.message ? ` — ${alert.message}` : ''}
                </div>
            </div>
            <div class="alert-meta">
                <span class="severity-badge ${alert.severity}">${alert.severity}</span>
                <span class="alert-status-badge ${alert.status}">${alert.status}</span>
                <button class="delete-alert-btn" onclick="deleteAlert('${alert.alert_id}')" title="Delete alert">🗑️</button>
            </div>
        </div>
    `).join('');
}

function renderAlertHistory(events) {
    const timeline = document.getElementById('alert-history-timeline');
    if (!events || events.length === 0) {
        timeline.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">📜</div>
                <div class="empty-state-text">No alert events yet. Alerts will appear here when rules are triggered.</div>
            </div>`;
        return;
    }

    timeline.innerHTML = events.map(event => {
        const time = new Date(event.timestamp * 1000).toLocaleTimeString();
        return `
            <div class="timeline-item ${event.status}">
                <div class="timeline-time">${time}</div>
                <div class="timeline-message">
                    <strong>${event.alert_name}</strong> — ${event.status.toUpperCase()}
                    ${event.value != null ? ` (value: ${event.value.toFixed(2)})` : ''}
                </div>
            </div>`;
    }).join('');
}

async function createAlert() {
    const name = document.getElementById('alert-form-name').value;
    const metric = document.getElementById('alert-form-metric').value;
    const condition = document.getElementById('alert-form-condition').value;
    const threshold = parseFloat(document.getElementById('alert-form-threshold').value);
    const severity = document.getElementById('alert-form-severity').value;

    if (!name || !threshold) {
        alert('Please fill in Alert Name and Threshold');
        return;
    }

    const res = await fetch(`${API_BASE}/api/alerts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            alert_name: name,
            metric_name: metric,
            condition: condition,
            threshold: threshold,
            severity: severity,
            duration_seconds: 30
        })
    });

    if (res.ok) {
        document.getElementById('alert-form-name').value = '';
        document.getElementById('alert-form-threshold').value = '';
        loadAlerts();
    } else {
        alert('Failed to create alert rule');
    }
}

async function deleteAlert(alertId) {
    const res = await fetch(`${API_BASE}/api/alerts/${alertId}`, { method: 'DELETE' });
    if (res.ok) {
        loadAlerts();
    }
}

// ══════════════════════════════════════════════════════════════════════════════
//  QUERY EXPLORER
// ══════════════════════════════════════════════════════════════════════════════

async function executeQuery() {
    const metric = document.getElementById('query-metric').value;
    const service = document.getElementById('query-service').value;
    const aggregation = document.getElementById('query-aggregation').value;
    const timeRange = parseInt(document.getElementById('query-time-range').value);
    const interval = parseInt(document.getElementById('query-interval').value);

    const now = Date.now() / 1000;
    const start = now - timeRange;

    let url = `/api/query?metric_name=${metric}&start_time=${start}&end_time=${now}`;
    if (aggregation) url += `&aggregation=${aggregation}&interval=${interval}`;
    if (service) url += `&service=${service}`;

    const data = await apiFetch(url);
    if (!data) return;

    // Show results card
    const resultsCard = document.getElementById('query-results-card');
    resultsCard.style.display = 'block';
    document.getElementById('query-result-count').textContent = `${data.total_points} data points`;

    // Render chart
    renderQueryChart(data);
}

function renderQueryChart(data) {
    if (queryChart) queryChart.destroy();

    const ctx = document.getElementById('query-result-chart');
    const points = data.data_points.map(p => ({
        x: new Date(p.timestamp * 1000),
        y: p.value
    }));

    queryChart = new Chart(ctx, {
        type: 'line',
        data: {
            datasets: [{
                label: `${data.metric_name}${data.aggregation ? ` (${data.aggregation})` : ''}`,
                data: points,
                borderColor: COLORS.cyan.line,
                backgroundColor: COLORS.cyan.fill,
                fill: true,
                tension: 0.35,
                borderWidth: 2,
                pointRadius: points.length < 50 ? 3 : 0,
                pointBackgroundColor: COLORS.cyan.line,
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'top', align: 'end' },
                tooltip: {
                    backgroundColor: 'rgba(17, 24, 39, 0.95)',
                    borderColor: 'rgba(255,255,255,0.1)',
                    borderWidth: 1,
                    bodyFont: { family: "'JetBrains Mono', monospace" }
                }
            },
            scales: {
                x: {
                    type: 'time',
                    time: { tooltipFormat: 'HH:mm:ss' },
                    grid: { display: false }
                },
                y: {
                    beginAtZero: true,
                    grid: { color: 'rgba(255,255,255,0.04)' }
                }
            }
        }
    });
}

// ══════════════════════════════════════════════════════════════════════════════
//  STARTUP LOG
// ══════════════════════════════════════════════════════════════════════════════
console.log('%c📊 MetricsHub Dashboard', 'font-size: 16px; font-weight: bold; color: #3b82f6;');
console.log('%cObservability & Monitoring System v1.0', 'color: #94a3b8;');
