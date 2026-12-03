/* ── Config ─────────────────────────────────────────────────────────────────── */
const API_BASE = (window.location.protocol === 'file:' || !window.location.hostname || ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname))
  ? (window.location.port === '8000' ? window.location.origin : 'http://localhost:8000')
  : window.location.origin;

/* ── Central Disease Registry (single source of truth for UI) ───────────────── */
let DISEASES = [
  { id: 1, slug: 'malaria',     name: 'Malaria',     color: '#1a5276' },
  { id: 2, slug: 'cholera',     name: 'Cholera',     color: '#2ecc71' },
  { id: 3, slug: 'dengue',      name: 'Dengue',      color: '#e74c3c' },
  { id: 4, slug: 'chikungunya', name: 'Chikungunya', color: '#9b59b6' },
  { id: 5, slug: 'typhoid',     name: 'Typhoid',     color: '#e67e22' },
];

function getDiseaseById(id) {
  return DISEASES.find(d => Number(d.id) === Number(id)) || DISEASES[0];
}

function getDiseaseName(id) {
  return getDiseaseById(id)?.name || 'Disease';
}

function populateDiseaseSelect(selectEl, opts = {}) {
  const el = typeof selectEl === 'string' ? document.getElementById(selectEl) : selectEl;
  if (!el) return;
  const { valueField = 'id', includeAll = false, selected = null } = opts;
  const current = selected !== null ? String(selected) : (el.value || '');
  const optionsHtml = [];
  if (includeAll) optionsHtml.push('<option value="">All Diseases</option>');
  DISEASES.forEach(d => {
    const val = d[valueField];
    optionsHtml.push(`<option value="${val}">${d.name}</option>`);
  });
  el.innerHTML = optionsHtml.join('');
  if (current && [...el.options].some(o => o.value === current)) {
    el.value = current;
  }
}

async function syncDiseasesFromAPI() {
  try {
    const res = await fetch(API_BASE + '/api/data/diseases');
    if (res.ok) {
      const list = await res.json();
      if (Array.isArray(list) && list.length) DISEASES = list;
    }
  } catch {}
  return DISEASES;
}

/* ── Auth helpers ───────────────────────────────────────────────────────────── */
const Auth = {
  getToken:  () => localStorage.getItem('access_token'),
  getUser:   () => { try { return JSON.parse(localStorage.getItem('user')); } catch { return null; } },
  isAdmin:   () => Auth.getUser()?.role === 'admin',
  isEpi:     () => ['admin','epidemiologist'].includes(Auth.getUser()?.role),
  isViewer:  () => Auth.getUser()?.role === 'viewer',
  clear:     () => localStorage.clear(),
  save:      (data) => {
    localStorage.setItem('access_token', data.access_token);
    localStorage.setItem('refresh_token', data.refresh_token);
    localStorage.setItem('user', JSON.stringify(data.user));
  },
  guard: (adminOnly = false, epiOnly = false) => {
    const user = Auth.getUser();
    if (!user) { window.location.href = 'index.html'; return false; }
    if (adminOnly && user.role !== 'admin') { window.location.href = 'dashboard.html'; return false; }
    if (epiOnly && !['admin','epidemiologist'].includes(user.role)) { window.location.href = 'dashboard.html'; return false; }
    return true;
  }
};

