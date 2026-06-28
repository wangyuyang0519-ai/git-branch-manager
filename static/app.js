let allRepos = [];
let currentFilter = 'all';
let gitlabTokenSet = false;
let config = {};

const els = {
    refreshBtn: document.getElementById('refreshBtn'),
    configBtn: document.getElementById('configBtn'),
    closeConfig: document.getElementById('closeConfig'),
    saveConfig: document.getElementById('saveConfig'),
    configModal: document.getElementById('configModal'),
    sqlModal: document.getElementById('sqlModal'),
    sqlModalTitle: document.getElementById('sqlModalTitle'),
    sqlModalBody: document.getElementById('sqlModalBody'),
    closeSqlModal: document.getElementById('closeSqlModal'),
    copyAllSql: document.getElementById('copyAllSql'),
    searchInput: document.getElementById('searchInput'),
    loading: document.getElementById('loading'),
    empty: document.getElementById('empty'),
    repos: document.getElementById('repos'),
    toast: document.getElementById('toast'),
    scanPaths: document.getElementById('scanPaths'),
    excludeDirs: document.getElementById('excludeDirs'),
    defaultTargetBranch: document.getElementById('defaultTargetBranch'),
    gitlabUrl: document.getElementById('gitlabUrl'),
    gitlabToken: document.getElementById('gitlabToken'),
    integrationBranches: document.getElementById('integrationBranches'),
    filters: document.querySelectorAll('.filter'),
};

async function api(url, options = {}) {
    const resp = await fetch(url, {
        headers: { 'Content-Type': 'application/json' },
        ...options,
        body: options.body ? JSON.stringify(options.body) : undefined,
    });
    return resp.json();
}

function showToast(message, type = '') {
    els.toast.textContent = message;
    els.toast.className = 'toast ' + type;
    setTimeout(() => els.toast.classList.add('hidden'), 3000);
}

