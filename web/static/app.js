document.addEventListener('DOMContentLoaded', () => {
    // State variables
    let chartStatusInstance = null;
    let chartTopBlockedInstance = null;

    // Navigation Tab Switcher
    const navLinks = document.querySelectorAll('.nav-link');
    const tabContents = document.querySelectorAll('.tab-content');
    const pageTitle = document.getElementById('page-title');

    const tabTitles = {
        'overview': 'Genel Bakış & Trafik İstatistikleri',
        'logs': 'Canlı DNS Sorgu Logları',
        'tester': 'Alan Adı Sinkhole Simülatörü',
        'rules': 'Özel Kara / Beyaz Liste Kuralları'
    };

    navLinks.forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            const tabId = link.getAttribute('data-tab');

            navLinks.forEach(l => l.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));

            link.classList.add('active');
            document.getElementById(`tab-${tabId}`).classList.add('active');
            pageTitle.textContent = tabTitles[tabId] || 'Dashboard';

            if (tabId === 'overview') fetchOverviewData();
            if (tabId === 'logs') fetchLogs();
            if (tabId === 'rules') fetchRules();
        });
    });

    // 1. Fetch & Render Overview Stats
    async function fetchOverviewData() {
        try {
            const statsResp = await fetch('/api/stats');
            const stats = await statsResp.json();

            document.getElementById('stat-total').textContent = stats.total_queries.toLocaleString();
            document.getElementById('stat-blocked').textContent = stats.blocked_queries.toLocaleString();
            document.getElementById('stat-percent').textContent = `%${stats.block_percentage.toFixed(1)}`;
            document.getElementById('stat-rules').textContent = stats.active_blocklist_rules.toLocaleString();

            renderStatusChart(stats);

            // Fetch Top Charts & Tables
            const [topBlockedResp, topRequestedResp, topClientsResp] = await Promise.all([
                fetch('/api/top-blocked'),
                fetch('/api/top-requested'),
                fetch('/api/top-clients')
            ]);

            const topBlocked = await topBlockedResp.json();
            const topRequested = await topRequestedResp.json();
            const topClients = await topClientsResp.json();

            renderTopBlockedChart(topBlocked);
            renderTopRequestedTable(topRequested);
            renderTopClientsTable(topClients);

        } catch (err) {
            console.error("Failed to fetch overview data:", err);
        }
    }

    // Chart 1: Donut Status Chart
    function renderStatusChart(stats) {
        const ctx = document.getElementById('chartStatus').getContext('2d');
        const data = [stats.allowed_queries, stats.blocked_queries, stats.whitelisted_queries];

        if (chartStatusInstance) {
            chartStatusInstance.data.datasets[0].data = data;
            chartStatusInstance.update();
            return;
        }

        chartStatusInstance = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['İzin Verilen (Allowed)', 'Engellenen (Blocked)', 'Beyaz Liste (Whitelisted)'],
                datasets: [{
                    data: data,
                    backgroundColor: ['#10b981', '#f43f5e', '#f59e0b'],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'bottom', labels: { color: '#9ca3af', font: { family: 'Plus Jakarta Sans' } } }
                }
            }
        });
    }

    // Chart 2: Top Blocked Domains Bar Chart
    function renderTopBlockedChart(list) {
        const ctx = document.getElementById('chartTopBlocked').getContext('2d');
        const labels = list.map(item => item.domain);
        const counts = list.map(item => item.count);

        if (chartTopBlockedInstance) {
            chartTopBlockedInstance.data.labels = labels;
            chartTopBlockedInstance.data.datasets[0].data = counts;
            chartTopBlockedInstance.update();
            return;
        }

        chartTopBlockedInstance = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    label: 'Engelleme Sayısı',
                    data: counts,
                    backgroundColor: '#f43f5e',
                    borderRadius: 6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { ticks: { color: '#9ca3af' }, grid: { display: false } },
                    y: { ticks: { color: '#9ca3af' }, grid: { color: 'rgba(255,255,255,0.05)' } }
                },
                plugins: {
                    legend: { display: false }
                }
            }
        });
    }

    function renderTopRequestedTable(list) {
        const tbody = document.getElementById('table-top-requested');
        if (!list || list.length === 0) {
            tbody.innerHTML = '<tr><td colspan="2" class="text-muted">Henüz veri yok</td></tr>';
            return;
        }
        tbody.innerHTML = list.map(item => `
            <tr>
                <td><strong>${item.domain}</strong></td>
                <td><span class="badge badge-allowed">${item.count}</span></td>
            </tr>
        `).join('');
    }

    function renderTopClientsTable(list) {
        const tbody = document.getElementById('table-top-clients');
        if (!list || list.length === 0) {
            tbody.innerHTML = '<tr><td colspan="2" class="text-muted">Henüz veri yok</td></tr>';
            return;
        }
        tbody.innerHTML = list.map(item => `
            <tr>
                <td><code>${item.client_ip}</code></td>
                <td><span class="badge badge-whitelisted">${item.count}</span></td>
            </tr>
        `).join('');
    }

    // 2. Fetch & Render Live Query Logs
    async function fetchLogs() {
        const statusFilter = document.getElementById('log-filter-status').value;
        try {
            const resp = await fetch(`/api/logs?limit=50&status=${statusFilter}`);
            const logs = await resp.json();

            const tbody = document.getElementById('logs-tbody');
            if (!logs || logs.length === 0) {
                tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted">Kayıtlı DNS sorgusu bulunamadı.</td></tr>';
                return;
            }

            tbody.innerHTML = logs.map(log => {
                const date = new Date(log.timestamp * 1000).toLocaleTimeString();
                let badgeClass = 'badge-allowed';
                if (log.status === 'BLOCKED') badgeClass = 'badge-blocked';
                if (log.status === 'WHITELISTED') badgeClass = 'badge-whitelisted';

                return `
                    <tr>
                        <td>${date}</td>
                        <td><code>${log.client_ip}</code></td>
                        <td><strong>${log.domain}</strong></td>
                        <td><code>${log.qtype}</code></td>
                        <td><span class="badge ${badgeClass}">${log.status}</span></td>
                        <td>${log.upstream || 'SINKHOLE (0.0.0.0)'}</td>
                        <td>${log.response_time_ms} ms</td>
                    </tr>
                `;
            }).join('');
        } catch (err) {
            console.error("Failed to fetch logs:", err);
        }
    }

    document.getElementById('log-filter-status').addEventListener('change', fetchLogs);

    // 3. Domain Tester Simulation
    document.getElementById('form-tester').addEventListener('submit', async (e) => {
        e.preventDefault();
        const domainInput = document.getElementById('test-domain-input').value.trim();
        const resultBox = document.getElementById('tester-result');

        if (!domainInput) return;

        try {
            const resp = await fetch(`/api/test-domain?domain=${encodeURIComponent(domainInput)}`);
            const res = await resp.json();

            resultBox.classList.remove('hidden');
            const isBlocked = res.status === 'BLOCKED';

            resultBox.innerHTML = `
                <div style="display:flex; align-items:center; gap:16px;">
                    <div style="font-size:32px; color: ${isBlocked ? 'var(--accent-rose)' : 'var(--accent-emerald)'}">
                        <i class="fa-solid ${isBlocked ? 'fa-shield-virus' : 'fa-circle-check'}"></i>
                    </div>
                    <div>
                        <h4 style="font-size:18px;">${res.domain} -> <span class="badge ${isBlocked ? 'badge-blocked' : 'badge-allowed'}">${res.status}</span></h4>
                        <p style="color:var(--text-secondary); margin-top:4px;">${res.reason}</p>
                        <p style="margin-top:6px; font-size:13px;">Döndürülecek IP Yanıtı: <code>${res.would_return_ip}</code></p>
                    </div>
                </div>
            `;
        } catch (err) {
            alert("Test hatası: " + err);
        }
    });

    // 4. Custom Rules Management
    async function fetchRules() {
        try {
            const resp = await fetch('/api/custom-rules');
            const rules = await resp.json();
            const tbody = document.getElementById('rules-tbody');

            if (!rules || rules.length === 0) {
                tbody.innerHTML = '<tr><td colspan="4" class="text-muted">Özel kural eklenmemiş.</td></tr>';
                return;
            }

            tbody.innerHTML = rules.map(r => `
                <tr>
                    <td><strong>${r.domain}</strong></td>
                    <td><span class="badge ${r.rule_type === 'BLOCK' ? 'badge-blocked' : 'badge-whitelisted'}">${r.rule_type}</span></td>
                    <td>${r.comment || '-'}</td>
                    <td>
                        <button class="btn-danger-sm btn-delete-rule" data-domain="${r.domain}">
                            <i class="fa-solid fa-trash"></i> Sil
                        </button>
                    </td>
                </tr>
            `).join('');

            document.querySelectorAll('.btn-delete-rule').forEach(btn => {
                btn.addEventListener('click', async () => {
                    const domain = btn.getAttribute('data-domain');
                    if (confirm(`'${domain}' kuralını silmek istediğinize emin misiniz?`)) {
                        await fetch(`/api/custom-rules/${encodeURIComponent(domain)}`, { method: 'DELETE' });
                        fetchRules();
                    }
                });
            });

        } catch (err) {
            console.error("Failed to fetch custom rules:", err);
        }
    }

    document.getElementById('form-add-rule').addEventListener('submit', async (e) => {
        e.preventDefault();
        const domain = document.getElementById('rule-domain').value.trim();
        const rule_type = document.getElementById('rule-type').value;
        const comment = document.getElementById('rule-comment').value.trim();

        try {
            const resp = await fetch('/api/custom-rules', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ domain, rule_type, comment })
            });

            if (resp.ok) {
                document.getElementById('rule-domain').value = '';
                document.getElementById('rule-comment').value = '';
                fetchRules();
            } else {
                const err = await resp.json();
                alert("Hata: " + err.detail);
            }
        } catch (err) {
            alert("Kural ekleme başarısız: " + err);
        }
    });

    // 5. Sync Blocklists Button
    document.getElementById('btn-sync').addEventListener('click', async () => {
        const btn = document.getElementById('btn-sync');
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Güncelleniyor...';

        try {
            const resp = await fetch('/api/blocklists/sync', { method: 'POST' });
            const res = await resp.json();
            alert(res.message);
        } catch (err) {
            alert("Güncelleme başlatılamadı: " + err);
        } finally {
            setTimeout(() => {
                btn.disabled = false;
                btn.innerHTML = '<i class="fa-solid fa-arrows-rotate"></i> Kara Listeleri Güncelle';
                fetchOverviewData();
            }, 2000);
        }
    });

    // Initial Load & Auto-polling
    fetchOverviewData();
    setInterval(() => {
        const activeTab = document.querySelector('.tab-content.active').id;
        if (activeTab === 'tab-overview') fetchOverviewData();
        if (activeTab === 'tab-logs') fetchLogs();
    }, 3000);
});