/* ── Fetch wrapper ──────────────────────────────────────────────────────────── */
async function apiFetch(path, options = {}, _retry = true) {
  const token = Auth.getToken();
  const headers = { ...(options.headers || {}) };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  if (!(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';

  let res;
  try {
    res = await fetch(API_BASE + path, { ...options, headers });
  } catch (err) {
    if (_retry) {
      Toast.info('Waking up server, please wait...');
      await new Promise(r => setTimeout(r, 3000));
      return apiFetch(path, options, false);
    }
    throw err;
  }
  if ((res.status === 502 || res.status === 503) && _retry) {
    Toast.info('Waking up server, please wait...');
    await new Promise(r => setTimeout(r, 3500));
    return apiFetch(path, options, false);
  }
  if (res.status === 401) { Auth.clear(); window.location.href = 'index.html'; return; }
  return res;
}

/* ── API ────────────────────────────────────────────────────────────────────── */
const API = {
  auth: {
    login:  (email, password) => apiFetch('/api/auth/login',  { method:'POST', body: JSON.stringify({email, password}) }),
    logout: ()                 => apiFetch('/api/auth/logout', { method:'POST' }),
  },
  data: {
    getDiseases:     ()               => apiFetch('/api/data/diseases'),
    upload:          (fd)             => apiFetch('/api/data/upload',          { method:'POST', body: fd }),
    getSources:      ()               => apiFetch('/api/data/sources'),
    getQualityMetrics: ()             => apiFetch('/api/data/quality-metrics'),
    getUploads:      ()               => apiFetch('/api/data/uploads'),
    downloadTemplate:(disease,format) => apiFetch(`/api/data/sample-template?disease=${disease}&format=${format}`),
  },
  models: {
    train:      (payload) => apiFetch('/api/models/train',        { method:'POST', body: JSON.stringify(payload) }),
    getStatus:  (jobId)   => apiFetch(`/api/models/status/${jobId}`),
    list:       ()        => apiFetch('/api/models'),
    deploy:     (id)      => apiFetch(`/api/models/${id}/deploy`, { method:'POST' }),
  },
  predictions: {
    generate: (payload)              => apiFetch('/api/predictions/generate', { method:'POST', body: JSON.stringify(payload) }),
    list:     (params)               => apiFetch('/api/predictions?' + new URLSearchParams(params)),
    getMapData:(disease_id, horizon) => apiFetch(`/api/predictions/map-data?disease_id=${disease_id}&horizon_weeks=${horizon}`),
  },
  alerts: {
    list:            (params)  => apiFetch('/api/alerts?' + new URLSearchParams(params)),
    acknowledge:     (id)      => apiFetch(`/api/alerts/${id}/acknowledge`, { method:'POST' }),
    resolve:         (id)      => apiFetch(`/api/alerts/${id}/resolve`,     { method:'POST' }),
    updateThresholds:(payload) => apiFetch('/api/alerts/thresholds',        { method:'PUT',  body: JSON.stringify(payload) }),
    getThresholds:   (diseaseId) => apiFetch(`/api/alerts/thresholds/${diseaseId}`),
  },
  reports: {
    download: (endpoint, params) => apiFetch(`/api/reports/${endpoint}?` + params.toString()),
  },
  users: {
    list:        ()          => apiFetch('/api/users'),
    create:      (payload)   => apiFetch('/api/users',        { method:'POST',   body: JSON.stringify(payload) }),
    update:      (id,payload)=> apiFetch(`/api/users/${id}`,  { method:'PUT',    body: JSON.stringify(payload) }),
    deactivate:  (id)        => apiFetch(`/api/users/${id}`,  { method:'DELETE' }),
    getAuditLogs:()          => apiFetch('/api/users/audit-logs'),
  },
};

/* ── Toast ──────────────────────────────────────────────────────────────────── */
const Toast = (() => {
  let container;
  const icons = { success:'fa-circle-check', error:'fa-circle-xmark', info:'fa-circle-info', warning:'fa-triangle-exclamation' };
  function init() {
    if (!container) {
      container = document.createElement('div');
      container.className = 'toast-container';
      document.body.appendChild(container);
    }
  }
  function show(msg, type = 'info') {
    init();
    const el = document.createElement('div');
    el.className = `toast-msg ${type}`;
    el.innerHTML = `<i class="fas ${icons[type]}"></i><span>${msg}</span>`;
    container.appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }
  return {
    success: (m) => show(m, 'success'),
    error:   (m) => show(m, 'error'),
    info:    (m) => show(m, 'info'),
    warning: (m) => show(m, 'warning'),
  };
})();

/* ── Modal ──────────────────────────────────────────────────────────────────── */
const Modal = {
  show(title, bodyHTML, footerHTML = '') {
    const existing = document.getElementById('app-modal');
    if (existing) existing.remove();
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';
    overlay.id = 'app-modal';
    overlay.innerHTML = `
      <div class="modal-box">
        <div class="modal-header">
          <h5>${title}</h5>
          <button class="btn-close-white" onclick="Modal.hide()">&times;</button>
        </div>
        <div class="modal-body">${bodyHTML}</div>
        ${footerHTML ? `<div class="modal-footer">${footerHTML}</div>` : ''}
      </div>`;
    overlay.addEventListener('click', e => { if (e.target === overlay) Modal.hide(); });
    document.body.appendChild(overlay);
  },
  hide() {
    const el = document.getElementById('app-modal');
    if (el) el.remove();
  }
};

/* ── Sidebar ────────────────────────────────────────────────────────────────── */
function renderSidebar(activePage) {
  const user = Auth.getUser();
  if (!user) return;

  const allNav = [
    { href:'dashboard.html',  icon:'fa-gauge-high',       label:'Dashboard',       roles:['admin','epidemiologist','viewer'] },
    { href:'predictions.html',icon:'fa-chart-line',        label:'Predictions',     roles:['admin','epidemiologist','viewer'] },
    { href:'alerts.html',     icon:'fa-bell',              label:'Alerts',          roles:['admin','epidemiologist','viewer'] },
    { href:'data.html',       icon:'fa-database',          label:'Data Management', roles:['admin','epidemiologist'] },
    { href:'models.html',     icon:'fa-brain',             label:'Model Training',  roles:['admin','epidemiologist'] },
    { href:'reports.html',    icon:'fa-file-chart-column', label:'Reports',         roles:['admin','epidemiologist','viewer'] },
    { href:'users.html',      icon:'fa-users-gear',        label:'User Management', roles:['admin'] },
  ];

  const visible = allNav.filter(n => n.roles.includes(user.role));
  const links = visible.map(n => `
    <a href="${n.href}" class="nav-link ${activePage === n.href ? 'active' : ''}">
      <i class="fas ${n.icon}"></i>${n.label}
    </a>`).join('');

  const html = `
    <div class="sidebar-brand">
      <div class="brand-icon"><i class="fas fa-virus-covid"></i></div>
      <div>
        <h5>DOPS India</h5>
        <small>Outbreak Prediction</small>
      </div>
    </div>
    <div class="sidebar-nav">
      <div class="nav-section">Navigation</div>
      ${links}
      <div class="nav-section" style="margin-top:1.5rem">Account</div>
      <div style="padding:0.5rem 1rem;color:rgba(255,255,255,0.7);font-size:13px">
        <div style="font-weight:600;color:#fff">${user.username}</div>
        <div style="font-size:11px;text-transform:capitalize;color:rgba(255,255,255,0.5)">${user.role}</div>
      </div>
      <button class="nav-link" onclick="handleLogout()">
        <i class="fas fa-right-from-bracket"></i>Logout
      </button>
    </div>`;

  const sidebar = document.getElementById('sidebar');
  if (sidebar) sidebar.innerHTML = html;

  const topbar = document.getElementById('mobile-topbar');
  if (topbar) {
    topbar.innerHTML = `
      <button onclick="document.getElementById('sidebar').classList.toggle('open')"
        style="background:none;border:none;color:#fff;font-size:20px"><i class="fas fa-bars"></i></button>
      <span style="font-weight:700;font-size:15px">DOPS India</span>
      <i class="fas fa-virus-covid"></i>`;
  }

  document.addEventListener('click', e => {
    const sb = document.getElementById('sidebar');
    if (sb && sb.classList.contains('open') && !sb.contains(e.target)) {
      sb.classList.remove('open');
    }
  });

  const main = document.querySelector('.main-content');
  if (main && !document.getElementById('app-footer')) {
    const footer = document.createElement('footer');
    footer.id = 'app-footer';
    footer.style.cssText = 'margin-top:2rem;padding-top:1rem;border-top:1px solid #dee2e6;font-size:12px;color:#7f8c8d;text-align:center;';
    footer.textContent = 'DOPS India — Disease Outbreak Prediction System (IDSP / MoHFW)';
    main.appendChild(footer);
  }
}

async function handleLogout() {
  try { await API.auth.logout(); } catch {}
  Auth.clear();
  Toast.info('Logged out successfully');
  setTimeout(() => window.location.href = 'index.html', 500);
}

/* ── Helpers ────────────────────────────────────────────────────────────────── */
function fmtDate(d) { return d ? new Date(d).toLocaleDateString() : '—'; }
function fmtDateTime(d) { return d ? new Date(d).toLocaleString() : '—'; }
function levelBadge(level) {
  const map = { low:'badge-low', medium:'badge-medium', high:'badge-high', critical:'badge-critical' };
  return `<span class="badge-custom ${map[level]||'badge-medium'}">${(level||'').toUpperCase()}</span>`;
}
function skeleton(h = 56) { return `<div class="skeleton" style="height:${h}px;border-radius:8px;margin-bottom:8px"></div>`; }

/* ── India Choropleth Map ───────────────────────────────────────────────────── */
const RISK_COLORS = {
  low:      '#2ecc71',
  medium:   '#f1c40f',
  high:     '#e67e22',
  critical: '#e74c3c',
  none:     '#cccccc',
};

const STATE_NAME_ALIASES = {
  'andaman & nicobar island': 'AN',
  'andaman and nicobar islands': 'AN',
  'andaman & nicobar islands': 'AN',
  'andhra pradesh': 'AP',
  'arunachal pradesh': 'AR',
  'arunanchal pradesh': 'AR',
  'assam': 'AS',
  'bihar': 'BR',
  'chandigarh': 'CH',
  'chhattisgarh': 'CT',
  'chattisgarh': 'CT',
  'dadra and nagar haveli and daman and diu': 'DH',
  'dadra & nagar haveli': 'DH',
  'dadara & nagar havelli': 'DH',
  'daman & diu': 'DH',
  'daman and diu': 'DH',
  'delhi': 'DL',
  'nct of delhi': 'DL',
  'goa': 'GA',
  'gujarat': 'GJ',
  'haryana': 'HR',
  'himachal pradesh': 'HP',
  'jammu & kashmir': 'JK',
  'jammu and kashmir': 'JK',
  'jharkhand': 'JH',
  'karnataka': 'KA',
  'kerala': 'KL',
  'ladakh': 'LA',
  'lakshadweep': 'LD',
  'madhya pradesh': 'MP',
  'maharashtra': 'MH',
  'manipur': 'MN',
  'meghalaya': 'ML',
  'mizoram': 'MZ',
  'nagaland': 'NL',
  'odisha': 'OD',
  'orissa': 'OD',
  'puducherry': 'PY',
  'pondicherry': 'PY',
  'punjab': 'PB',
  'rajasthan': 'RJ',
  'sikkim': 'SK',
  'tamil nadu': 'TN',
  'telangana': 'TG',
  'tripura': 'TR',
  'uttar pradesh': 'UP',
  'uttarakhand': 'UT',
  'uttaranchal': 'UT',
  'west bengal': 'WB',
};

let _indiaGeoCache = null;

function renderRiskLegend(containerId) {
  const el = document.getElementById(containerId);
  if (!el) return;
  const items = [
    { label: 'Low',      color: RISK_COLORS.low },
    { label: 'Medium',   color: RISK_COLORS.medium },
    { label: 'High',     color: RISK_COLORS.high },
    { label: 'Critical', color: RISK_COLORS.critical },
    { label: 'No Data',  color: RISK_COLORS.none },
  ];
  el.innerHTML = items.map(i => `
    <span class="d-flex align-items-center gap-1">
      <span style="width:11px;height:11px;border-radius:3px;background:${i.color};border:1px solid rgba(0,0,0,0.15);display:inline-block"></span>
      ${i.label}
    </span>`).join('');
}

function initIndiaMap(containerId) {
  const indiaBounds = L.latLngBounds([5.5, 67.0], [37.5, 98.5]);
  const map = L.map(containerId, {
    center: [22.5, 79.0],
    zoom: 4,
    minZoom: 4,
    maxZoom: 8,
    maxBounds: indiaBounds,
    maxBoundsViscosity: 1.0,
  });
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '© OpenStreetMap contributors | Boundaries: DataMeet',
  }).addTo(map);
  return map;
}