function formatDate(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    return d.toLocaleString('zh-CN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function copyText(text) {
    try {
        await navigator.clipboard.writeText(text);
        showToast('已复制: ' + text, 'success');
    } catch (e) {
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        showToast('已复制: ' + text, 'success');
    }
}

function statusText(status) {
    return { developing: '开发中', merged: '已合并', target: '目标分支', integration: '集成分支', unknown: '未知' }[status] || status;
}

function statusClass(status) {
    return `badge badge-${status}`;
}

function matchesSearch(repo, branch, query) {
    const q = query.toLowerCase();
    return (
        repo.name.toLowerCase().includes(q) ||
        repo.path.toLowerCase().includes(q) ||
        branch.name.toLowerCase().includes(q) ||
        (branch.purpose && branch.purpose.toLowerCase().includes(q)) ||
        (branch.last_commit_message && branch.last_commit_message.toLowerCase().includes(q))
    );
}

function renderRepos() {
    const query = els.searchInput.value.trim();
    els.repos.innerHTML = '';

    let hasData = false;

    for (const repo of allRepos) {
        if (repo.error) continue;
        const filteredBranches = repo.branches.filter(b => {
            if (currentFilter !== 'all' && b.status !== currentFilter) return false;
            if (query && !matchesSearch(repo, b, query)) return false;
            return true;
        });

        if (filteredBranches.length === 0) continue;
        hasData = true;

        const developingCount = repo.branches.filter(b => b.status === 'developing').length;
        const integrationCount = repo.branches.filter(b => b.status === 'integration').length;
        const mergedCount = repo.branches.filter(b => b.status === 'merged').length;

        const card = document.createElement('div');
        card.className = 'repo-card';
        const safeId = repo.path.replace(/[^a-zA-Z0-9]/g, '-');
        card.innerHTML = `
            <div class="repo-header" data-path="${escapeHtml(repo.path)}">
                <div>
                    <div class="repo-title">${escapeHtml(repo.name)}</div>
                    <div class="repo-meta">${escapeHtml(repo.path)}${repo.remote_url ? ' · ' + escapeHtml(repo.remote_url) : ''}</div>
                </div>
                <div class="repo-stats">
                    <span class="branch-count">开发中 ${developingCount} / 集成 ${integrationCount} / 已合并 ${mergedCount}</span>
                    <span class="toggle-icon">▼</span>
                </div>
            </div>
            <div class="branch-list" id="list-${safeId}"></div>
        `;

        const list = card.querySelector('.branch-list');
        for (const branch of filteredBranches) {
            const aheadBehind = [];
            if (branch.ahead > 0) aheadBehind.push(`+${branch.ahead}`);
            if (branch.behind > 0) aheadBehind.push(`-${branch.behind}`);
            const abText = aheadBehind.length ? `<span class="ahead-behind">(${aheadBehind.join('/')})</span>` : '';
            const isTarget = branch.status === 'target';

            const row = document.createElement('div');
            row.className = 'branch-row';
            row.innerHTML = `
                <div class="branch-cell">
                    <div class="branch-name ${branch.is_current ? 'current' : ''}">${escapeHtml(branch.name)} ${abText} <button class="btn-copy" title="复制分支名" data-copy="${escapeHtml(branch.name)}">📋</button></div>
                </div>
                <div class="branch-cell">
                    <div class="branch-purpose" title="${escapeHtml(branch.purpose)}">${escapeHtml(branch.purpose)}</div>
                    <div class="branch-commit" title="${escapeHtml(branch.last_commit_message)}">${escapeHtml(branch.last_commit_message)} · ${escapeHtml(branch.last_commit_author)} · ${formatDate(branch.last_commit_date)}</div>
                </div>
                <div class="branch-cell">
                    <span class="${statusClass(branch.status)}">${statusText(branch.status)}</span>
                </div>
                <div class="branch-cell actions-cell">
                    ${isTarget || branch.status === 'integration' ? '' : `
                        <button class="btn btn-small btn-sql" data-repo="${escapeHtml(repo.path)}" data-branch="${escapeHtml(branch.name)}" data-target="${escapeHtml(repo.target_branch)}">SQL</button>
                        <button class="btn btn-small btn-open-mr" data-repo="${escapeHtml(repo.path)}" data-branch="${escapeHtml(branch.name)}" data-target="${escapeHtml(repo.target_branch)}" data-title="${escapeHtml(branch.purpose)}">打开 MR</button>
                        <button class="btn btn-small btn-create-mr ${gitlabTokenSet ? '' : 'hidden'}" data-repo="${escapeHtml(repo.path)}" data-branch="${escapeHtml(branch.name)}" data-target="${escapeHtml(repo.target_branch)}" data-title="${escapeHtml(branch.purpose)}">直接创建</button>
                    `}
                </div>
            `;
            list.appendChild(row);
        }

        card.querySelector('.repo-header').addEventListener('click', () => {
            list.classList.toggle('hidden');
            card.querySelector('.toggle-icon').textContent = list.classList.contains('hidden') ? '▶' : '▼';
        });

        els.repos.appendChild(card);
    }

    els.empty.classList.toggle('hidden', hasData);

    document.querySelectorAll('.btn-open-mr').forEach(btn => {
        btn.addEventListener('click', e => openMr(e.target.dataset));
    });
    document.querySelectorAll('.btn-create-mr').forEach(btn => {
        btn.addEventListener('click', e => createMr(e.target.dataset));
    });
    document.querySelectorAll('.btn-copy').forEach(btn => {
        btn.addEventListener('click', e => {
            e.stopPropagation();
            copyText(e.target.dataset.copy);
        });
    });
    document.querySelectorAll('.btn-sql').forEach(btn => {
        btn.addEventListener('click', e => openSqlModal(e.target.dataset));
    });
}

async function loadConfig() {
    config = await api('/api/config');
    gitlabTokenSet = config.gitlab_token_set;
    els.scanPaths.value = (config.scan_paths || []).join('\n');
    els.excludeDirs.value = (config.exclude_dirs || []).join(', ');
    els.defaultTargetBranch.value = config.default_target_branch || 'main';
    els.integrationBranches.value = (config.integration_branches || []).join(', ');
    els.gitlabUrl.value = config.gitlab_url || 'https://gitlab.com';
    els.gitlabToken.value = '';
}

async function loadRepos(showLoading = true) {
    if (showLoading) els.loading.classList.remove('hidden');
    try {
        allRepos = await api('/api/repos');
        renderRepos();
    } catch (e) {
        showToast('加载失败: ' + e.message, 'error');
    } finally {
        els.loading.classList.add('hidden');
    }
}

async function refreshRepos() {
    els.loading.classList.remove('hidden');
    try {
        allRepos = await api('/api/refresh', { method: 'POST' });
        renderRepos();
        showToast('扫描完成', 'success');
    } catch (e) {
        showToast('扫描失败: ' + e.message, 'error');
    } finally {
        els.loading.classList.add('hidden');
    }
}

async function openMr(data) {
    try {
        const resp = await api(`/api/mr_url?repo_path=${encodeURIComponent(data.repo)}&branch=${encodeURIComponent(data.branch)}&target_branch=${encodeURIComponent(data.target)}&title=${encodeURIComponent(data.title)}`);
        if (resp.success) {
            window.open(resp.mr_url, '_blank');
        } else {
            showToast(resp.error, 'error');
        }
    } catch (e) {
        showToast('打开 MR 失败: ' + e.message, 'error');
    }
}

async function createMr(data) {
    if (!confirm(`确认直接创建 MR?\n源分支: ${data.branch}\n目标分支: ${data.target}`)) return;
    try {
        const resp = await api('/api/mr', {
            method: 'POST',
            body: {
                repo_path: data.repo,
                branch: data.branch,
                target_branch: data.target,
                title: data.title,
            },
        });
        if (resp.success) {
            showToast(`MR 创建成功: #${resp.iid}`, 'success');
            if (resp.mr_url) window.open(resp.mr_url, '_blank');
        } else {
            showToast(resp.error, 'error');
        }
    } catch (e) {
        showToast('创建 MR 失败: ' + e.message, 'error');
    }
}

async function saveConfig() {
    const scanPaths = els.scanPaths.value.split('\n').map(s => s.trim()).filter(Boolean);
    const excludeDirs = els.excludeDirs.value.split(',').map(s => s.trim()).filter(Boolean);
    const payload = {
        scan_paths: scanPaths,
        exclude_dirs: excludeDirs,
        default_target_branch: els.defaultTargetBranch.value.trim(),
        integration_branches: els.integrationBranches.value.split(',').map(s => s.trim()).filter(Boolean),
        gitlab_url: els.gitlabUrl.value.trim(),
    };
    const token = els.gitlabToken.value.trim();
    if (token) payload.gitlab_token = token;

    try {
        await api('/api/config', { method: 'POST', body: payload });
        els.configModal.classList.add('hidden');
        showToast('配置已保存', 'success');
        await loadConfig();
        await refreshRepos();
    } catch (e) {
        showToast('保存失败: ' + e.message, 'error');
    }
}

els.refreshBtn.addEventListener('click', refreshRepos);

els.configBtn.addEventListener('click', () => {
    loadConfig().then(() => els.configModal.classList.remove('hidden'));
});
els.closeConfig.addEventListener('click', () => els.configModal.classList.add('hidden'));
els.saveConfig.addEventListener('click', saveConfig);

els.searchInput.addEventListener('input', renderRepos);

els.filters.forEach(btn => {
    btn.addEventListener('click', () => {
        els.filters.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentFilter = btn.dataset.filter;
        renderRepos();
    });
});

let currentSqlScripts = [];

async function openSqlModal(data) {
    els.sqlModalTitle.textContent = `SQL 脚本 - ${data.branch}`;
    els.sqlModalBody.innerHTML = '<div class="loading">正在提取 SQL 脚本...</div>';
    els.sqlModal.classList.remove('hidden');
    currentSqlScripts = [];

    try {
        const resp = await api(`/api/sql_scripts?repo_path=${encodeURIComponent(data.repo)}&branch=${encodeURIComponent(data.branch)}&target_branch=${encodeURIComponent(data.target)}`);
        if (resp.success) {
            currentSqlScripts = resp.scripts || [];
            renderSqlScripts();
        } else {
            els.sqlModalBody.innerHTML = `<div class="sql-empty">提取失败: ${escapeHtml(resp.error)}</div>`;
        }
    } catch (e) {
        els.sqlModalBody.innerHTML = `<div class="sql-empty">提取失败: ${escapeHtml(e.message)}</div>`;
    }
}

function renderSqlScripts() {
    if (currentSqlScripts.length === 0) {
        els.sqlModalBody.innerHTML = '<div class="sql-empty">该分支未找到 SQL 脚本</div>';
        return;
    }

    els.sqlModalBody.innerHTML = currentSqlScripts.map((s, idx) => `
        <div class="sql-file">
            <div class="sql-file-header">
                <div>
                    <span class="sql-file-name">${escapeHtml(s.filename)}</span>
                    <span class="sql-file-status">${statusText(s.status)}</span>
                </div>
                <button class="btn btn-small btn-copy-sql" data-idx="${idx}">复制</button>
            </div>
            <pre><code>${escapeHtml(s.full_content || s.diff || '')}</code></pre>
        </div>
    `).join('');

    document.querySelectorAll('.btn-copy-sql').forEach(btn => {
        btn.addEventListener('click', e => {
            const idx = parseInt(e.target.dataset.idx);
            const script = currentSqlScripts[idx];
            copyText(script.full_content || script.diff || '');
        });
    });
}

els.closeSqlModal.addEventListener('click', () => els.sqlModal.classList.add('hidden'));
els.copyAllSql.addEventListener('click', () => {
    if (currentSqlScripts.length === 0) return;
    const all = currentSqlScripts.map(s => `-- ${s.filename}\n${s.full_content || s.diff || ''}`).join('\n\n');
    copyText(all);
});

loadConfig().then(() => loadRepos());
