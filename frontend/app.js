// ── State ──────────────────────────────────────────────────
const state = {
  vagas: [],
  total: 0,
  offset: 0,
  limit: 50,
  vagaAtual: null,
  tab: 'dashboard',
  filters: { search: '', status: '', fonte: '', score_min: '', order_by: 'data_encontrada' },
  schedulerRunning: false,
  draggedId: null,
};

// ── API ────────────────────────────────────────────────────
const api = {
  async get(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async post(url, body) {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async put(url, body) {
    const r = await fetch(url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async del(url) {
    const r = await fetch(url, { method: 'DELETE' });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
};

// ── Helpers ────────────────────────────────────────────────
function toast(msg, type = '') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast show ' + type;
  setTimeout(() => el.className = 'toast', 3000);
}

function fmtDate(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  return d.toLocaleDateString('pt-BR');
}

function scoreClass(score) {
  if (score === null || score === undefined) return 'score-none';
  if (score >= 70) return 'score-high';
  if (score >= 45) return 'score-mid';
  return 'score-low';
}

function scoreCircleClass(score) {
  if (!score) return '';
  if (score >= 70) return 'high';
  if (score >= 45) return 'mid';
  return 'low';
}

function fonteClass(fonte) {
  return 'fonte-' + (fonte || 'manual');
}

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    const orig = btn.textContent;
    btn.textContent = '✓ Copiado';
    btn.classList.add('copied');
    setTimeout(() => { btn.textContent = orig; btn.classList.remove('copied'); }, 1800);
  } catch { toast('Erro ao copiar', 'error'); }
}

// ── Navigation ─────────────────────────────────────────────
function switchTab(tab) {
  state.tab = tab;
  document.querySelectorAll('.nav-item').forEach(el => el.classList.toggle('active', el.dataset.tab === tab));
  document.querySelectorAll('.tab-content').forEach(el => el.classList.toggle('active', el.id === 'tab-' + tab));
  if (tab === 'dashboard') loadDashboard();
  if (tab === 'vagas') loadVagas(true);
  if (tab === 'kanban') loadKanban();
  if (tab === 'config') loadConfig();
}

// ── Dashboard ──────────────────────────────────────────────
async function loadDashboard() {
  try {
    const m = await api.get('/api/metricas');
    document.getElementById('m-total').textContent = m.total;
    document.getElementById('m-candidaturas').textContent = m.candidaturas;
    document.getElementById('m-em-processo').textContent = m.em_processo;
    document.getElementById('m-taxa').textContent = m.taxa_resposta + '%';
    document.getElementById('m-pendentes').textContent = m.pendentes_analise;
    document.getElementById('m-high-score').textContent = m.high_score;

    const statusColors = { nova: '#4f46e5', analisada: '#10b981', candidatado: '#f59e0b', entrevista: '#8b5cf6', oferta: '#059669', rejeitado: '#ef4444' };
    const statusBars = document.getElementById('status-bars');
    const maxS = Math.max(...Object.values(m.by_status), 1);
    statusBars.innerHTML = Object.entries(m.by_status).map(([k, v]) =>
      `<div class="bar-row">
        <span class="bar-label">${k}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${(v/maxS*100).toFixed(0)}%;background:${statusColors[k]||'#6b7280'}"></div></div>
        <span class="bar-count">${v}</span>
      </div>`
    ).join('');

    const fonteBars = document.getElementById('fonte-bars');
    const maxF = Math.max(...Object.values(m.by_fonte), 1);
    fonteBars.innerHTML = Object.entries(m.by_fonte).map(([k, v]) =>
      `<div class="bar-row">
        <span class="bar-label">${k}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${(v/maxF*100).toFixed(0)}%;background:#4f46e5"></div></div>
        <span class="bar-count">${v}</span>
      </div>`
    ).join('');

    const data = await api.get('/api/vagas?score_min=70&order_by=score_match&limit=10');
    const list = document.getElementById('dashboard-vagas-list');
    if (!data.vagas.length) {
      list.innerHTML = '<p class="text-muted" style="padding:16px 0;text-align:center">Nenhuma vaga com score ≥ 70 ainda</p>';
    } else {
      list.innerHTML = data.vagas.map(v =>
        `<div class="compact-item" onclick="openModal(${v.id})">
          <div class="compact-item-main">
            <div class="compact-item-titulo">${v.titulo}</div>
            <div class="compact-item-empresa">${v.empresa} · ${v.localidade}</div>
          </div>
          <span class="score-badge ${scoreClass(v.score_match)}">${v.score_match ? v.score_match + '%' : '—'}</span>
          <span class="status-badge status-${v.status}">${v.status}</span>
        </div>`
      ).join('');
    }

    const novas = m.by_status.nova || 0;
    const badge = document.getElementById('badge-novas');
    badge.textContent = novas || '';
    badge.style.display = novas ? 'inline' : 'none';
  } catch (e) { toast('Erro ao carregar dashboard: ' + e.message, 'error'); }
}

// ── Vagas ──────────────────────────────────────────────────
async function loadVagas(reset = false) {
  if (reset) { state.offset = 0; state.vagas = []; }
  const params = new URLSearchParams({
    limit: state.limit,
    offset: state.offset,
    order_by: state.filters.order_by,
  });
  if (state.filters.search) params.set('search', state.filters.search);
  if (state.filters.status) params.set('status', state.filters.status);
  if (state.filters.fonte) params.set('fonte', state.filters.fonte);
  if (state.filters.score_min) params.set('score_min', state.filters.score_min);

  try {
    const data = await api.get('/api/vagas?' + params);
    if (reset) state.vagas = data.vagas;
    else state.vagas.push(...data.vagas);
    state.total = data.total;
    state.offset += data.vagas.length;
    renderVagas();
  } catch (e) { toast('Erro ao carregar vagas: ' + e.message, 'error'); }
}

function renderVagas() {
  const grid = document.getElementById('vagas-grid');
  document.getElementById('vagas-count').textContent = `${state.total} vaga${state.total !== 1 ? 's' : ''} encontrada${state.total !== 1 ? 's' : ''}`;

  if (!state.vagas.length) {
    grid.innerHTML = '<div class="empty-state"><h3>Nenhuma vaga encontrada</h3><p>Tente ajustar os filtros ou buscar novas vagas.</p></div>';
    document.getElementById('btn-load-more').style.display = 'none';
    return;
  }

  grid.innerHTML = state.vagas.map(v => vagaCardHTML(v)).join('');
  document.getElementById('btn-load-more').style.display = state.offset < state.total ? 'inline-block' : 'none';
}

function vagaCardHTML(v) {
  return `<div class="vaga-card ${v.status}" onclick="openModal(${v.id})">
    <div class="vaga-empresa">${escHtml(v.empresa)}</div>
    <div class="vaga-titulo">${escHtml(v.titulo)}</div>
    <div class="vaga-meta">
      <span class="vaga-local">📍 ${escHtml(v.localidade || '—')}</span>
      ${v.salario ? `<span class="vaga-local">💰 ${escHtml(v.salario)}</span>` : ''}
    </div>
    <div class="vaga-footer">
      <div class="vaga-badges">
        <span class="score-badge ${scoreClass(v.score_match)}">${v.score_match !== null ? v.score_match + '%' : 'Sem score'}</span>
        <span class="status-badge status-${v.status}">${v.status}</span>
        <span class="fonte-badge ${fonteClass(v.fonte)}">${v.fonte}</span>
      </div>
      <span class="vaga-date">${fmtDate(v.data_encontrada)}</span>
    </div>
  </div>`;
}

function escHtml(s) {
  if (!s) return '';
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ── Modal ──────────────────────────────────────────────────
async function openModal(id) {
  try {
    const v = await api.get('/api/vagas/' + id);
    state.vagaAtual = v;
    renderModal(v);
    document.getElementById('modal-overlay').style.display = 'flex';
    switchModalTab('detalhes');
  } catch (e) { toast('Erro ao abrir vaga', 'error'); }
}

function renderModal(v) {
  document.getElementById('modal-empresa').textContent = v.empresa;
  document.getElementById('modal-titulo').textContent = v.titulo;
  document.getElementById('modal-local').textContent = '📍 ' + (v.localidade || '—');

  const fonteBadge = document.getElementById('modal-fonte-badge');
  fonteBadge.textContent = v.fonte;
  fonteBadge.className = 'fonte-badge ' + fonteClass(v.fonte);

  document.getElementById('modal-data').textContent = fmtDate(v.data_encontrada);

  const circle = document.getElementById('modal-score-circle');
  const sv = document.getElementById('modal-score-value');
  sv.textContent = v.score_match !== null ? v.score_match + '%' : '—';
  circle.className = 'score-circle ' + scoreCircleClass(v.score_match);
  document.getElementById('modal-score-tech').textContent = v.score_tecnico !== null ? `Técnico: ${v.score_tecnico}%` : '';

  const urlEl = document.getElementById('modal-url');
  urlEl.href = v.url || '#';
  urlEl.textContent = v.url ? 'Abrir vaga ↗' : 'URL não disponível';

  const salRow = document.getElementById('modal-salario-row');
  if (v.salario) {
    salRow.style.display = 'flex';
    document.getElementById('modal-salario').textContent = v.salario;
  } else {
    salRow.style.display = 'none';
  }

  document.getElementById('modal-descricao').textContent = v.descricao || 'Descrição não disponível';
  document.getElementById('modal-obs').value = v.observacoes || '';
  document.getElementById('modal-proximo').value = v.proximo_passo || '';

  const sel = document.getElementById('modal-status-select');
  sel.innerHTML = ['nova','analisada','candidatado','entrevista','oferta','rejeitado']
    .map(s => `<option value="${s}" ${v.status === s ? 'selected' : ''}>${s.charAt(0).toUpperCase()+s.slice(1)}</option>`).join('');

  renderAnaliseIA(v);
}

function renderAnaliseIA(v) {
  const cont = document.getElementById('analise-content');
  if (!v.score_match && !v.summary_ia) {
    cont.innerHTML = `<div class="analise-empty"><p>Esta vaga ainda não foi analisada.</p><button class="btn btn-primary" onclick="analisarVagaAtual()">⚡ Analisar agora</button></div>`;
    return;
  }
  cont.innerHTML = `
    <div class="analise-scores">
      <div class="analise-score-block">
        <div class="analise-score-num" style="color:${v.score_match>=70?'#10b981':v.score_match>=45?'#f59e0b':'#ef4444'}">${v.score_match || '—'}<span style="font-size:16px">%</span></div>
        <div class="analise-score-label">Match Geral</div>
      </div>
      <div class="analise-score-block">
        <div class="analise-score-num" style="color:${v.score_tecnico>=70?'#10b981':v.score_tecnico>=45?'#f59e0b':'#ef4444'}">${v.score_tecnico || '—'}<span style="font-size:16px">%</span></div>
        <div class="analise-score-label">Técnico</div>
      </div>
    </div>
    ${v.summary_ia ? `<div class="analise-section"><div class="analise-section-title">Análise</div><div class="analise-summary">${escHtml(v.summary_ia)}</div></div>` : ''}
    ${v.dica_abordagem ? `<div class="analise-section"><div class="analise-section-title">💡 Dica</div><div class="analise-dica">${escHtml(v.dica_abordagem)}</div></div>` : ''}
    ${v.keywords_candidato?.length ? `<div class="analise-section"><div class="analise-section-title">Você tem</div><div class="tags-row">${v.keywords_candidato.map(k=>`<span class="tag tag-have">${escHtml(k)}</span>`).join('')}</div></div>` : ''}
    ${v.keywords_vaga?.length ? `<div class="analise-section"><div class="analise-section-title">Vaga pede</div><div class="tags-row">${v.keywords_vaga.map(k=>`<span class="tag tag-want">${escHtml(k)}</span>`).join('')}</div></div>` : ''}
    ${v.gaps_skills?.length ? `<div class="analise-section"><div class="analise-section-title">Gaps</div><div class="tags-row">${v.gaps_skills.map(k=>`<span class="tag tag-gap">${escHtml(k)}</span>`).join('')}</div></div>` : ''}
    <div style="margin-top:12px"><button class="btn btn-secondary btn-sm" onclick="analisarVagaAtual()">🔄 Re-analisar</button></div>
  `;
}

function switchModalTab(tab) {
  document.querySelectorAll('.modal-tab').forEach(el => el.classList.toggle('active', el.dataset.modalTab === tab));
  document.getElementById('modal-tab-detalhes').style.display = tab === 'detalhes' ? 'block' : 'none';
  document.getElementById('modal-tab-analise').style.display = tab === 'analise' ? 'block' : 'none';
  document.getElementById('modal-tab-material').style.display = tab === 'material' ? 'block' : 'none';
  if (tab === 'material' && state.vagaAtual) loadMateriais(state.vagaAtual.id);
}

async function analisarVagaAtual() {
  if (!state.vagaAtual) return;
  toast('Analisando...');
  try {
    const v = await api.post(`/api/vagas/${state.vagaAtual.id}/analisar`);
    state.vagaAtual = v;
    renderModal(v);
    switchModalTab('analise');
    toast('Análise concluída!', 'success');
    if (state.tab === 'vagas') loadVagas(true);
    if (state.tab === 'dashboard') loadDashboard();
  } catch (e) { toast('Erro na análise: ' + e.message, 'error'); }
}

async function loadMateriais(vagaId) {
  const list = document.getElementById('materiais-list');
  try {
    const materiais = await api.get(`/api/vagas/${vagaId}/materiais`);
    if (!materiais.length) {
      list.innerHTML = '<p class="text-muted" style="padding:12px 0">Nenhum material gerado ainda.</p>';
      return;
    }
    list.innerHTML = materiais.map(m => `
      <div class="material-item">
        <div class="material-section-label" style="margin-bottom:10px">Gerado em ${fmtDate(m.data_geracao)}</div>

        <div style="margin-bottom:12px">
          <div class="material-item-header">
            <span class="material-section-label">Summary</span>
            <button class="btn-copy" onclick="copyText(${JSON.stringify(m.summary_personalizado)}, this)">Copiar</button>
          </div>
          <div class="material-text">${escHtml(m.summary_personalizado)}</div>
        </div>

        <div style="margin-bottom:12px">
          <div class="material-item-header">
            <span class="material-section-label">Mensagem LinkedIn</span>
            <button class="btn-copy" onclick="copyText(${JSON.stringify(m.mensagem_linkedin)}, this)">Copiar</button>
          </div>
          <div class="material-text">${escHtml(m.mensagem_linkedin)}</div>
        </div>

        <div>
          <div class="material-item-header">
            <span class="material-section-label">Email — ${escHtml(m.email_assunto)}</span>
            <button class="btn-copy" onclick="copyText(${JSON.stringify(m.email_assunto + '\n\n' + m.email_corpo)}, this)">Copiar tudo</button>
          </div>
          <div class="material-text">${escHtml(m.email_corpo)}</div>
        </div>
      </div>
    `).join('');
  } catch (e) { list.innerHTML = '<p class="text-muted">Erro ao carregar materiais</p>'; }
}

// ── Kanban ─────────────────────────────────────────────────
async function loadKanban() {
  const statuses = ['nova','analisada','candidatado','entrevista','oferta','rejeitado'];
  try {
    for (const s of statuses) {
      const data = await api.get(`/api/vagas?status=${s}&limit=100`);
      const col = document.getElementById('col-' + s);
      document.getElementById('col-count-' + s).textContent = data.total;
      col.innerHTML = data.vagas.map(v => `
        <div class="kanban-card" draggable="true" data-id="${v.id}" onclick="openModal(${v.id})">
          <div class="kanban-card-empresa">${escHtml(v.empresa)}</div>
          <div class="kanban-card-titulo">${escHtml(v.titulo)}</div>
          <div class="kanban-card-footer">
            <span class="score-badge ${scoreClass(v.score_match)}" style="font-size:11px">${v.score_match !== null ? v.score_match + '%' : '—'}</span>
            <span class="vaga-date">${fmtDate(v.data_encontrada)}</span>
          </div>
        </div>
      `).join('');
    }
    initDragDrop();
  } catch (e) { toast('Erro ao carregar kanban', 'error'); }
}

function initDragDrop() {
  document.querySelectorAll('.kanban-card').forEach(card => {
    card.addEventListener('dragstart', e => {
      state.draggedId = card.dataset.id;
      card.classList.add('dragging');
      e.dataTransfer.effectAllowed = 'move';
    });
    card.addEventListener('dragend', () => card.classList.remove('dragging'));
  });

  document.querySelectorAll('.kanban-cards').forEach(col => {
    col.addEventListener('dragover', e => { e.preventDefault(); col.classList.add('drag-over'); });
    col.addEventListener('dragleave', () => col.classList.remove('drag-over'));
    col.addEventListener('drop', async e => {
      e.preventDefault();
      col.classList.remove('drag-over');
      const newStatus = col.parentElement.dataset.status;
      if (state.draggedId && newStatus) {
        try {
          await api.put(`/api/vagas/${state.draggedId}`, { status: newStatus });
          loadKanban();
          if (state.tab === 'dashboard') loadDashboard();
        } catch (err) { toast('Erro ao mover vaga', 'error'); }
      }
      state.draggedId = null;
    });
  });
}

// ── Config ─────────────────────────────────────────────────
async function loadConfig() {
  try {
    const [schedStatus, config] = await Promise.all([
      api.get('/api/scheduler/status'),
      api.get('/api/config'),
    ]);

    state.schedulerRunning = schedStatus.running;
    const statusEl = document.getElementById('config-scheduler-status');
    const toggleBtn = document.getElementById('btn-scheduler-toggle');
    statusEl.textContent = schedStatus.running ? 'Ativo' : 'Inativo';
    statusEl.style.color = schedStatus.running ? 'var(--success)' : 'var(--danger)';
    toggleBtn.textContent = schedStatus.running ? 'Parar' : 'Iniciar';
    toggleBtn.className = 'btn ' + (schedStatus.running ? 'btn-danger' : 'btn-primary');

    document.getElementById('config-last-run').textContent = schedStatus.last_run ? new Date(schedStatus.last_run).toLocaleString('pt-BR') : 'Nunca';
    document.getElementById('config-next-run').textContent = schedStatus.next_run ? new Date(schedStatus.next_run).toLocaleString('pt-BR') : '—';

    document.getElementById('api-status-list').innerHTML = [
      [`API Key`, config.openai_configured],
      [`Endpoint: ${config.openai_base_url || '(padrão OpenAI)'}`, true],
      [`Modelo: ${config.ai_model}`, true],
      [`Currículo carregado`, config.cv_found],
    ].map(([name, ok]) =>
      `<div class="api-status-item">
        <span class="status-dot ${ok ? 'on' : 'off'}"></span>
        <span>${name}</span>
        <span class="text-muted">${ok ? '✓ Configurada' : '✗ Não configurada'}</span>
      </div>`
    ).join('');

    document.getElementById('keywords-list').innerHTML = config.keywords.map(k => `<span class="tag-config">${escHtml(k)}</span>`).join('');
    document.getElementById('locations-list').innerHTML = config.locations.map(l => `<span class="tag-config">${escHtml(l)}</span>`).join('');

    updateSchedulerDot(schedStatus.running);
  } catch (e) { toast('Erro ao carregar config', 'error'); }
}

function updateSchedulerDot(running) {
  const dot = document.querySelector('.scheduler-status .status-dot');
  if (dot) { dot.className = 'status-dot ' + (running ? 'on' : 'off'); }
}

// ── Event Listeners ────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  // Navegação
  document.querySelectorAll('.nav-item').forEach(el => {
    el.addEventListener('click', () => switchTab(el.dataset.tab));
  });

  // Botão buscar (dashboard)
  document.getElementById('btn-buscar').addEventListener('click', triggerBusca);
  document.getElementById('btn-buscar-vagas').addEventListener('click', triggerBusca);

  // Botão analisar batch
  document.getElementById('btn-analisar-batch').addEventListener('click', triggerAnaliseBatch);

  // Modal close
  document.getElementById('modal-close').addEventListener('click', closeModal);
  document.getElementById('modal-overlay').addEventListener('click', e => {
    if (e.target === document.getElementById('modal-overlay')) closeModal();
  });

  // Modal tabs
  document.querySelectorAll('.modal-tab').forEach(el => {
    el.addEventListener('click', () => switchModalTab(el.dataset.modalTab));
  });

  // Modal ações
  document.getElementById('btn-salvar-detalhes').addEventListener('click', salvarDetalhes);
  document.getElementById('btn-analisar-vaga').addEventListener('click', analisarVagaAtual);
  document.getElementById('btn-analisar-vaga-2').addEventListener('click', analisarVagaAtual);
  document.getElementById('btn-gerar-material').addEventListener('click', gerarMaterial);
  document.getElementById('btn-deletar-vaga').addEventListener('click', deletarVaga);

  // Filtros
  let filterTimer;
  document.getElementById('filter-search').addEventListener('input', e => {
    clearTimeout(filterTimer);
    filterTimer = setTimeout(() => { state.filters.search = e.target.value; loadVagas(true); }, 400);
  });
  document.getElementById('filter-status').addEventListener('change', e => { state.filters.status = e.target.value; loadVagas(true); });
  document.getElementById('filter-fonte').addEventListener('change', e => { state.filters.fonte = e.target.value; loadVagas(true); });
  document.getElementById('filter-score').addEventListener('change', e => { state.filters.score_min = e.target.value; loadVagas(true); });
  document.getElementById('filter-order').addEventListener('change', e => { state.filters.order_by = e.target.value; loadVagas(true); });

  // Load more
  document.getElementById('btn-load-more').addEventListener('click', () => loadVagas(false));

  // Adicionar manual
  document.getElementById('btn-add-manual').addEventListener('click', () => {
    document.getElementById('modal-add-overlay').style.display = 'flex';
  });
  document.getElementById('btn-close-add').addEventListener('click', () => {
    document.getElementById('modal-add-overlay').style.display = 'none';
  });
  document.getElementById('btn-cancel-add').addEventListener('click', () => {
    document.getElementById('modal-add-overlay').style.display = 'none';
  });
  document.getElementById('btn-salvar-add').addEventListener('click', adicionarVaga);

  // Scheduler toggle (config)
  document.getElementById('btn-scheduler-toggle').addEventListener('click', async () => {
    try {
      if (state.schedulerRunning) await api.post('/api/scheduler/stop');
      else await api.post('/api/scheduler/start');
      loadConfig();
    } catch (e) { toast('Erro ao alterar scheduler', 'error'); }
  });

  // Init
  loadDashboard();
  loadSchedulerStatus();
});

function closeModal() {
  document.getElementById('modal-overlay').style.display = 'none';
  state.vagaAtual = null;
}

async function triggerBusca() {
  const btn = document.getElementById('btn-buscar');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Buscando...';
  toast('Buscando vagas nos sites...');
  try {
    const r = await api.post('/api/vagas/buscar');
    toast(r.message, 'success');
    if (state.tab === 'dashboard') loadDashboard();
    if (state.tab === 'vagas') loadVagas(true);
  } catch (e) { toast('Erro na busca: ' + e.message, 'error'); }
  finally { btn.disabled = false; btn.innerHTML = '🔍 Buscar Vagas'; }
}

async function triggerAnaliseBatch() {
  const btn = document.getElementById('btn-analisar-batch');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Analisando...';
  toast('Analisando vagas pendentes...');
  try {
    const r = await api.post('/api/vagas/analisar-batch');
    toast(r.message, 'success');
    if (state.tab === 'dashboard') loadDashboard();
    if (state.tab === 'vagas') loadVagas(true);
  } catch (e) { toast('Erro: ' + e.message, 'error'); }
  finally { btn.disabled = false; btn.innerHTML = '⚡ Analisar Pendentes'; }
}

async function salvarDetalhes() {
  if (!state.vagaAtual) return;
  const body = {
    status: document.getElementById('modal-status-select').value,
    observacoes: document.getElementById('modal-obs').value,
    proximo_passo: document.getElementById('modal-proximo').value,
  };
  try {
    const v = await api.put(`/api/vagas/${state.vagaAtual.id}`, body);
    state.vagaAtual = v;
    toast('Salvo!', 'success');
    if (state.tab === 'vagas') loadVagas(true);
    if (state.tab === 'kanban') loadKanban();
    if (state.tab === 'dashboard') loadDashboard();
  } catch (e) { toast('Erro ao salvar', 'error'); }
}

async function deletarVaga() {
  if (!state.vagaAtual) return;
  if (!confirm(`Excluir "${state.vagaAtual.titulo}"?`)) return;
  try {
    await api.del(`/api/vagas/${state.vagaAtual.id}`);
    closeModal();
    toast('Vaga excluída', 'success');
    if (state.tab === 'vagas') loadVagas(true);
    if (state.tab === 'kanban') loadKanban();
    if (state.tab === 'dashboard') loadDashboard();
  } catch (e) { toast('Erro ao excluir', 'error'); }
}

async function gerarMaterial() {
  if (!state.vagaAtual) return;
  const btn = document.getElementById('btn-gerar-material');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Gerando...';
  toast('Gerando material personalizado...');
  try {
    await api.post(`/api/vagas/${state.vagaAtual.id}/gerar-material`);
    toast('Material gerado!', 'success');
    loadMateriais(state.vagaAtual.id);
  } catch (e) { toast('Erro: ' + e.message, 'error'); }
  finally { btn.disabled = false; btn.innerHTML = '✨ Gerar Material'; }
}

async function adicionarVaga() {
  const titulo = document.getElementById('add-titulo').value.trim();
  const empresa = document.getElementById('add-empresa').value.trim();
  if (!titulo || !empresa) { toast('Cargo e empresa são obrigatórios', 'error'); return; }
  try {
    await api.post('/api/vagas', {
      titulo,
      empresa,
      localidade: document.getElementById('add-localidade').value.trim(),
      url: document.getElementById('add-url').value.trim(),
      descricao: document.getElementById('add-descricao').value.trim(),
      salario: document.getElementById('add-salario').value.trim() || null,
      fonte: 'manual',
      keyword_busca: '',
    });
    document.getElementById('modal-add-overlay').style.display = 'none';
    ['add-titulo','add-empresa','add-localidade','add-url','add-descricao','add-salario'].forEach(id => {
      document.getElementById(id).value = '';
    });
    toast('Vaga adicionada!', 'success');
    loadVagas(true);
    loadDashboard();
  } catch (e) { toast('Erro: ' + e.message, 'error'); }
}

async function loadSchedulerStatus() {
  try {
    const s = await api.get('/api/scheduler/status');
    state.schedulerRunning = s.running;
    updateSchedulerDot(s.running);
  } catch {}
}