async function getIndiaGeoJSON() {
  if (_indiaGeoCache) return _indiaGeoCache;
  try {
    const res = await fetch('data/india_states.geojson');
    if (res.ok) {
      _indiaGeoCache = await res.json();
      return _indiaGeoCache;
    }
  } catch {}
  const remoteRes = await fetch('https://raw.githubusercontent.com/datameet/maps/master/website/docs/data/geojson/states.geojson');
  if (!remoteRes.ok) throw new Error('Failed to load India GeoJSON');
  _indiaGeoCache = await remoteRes.json();
  return _indiaGeoCache;
}

function _resolveFeatureState(props, byCode, byName) {
  const rawName = props.state_name || props.ST_NM || props.NAME_1 || props.name || '';
  const normName = String(rawName).trim().toLowerCase();
  const code = String(props.state_code || STATE_NAME_ALIASES[normName] || '').trim().toUpperCase();
  let pt = (code && byCode[code]) || (normName && byName[normName]) || null;
  if (!pt && code === 'JK' && byCode['LA']) pt = byCode['LA'];
  const displayName = props.state_name || rawName || code || 'Unknown';
  return { code, displayName, pt };
}

async function renderIndiaChoropleth(map, prevLayer, mapData, diseaseName = 'Malaria') {
  if (prevLayer && map.hasLayer(prevLayer)) {
    map.removeLayer(prevLayer);
  }
  const geo = await getIndiaGeoJSON();
  const byCode = {};
  const byName = {};
  (mapData || []).forEach(pt => {
    if (pt.state_code) byCode[String(pt.state_code).trim().toUpperCase()] = pt;
    if (pt.state_name) byName[String(pt.state_name).trim().toLowerCase()] = pt;
  });

  const layer = L.geoJSON(geo, {
    style: (feature) => {
      const { pt } = _resolveFeatureState(feature.properties || {}, byCode, byName);
      const level = pt ? String(pt.alert_level || 'low').toLowerCase() : 'none';
      return {
        fillColor: RISK_COLORS[level] || RISK_COLORS.none,
        weight: 1.2,
        opacity: 1,
        color: '#ffffff',
        fillOpacity: pt ? 0.82 : 0.65,
      };
    },
    onEachFeature: (feature, featureLayer) => {
      const { code, displayName, pt } = _resolveFeatureState(feature.properties || {}, byCode, byName);
      const level = pt ? String(pt.alert_level || 'low').toLowerCase() : 'none';
      const levelColor = RISK_COLORS[level] || '#7f8c8d';

      const tooltipHtml = pt
        ? `<div style="font-size:12px;line-height:1.45">
             <strong>${displayName}${code ? ` (${code})` : ''}</strong><br>
             Disease: <strong>${diseaseName}</strong><br>
             Risk Level: <strong style="color:${levelColor}">${level.toUpperCase()}</strong> (${(pt.outbreak_probability * 100).toFixed(1)}%)<br>
             Predicted Cases: <strong>${Math.round(pt.predicted_cases || 0)}</strong>
           </div>`
        : `<div style="font-size:12px;line-height:1.45">
             <strong>${displayName}${code ? ` (${code})` : ''}</strong><br>
             Disease: <strong>${diseaseName}</strong><br>
             Risk Level: <span style="color:#7f8c8d">No Data</span><br>
             Predicted Cases: —
           </div>`;

      featureLayer.bindTooltip(tooltipHtml, { sticky: true });
      featureLayer.bindPopup(tooltipHtml);
      featureLayer.on({
        mouseover: (e) => {
          e.target.setStyle({ weight: 3, color: '#1a3c5e', fillOpacity: 0.94 });
          if (!L.Browser.ie && !L.Browser.opera && !L.Browser.edge) {
            e.target.bringToFront();
          }
        },
        mouseout: (e) => {
          layer.resetStyle(e.target);
        },
      });
    },
  }).addTo(map);

  if (!prevLayer) {
    try {
      map.fitBounds(layer.getBounds(), { padding: [10, 10] });
    } catch {}
  }
  return layer;
}
