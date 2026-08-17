
const API = 'http://localhost:8000';
let currentUser = null;

function getToken() {
  return sessionStorage.getItem('econshield_token');
}

function isAuthed() {
  return Boolean(getToken());
}

function authHeaders() {
  return { Authorization: `Bearer ${getToken()}` };
}

function updateClock() {
  document.getElementById('clock').textContent =
    new Date().toLocaleTimeString('en-GB');
}
setInterval(updateClock, 1000);
updateClock();

const TITLES = {
  register  : 'Register - Ghana Card Verification',
  login     : 'Sign In',
  dashboard : 'Command Dashboard',
  scanner   : 'Fraud Scanner',
  alerts    : 'Live Alerts',
  routes    : 'Smuggling Route Intelligence',
  labour    : 'Labour Market Forecaster',
  skills    : 'Skills Gap Analysis',
  api       : 'API Reference',
  settings  : 'Account Settings',
};

function go(id, btn) {
  if (!isAuthed() && !['register', 'login'].includes(id)) {
    authStatus('reg-status', 'Register with a valid Ghana Card or sign in before opening the dashboard.', 'info');
    goById('register');
    return;
  }

  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
  const panel = document.getElementById('panel-' + id);
  if (panel) panel.classList.add('active');
  if (btn) btn.classList.add('active');
  document.getElementById('topbar-title').textContent = TITLES[id] || id;
}

function goById(id) {
  const btn = document.querySelector(`.nav-item[data-panel="${id}"]`);
  go(id, btn);
}

function lockApp() {
  document.body.classList.add('auth-locked');
  goById('register');
}

function unlockApp(target = 'dashboard') {
  document.body.classList.remove('auth-locked');
  goById(target);
}

function logout() {
  sessionStorage.removeItem('econshield_token');
  sessionStorage.removeItem('econshield_user');
  currentUser = null;
  syncUserUI(null);
  lockApp();
}

function syncUserUI(user) {
  const fallback = { full_name: 'Guest', email: 'Register to continue' };
  const u = user || fallback;
  const initials = (u.full_name || 'ES')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map(part => part[0].toUpperCase())
    .join('') || 'ES';

  document.getElementById('user-avatar').textContent = initials;
  document.getElementById('sidebar-user-name').textContent = u.full_name || fallback.full_name;
  document.getElementById('sidebar-user-email').textContent = u.email || fallback.email;

  const status = user?.verification_status || '-';
  const fields = {
    'profile-name': user?.full_name || '-',
    'profile-email': user?.email || '-',
    'profile-card': user?.ghana_card_number || 'Verified Ghana Card',
    'profile-status': status.toUpperCase ? status.toUpperCase() : status,
    'profile-expiry': user?.card_expiry_date || '-',
  };
  Object.entries(fields).forEach(([id, value]) => {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  });
}

async function loadProfile() {
  if (!isAuthed()) return;
  try {
    const resp = await fetch(`${API}/auth/me`, { headers: authHeaders() });
    if (!resp.ok) throw new Error(`Profile ${resp.status}`);
    const data = await resp.json();
    currentUser = data.user;
    sessionStorage.setItem('econshield_user', JSON.stringify(data.user));
    syncUserUI(data.user);
  } catch {
    logout();
  }
}

function initAuthGate() {
  const cached = sessionStorage.getItem('econshield_user');
  if (cached) {
    try {
      currentUser = JSON.parse(cached);
      syncUserUI(currentUser);
    } catch {
      currentUser = null;
    }
  }

  if (isAuthed()) {
    unlockApp('dashboard');
    loadProfile();
  } else {
    lockApp();
  }
}
async function checkApi() {
  const dot = document.getElementById('api-dot');
  const txt = document.getElementById('api-status-text');
  try {
    const r = await fetch(`${API}/api/health`, { signal: AbortSignal.timeout(3000) });
    if (r.ok) {
      dot.classList.add('online');
      txt.textContent = 'Backend connected';
    } else {
      throw new Error();
    }
  } catch {
    dot.classList.remove('online');
    txt.textContent = 'Backend offline';
  }
}
checkApi();
setInterval(checkApi, 15000);
const loader    = document.getElementById('loader');
const loaderMsg = document.getElementById('loader-msg');

function showLoader(msg = 'Running AI Analysis...') {
  loaderMsg.textContent = msg;
  loader.classList.add('show');
}

function hideLoader() {
  loader.classList.remove('show');
}
const SAMPLE_DECLS = [
  { declaration_id: 'DEC-2025-04471', declared_value_usd: 8500,  weight_kg: 2200,  hs_code: '85', route: ['GH','CN','AE'], importer_age_days: 45,   duty_rate: 0.20, value_deviation_ratio: 0.12, num_line_items: 3,  transit_countries: 3, days_in_transit: 22, importer_tx_count: 2,  _importer: 'Goldcoast Imports Ltd',    _route_label: 'GH->CN->AE' },
  { declaration_id: 'DEC-2025-03812', declared_value_usd: 32000, weight_kg: 5400,  hs_code: '84', route: ['GH','NG','CN'], importer_age_days: 18,   duty_rate: 0.10, value_deviation_ratio: 0.22, num_line_items: 8,  transit_countries: 2, days_in_transit: 31, importer_tx_count: 1,  _importer: 'Accra Tech Ventures',      _route_label: 'GH->NG->CN' },
  { declaration_id: 'DEC-2025-04218', declared_value_usd: 15000, weight_kg: 8800,  hs_code: '27', route: ['GH','BJ','EU'], importer_age_days: 120,  duty_rate: 0.05, value_deviation_ratio: 0.28, num_line_items: 12, transit_countries: 2, days_in_transit: 18, importer_tx_count: 4,  _importer: 'West Africa Traders Co',   _route_label: 'GH->BJ->EU' },
  { declaration_id: 'DEC-2025-03994', declared_value_usd: 5800,  weight_kg: 420,   hs_code: '71', route: ['GH','TG','FR'], importer_age_days: 62,   duty_rate: 0.05, value_deviation_ratio: 0.15, num_line_items: 2,  transit_countries: 2, days_in_transit: 14, importer_tx_count: 3,  _importer: 'Kumasi Gold Exports',      _route_label: 'GH->TG->FR' },
  { declaration_id: 'DEC-2025-04601', declared_value_usd: 22000, weight_kg: 3100,  hs_code: '87', route: ['GH','CI','US'], importer_age_days: 200,  duty_rate: 0.20, value_deviation_ratio: 0.35, num_line_items: 6,  transit_countries: 2, days_in_transit: 28, importer_tx_count: 8,  _importer: 'Premier Auto Logistics',   _route_label: 'GH->CI->US' },
  { declaration_id: 'DEC-2025-04703', declared_value_usd: 95000, weight_kg: 420,   hs_code: '84', route: ['GH','DE'],     importer_age_days: 1200, duty_rate: 0.10, value_deviation_ratio: 1.05, num_line_items: 4,  transit_countries: 1, days_in_transit: 12, importer_tx_count: 85, _importer: 'Takoradi Shipping Co',     _route_label: 'GH->DE'    },
  { declaration_id: 'DEC-2025-04801', declared_value_usd: 4200,  weight_kg: 9800,  hs_code: '27', route: ['GH','CN','AE'], importer_age_days: 22,   duty_rate: 0.05, value_deviation_ratio: 0.08, num_line_items: 1,  transit_countries: 3, days_in_transit: 35, importer_tx_count: 1,  _importer: 'NewStar Resources Ltd',    _route_label: 'GH->CN->AE' },
  { declaration_id: 'DEC-2025-04922', declared_value_usd: 18000, weight_kg: 1200,  hs_code: '30', route: ['GH','IN'],     importer_age_days: 540,  duty_rate: 0.05, value_deviation_ratio: 0.92, num_line_items: 9,  transit_countries: 1, days_in_transit: 21, importer_tx_count: 32, _importer: 'Tema Pharma Distributors', _route_label: 'GH->IN'    },
];
const HS_BENCH = {
  '84': [2.5, 180], '85': [1.8, 220], '61': [3, 40],
  '27': [0.2, 1.5], '87': [4, 350],   '39': [0.8, 15],
  '71': [50, 9999], '30': [5, 500],
};

const RISK_ROUTES = [
  { c: ['GH','CN','AE'], w: 0.72, p: 'Value triangulation via Dubai' },
  { c: ['GH','NG','CN'], w: 0.65, p: 'Re-export under-invoicing via Nigeria' },
  { c: ['GH','BJ','EU'], w: 0.58, p: 'Mis-classification via Benin' },
  { c: ['GH','TG','FR'], w: 0.50, p: 'Informal re-export via Togo' },
  { c: ['GH','CI','US'], w: 0.44, p: 'Certificate fraud via Ivory Coast' },
];

function localScore(d) {
  const anomalies = [];
  let pen = 0;
  const vpk = d.declared_value_usd / Math.max(d.weight_kg, 0.01);
  const hs  = String(d.hs_code);

  if (HS_BENCH[hs]) {
    const [lo, hi] = HS_BENCH[hs];
    if (vpk < lo * 0.35) {
      anomalies.push(`Declared $${vpk.toFixed(2)}/kg is ${(lo / vpk).toFixed(1)}x below HS ${hs} benchmark ($${lo}/kg)`);
      pen += 25;
    } else if (vpk > hi * 2.5) {
      anomalies.push(`Declared $${vpk.toFixed(2)}/kg exceeds HS ${hs} ceiling by 2.5x`);
      pen += 15;
    }
  }

  const rs = new Set(d.route.map(r => r.trim().toUpperCase()));
  for (const rr of RISK_ROUTES) {
    if (rr.c.every(c => rs.has(c))) {
      anomalies.push(`Route matches flagged corridor: ${rr.p} (${[...rs].join('->')})`);
      pen += rr.w * 30;
      break;
    }
  }

  if (d.importer_age_days < 90 && d.declared_value_usd > 50000) {
    anomalies.push(`High-value shipment from importer registered only ${d.importer_age_days} days ago`);
    pen += 20;
  }

  const dev = d.value_deviation_ratio || 1;
  if (dev < 0.4) {
    anomalies.push(`Declared value is ${Math.round((1 - dev) * 100)}% below peer-shipment median`);
    pen += 18;
  }

  const ml   = Math.min((dev < 0.5 ? (1 - dev) * 35 : 0) + (d.importer_age_days < 90 ? 18 : 0) + (rs.size > 2 ? 8 : 0), 55);
  const risk = Math.min(ml * 0.55 + pen * 0.45, 100);
  const conf = Math.min(0.5 + risk * 0.005, 0.97);
  const loss = Math.max(d.declared_value_usd / Math.max(dev, 0.1) - d.declared_value_usd, 0) * d.duty_rate;

  if (!anomalies.length) anomalies.push('No rule triggers - ML statistical anomaly detected');

  const level  = risk >= 80 ? 'CRITICAL' : risk >= 60 ? 'HIGH' : risk >= 35 ? 'MEDIUM' : 'LOW';
  const actions = {
    CRITICAL : 'HOLD - Mandatory physical inspection and financial investigation',
    HIGH     : 'ESCALATE - Full documentary review and independent valuation audit',
    MEDIUM   : 'MONITOR - Flag for post-clearance audit within 30 days',
    LOW      : 'CLEAR - Standard processing; no intervention required',
  };

  return {
    risk_score             : Math.round(risk * 10) / 10,
    risk_level             : level,
    anomalies,
    estimated_revenue_loss : Math.round(loss),
    confidence             : Math.round(conf * 100) / 100,
    recommended_action     : actions[level],
  };
}
async function runScan() {
  const payload = {
    declaration_id        : document.getElementById('f-id').value,
    declared_value_usd    : parseFloat(document.getElementById('f-value').value),
    weight_kg             : parseFloat(document.getElementById('f-weight').value),
    hs_code               : document.getElementById('f-hs').value,
    route                 : document.getElementById('f-route').value.split(',').map(s => s.trim()),
    importer_age_days     : parseInt(document.getElementById('f-age').value),
    duty_rate             : parseFloat(document.getElementById('f-duty').value) / 100,
    value_deviation_ratio : parseFloat(document.getElementById('f-dev').value),
    transit_countries     : parseInt(document.getElementById('f-transit').value) || 0,
  };

  showLoader('Scoring declaration via Python API...');
  try {
    const resp = await fetch(`${API}/api/fraud/score`, {
      method  : 'POST',
      headers : { 'Content-Type': 'application/json' },
      body    : JSON.stringify(payload),
    });
    if (!resp.ok) throw new Error(`API ${resp.status}`);
    const data = await resp.json();
    renderFraudResult(data, 'POST /api/fraud/score -> 200 OK (Live Backend)');
  } catch {
    const local = localScore(payload);
    renderFraudResult(local, 'LOCAL FALLBACK - backend unavailable');
  } finally {
    hideLoader();
  }
}

function renderFraudResult(d, source) {
  const box = document.getElementById('fraud-result');
  box.classList.add('show');

  const colors = { CRITICAL: 'var(--red)', HIGH: 'var(--amber)', MEDIUM: '#8a6c00', LOW: 'var(--green)' };
  const score  = document.getElementById('r-score');
  score.textContent  = d.risk_score;
  score.style.color  = colors[d.risk_level] || 'var(--ink)';

  const lvl       = document.getElementById('r-level');
  lvl.textContent = d.risk_level;
  lvl.className   = 'badge ' + d.risk_level.toLowerCase();

  document.getElementById('r-conf').textContent   = Math.round(d.confidence * 100) + '%';
  document.getElementById('r-loss').textContent   = '$' + Number(d.estimated_revenue_loss).toLocaleString();
  document.getElementById('r-action').textContent = d.recommended_action;
  document.getElementById('r-source').textContent = source;

  document.getElementById('r-anomalies').innerHTML = d.anomalies
    .map(a => `<li><span class="anomaly-icon">!</span>${a}</li>`)
    .join('');
}
const DEMOS = {
  high    : { id: 'DEC-2025-04471', val: 8500,  wt: 2200, hs: '85', route: 'GH, CN, AE', age: 45,   duty: 20, dev: 0.12, transit: 3 },
  low     : { id: 'DEC-2025-04703', val: 95000, wt: 420,  hs: '84', route: 'GH, DE',     age: 1200, duty: 10, dev: 1.05, transit: 1 },
  transit : { id: 'DEC-2025-04801', val: 4200,  wt: 9800, hs: '27', route: 'GH, CN, AE', age: 22,   duty: 5,  dev: 0.08, transit: 3 },
};

function loadDemo(type) {
  const d = DEMOS[type];
  document.getElementById('f-id').value      = d.id;
  document.getElementById('f-value').value   = d.val;
  document.getElementById('f-weight').value  = d.wt;
  document.getElementById('f-hs').value      = d.hs;
  document.getElementById('f-route').value   = d.route;
  document.getElementById('f-age').value     = d.age;
  document.getElementById('f-duty').value    = d.duty;
  document.getElementById('f-dev').value     = d.dev;
  document.getElementById('f-transit').value = d.transit;
}
async function refreshAlerts() {
  showLoader('Batch-scoring declarations via API...');
  const payload = SAMPLE_DECLS.map(({ _importer, _route_label, ...d }) => d);
  let results;

  try {
    const resp = await fetch(`${API}/api/fraud/batch`, {
      method  : 'POST',
      headers : { 'Content-Type': 'application/json' },
      body    : JSON.stringify(payload),
    });
    results = await resp.json();
  } catch {
    results = payload.map(d => localScore(d));
  }

  hideLoader();
  const now  = new Date();
  const html = results.map((r, i) => {
    const d       = SAMPLE_DECLS[i];
    const t       = new Date(now - Math.random() * 3600000);
    const tStr    = t.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
    const barC    = r.risk_level === 'CRITICAL' ? 'var(--red)' : r.risk_level === 'HIGH' ? 'var(--amber)' : 'var(--green)';
    const statusLabel = { CRITICAL: 'HOLD', HIGH: 'In Review', MEDIUM: 'Monitor', LOW: 'Cleared' }[r.risk_level];
    const statusStyle = r.risk_level === 'CRITICAL' ? 'color:var(--red)' : r.risk_level === 'HIGH' ? 'color:var(--amber)' : 'color:var(--green)';

    return `<tr>
      <td style="font-size:11px;color:var(--ink-3)">${tStr}</td>
      <td class="mono">${d.declaration_id}</td>
      <td style="font-size:11.5px">${d._importer}</td>
      <td class="mono" style="font-size:11px">${d._route_label}</td>
      <td>$${d.declared_value_usd.toLocaleString()}</td>
      <td>
        <div style="display:flex;align-items:center;gap:6px">
          <div class="risk-bar"><div class="risk-fill" style="width:${r.risk_score}%;background:${barC}"></div></div>
          <strong>${r.risk_score}</strong>
        </div>
      </td>
      <td><span class="badge ${r.risk_level.toLowerCase()}">${r.risk_level}</span></td>
      <td style="color:${r.estimated_revenue_loss > 0 ? 'var(--red)' : 'var(--green)'}">
        $${Number(r.estimated_revenue_loss).toLocaleString()}
      </td>
      <td style="font-size:11px;color:var(--ink-3)">${r.anomalies.length} detected</td>
      <td style="${statusStyle};font-size:11.5px;font-weight:600">${statusLabel}</td>
    </tr>`;
  }).join('');

  document.getElementById('alerts-body').innerHTML  = html;
  document.getElementById('dash-alerts').innerHTML  = html;
}

const GHANA_EMP = {
  'Agriculture & Agri-tech' : 4920000,
  'Trade & Retail'           : 2610000,
  'Public Administration'    : 1150000,
  'Education'                : 720000,
  'Healthcare'               : 310000,
  'Construction'             : 680000,
  'Manufacturing'            : 680000,
  'Energy & Mining'          : 280000,
  'Financial Services'       : 195000,
  'Technology & ICT'         : 125000,
};

const SECTOR_PROFILES = {
  'Technology & ICT'        : { g: 0.12, a: 0.15, s: ['Cloud Architecture','Cybersecurity','AI/ML Engineering','Data Engineering'],         e: ['AI Governance Officer','Prompt Engineer','Digital Twin Analyst'] },
  'Financial Services'      : { g: 0.04, a: 0.38, s: ['RegTech Compliance','Quantitative Analysis','Digital Payments','AML Analytics'],      e: ['Open Banking Developer','ESG Risk Analyst','Crypto Compliance Officer'] },
  'Agriculture & Agri-tech' : { g: 0.03, a: 0.55, s: ['Precision Agriculture','Supply Chain Logistics','Cold-Chain Management','AgriData'],   e: ['Drone Fleet Operator','AgriData Scientist','Carbon Credit Auditor'] },
  'Manufacturing'           : { g: 0.02, a: 0.62, s: ['Robotics Maintenance','Quality Systems ISO','Industrial IoT','Lean Manufacturing'],    e: ['Cobotic Technician','Additive Mfg Specialist','Digital Maintenance Eng'] },
  'Healthcare'              : { g: 0.08, a: 0.12, s: ['Telemedicine','Health Informatics','Community Health Work','Mental Health'],           e: ['Digital Health Coach','Genomics Data Analyst','Pandemic Planner'] },
  'Construction'            : { g: 0.05, a: 0.35, s: ['BIM Modelling','Green Building','Project Mgmt PMI','Structural Engineering'],          e: ['Climate Resilience Eng','Smart City Planner','Offsite Construction Coord'] },
  'Trade & Retail'          : { g: 0.02, a: 0.48, s: ['E-commerce Operations','Last-Mile Logistics','Customer Analytics','Digital Marketing'], e: ['Sustainability Sourcing Mgr','AR/VR Retail Designer','Micro-Fulfilment Analyst'] },
  'Education'               : { g: 0.04, a: 0.08, s: ['EdTech Integration','STEM Instruction','Special Needs Education','Curriculum Design'],  e: ['Learning Experience Designer','AI Tutor Systems Mgr','Career Pathway Advisor'] },
  'Energy & Mining'         : { g: 0.06, a: 0.40, s: ['Renewable Energy Systems','Environmental Compliance','Grid Management','Battery Tech'], e: ['Battery Storage Engineer','Just Transition Coord','Smart Grid Analyst'] },
  'Public Administration'   : { g: 0.01, a: 0.30, s: ['GovTech e-Services','Policy Analytics','Procurement Mgmt','Change Management'],        e: ['Chief Digital Officer','Algorithmic Audit Advisor','Open Data Curator'] },
};

async function runLabour() {
  const gdp   = parseFloat(document.getElementById('l-gdp').value) / 100;
  const digit = parseFloat(document.getElementById('l-digit').value);
  showLoader('Running national labour forecast...');

  let results;
  try {
    const resp = await fetch(`${API}/api/labour/forecast`, {
      method  : 'POST',
      headers : { 'Content-Type': 'application/json' },
      body    : JSON.stringify({ gdp_growth_rate: gdp, digitisation_index: digit }),
    });
    results = await resp.json();
  } catch {
    const gdpFactor = 1 + (gdp - 0.03) * 2;
    results = Object.entries(GHANA_EMP).map(([sector, emp]) => {
      const p   = SECTOR_PROFILES[sector];
      if (!p) return null;
      const n12 = (p.g - p.a * digit * 0.3) * gdpFactor;
      const n36 = n12 * 2.8;
      const f12 = Math.round(emp * (1 + n12));
      const f36 = Math.round(emp * (1 + n36));
      const disp = Math.min(p.a * digit + Math.max(-n36, 0), 1);
      const pri  = disp > 0.55 ? 'URGENT' : disp > 0.30 ? 'HIGH' : disp > 0.15 ? 'MODERATE' : 'LOW';
      return { sector, current_employment: emp, forecast_12m: f12, forecast_36m: f36, net_change_12m: f12 - emp, net_change_36m: f36 - emp, displacement_risk: Math.round(disp * 1000) / 1000, training_priority: pri, skills_gap: p.s, emerging_roles: p.e };
    }).filter(Boolean).sort((a, b) => b.displacement_risk - a.displacement_risk);
  }

  hideLoader();
  renderForecasts(results);
}

function renderForecasts(results) {
  const grid   = document.getElementById('forecast-grid');
  const skills = document.getElementById('skills-content');
  grid.innerHTML = '';
  skills.innerHTML = '';

  results.forEach(r => {
    const pct  = Math.round(r.displacement_risk * 100);
    const barC = pct > 50 ? 'var(--red)' : pct > 30 ? 'var(--amber)' : 'var(--green)';
    const bCls = r.training_priority === 'URGENT' ? 'critical' : r.training_priority === 'HIGH' ? 'high' : r.training_priority === 'MODERATE' ? 'moderate' : 'low';
    const c12  = r.net_change_12m >= 0 ? `<span style="color:var(--green)">+${r.net_change_12m.toLocaleString()}</span>` : `<span style="color:var(--red)">${r.net_change_12m.toLocaleString()}</span>`;
    const c36  = r.net_change_36m >= 0 ? `<span style="color:var(--green)">+${r.net_change_36m.toLocaleString()}</span>` : `<span style="color:var(--red)">${r.net_change_36m.toLocaleString()}</span>`;

    grid.innerHTML += `
      <div class="fc">
        <div class="fc-head">
          <div><div class="fc-sector">${r.sector}</div><div class="fc-emp">${r.current_employment.toLocaleString()} employed</div></div>
          <span class="badge ${bCls}">${r.training_priority}</span>
        </div>
        <div class="fc-nums">
          <div class="fc-num"><div class="fc-num-lbl">12-Month</div><div class="fc-num-val">${r.forecast_12m.toLocaleString()}</div><div class="fc-num-chg">${c12}</div></div>
          <div class="fc-num"><div class="fc-num-lbl">36-Month</div><div class="fc-num-val">${r.forecast_36m.toLocaleString()}</div><div class="fc-num-chg">${c36}</div></div>
        </div>
        <div style="font-size:10.5px;color:var(--ink-3)">Displacement risk: <strong>${pct}%</strong></div>
        <div class="disp-track"><div class="disp-fill" style="width:${pct}%;background:${barC}"></div></div>
        <div class="skill-tags">${r.skills_gap.slice(0, 3).map(s => `<span class="skill-tag">${s}</span>`).join('')}</div>
      </div>`;

    skills.innerHTML += `
      <div class="card" style="margin-bottom:12px">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
          <div style="font-size:13px;font-weight:700;color:var(--ink)">${r.sector}</div>
          <span class="badge ${bCls}">${r.training_priority} PRIORITY</span>
        </div>
        <div class="grid-2" style="gap:12px">
          <div>
            <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;color:var(--ink-3);margin-bottom:6px">Critical Skills Needed</div>
            ${r.skills_gap.map(s => `<div style="font-size:12px;padding:4px 0;border-bottom:1px solid var(--border);color:var(--ink-2)">-> ${s}</div>`).join('')}
          </div>
          <div>
            <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;color:var(--ink-3);margin-bottom:6px">Emerging Roles (36-month)</div>
            ${r.emerging_roles.map(e => `<div style="font-size:12px;padding:4px 0;border-bottom:1px solid var(--border);color:var(--blue-dk)">* ${e}</div>`).join('')}
          </div>
        </div>
      </div>`;
  });
}

function buildCharts() {
  new Chart(document.getElementById('importChart'), {
    type: 'bar',
    data: {
      labels: ['HS27 Fuels', 'HS84 Machinery', 'HS87 Vehicles', 'HS85 Electronics', 'HS10 Cereals', 'HS39 Plastics', 'HS30 Pharma', 'HS72 Iron/Steel'],
      datasets: [{
        label: 'Import Value (USD B)',
        data: [5.28, 1.55, 1.21, 0.60, 0.58, 0.52, 0.48, 0.44],
        backgroundColor: ['#1558D6','#1558D6','#0A6B55','#0A6B55','#637B93','#637B93','#637B93','#637B93'],
        borderRadius: 4,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { font: { size: 10 } }, grid: { display: false } },
        y: { ticks: { font: { size: 10 }, callback: v => '$' + v + 'B' }, grid: { color: 'rgba(0,0,0,.04)' } },
      },
    },
  });

  new Chart(document.getElementById('empChart'), {
    type: 'doughnut',
    data: {
      labels: ['Agriculture (35.4%)', 'Trade & Retail (18.8%)', 'Public Admin (8.3%)', 'Education (5.2%)', 'Manufacturing (4.9%)', 'Construction (4.9%)', 'Healthcare (2.2%)', 'Energy & Mining (2.0%)', 'Financial (1.4%)', 'ICT (0.9%)'],
      datasets: [{
        data: [4920000, 2610000, 1150000, 720000, 680000, 680000, 310000, 280000, 195000, 125000],
        backgroundColor: ['#1558D6','#0A6B55','#637B93','#B45309','#C93B2A','#0B1826','#15803D','#8B5E0A','#4338ca','#0ea5e9'],
        borderWidth: 2,
        borderColor: '#fff',
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom', labels: { font: { size: 9.5 }, boxWidth: 10, padding: 8 } } },
    },
  });
}
window.addEventListener('DOMContentLoaded', () => {
  initAuthGate();
  buildCharts();
  refreshAlerts();
  runLabour();
});


// ==================================================================
//  AUTH - Registration & Login
// ==================================================================

/**
 * Show a thumbnail preview when a card image is selected.
 * The file stays in memory only - it's sent as FormData on submit.
 */
function previewUpload(side, input) {
  if (!input.files || !input.files[0]) return;
  const zone    = document.getElementById('zone-' + side);
  const preview = document.getElementById('preview-' + side);
  const reader  = new FileReader();
  reader.onload = e => {
    preview.src   = e.target.result;
    preview.style.display = 'block';
    zone.classList.add('has-image');
  };
  reader.readAsDataURL(input.files[0]);
}

/** Show a field-level error message. */
function fieldErr(id, msg) {
  const el = document.getElementById(id);
  if (el) { el.textContent = msg; el.style.display = msg ? 'block' : 'none'; }
}

/** Clear all registration field errors. */
function clearRegErrors() {
  ['err-fullname','err-email','err-password','err-confirm','err-images'].forEach(id => fieldErr(id, ''));
}

/**
 * Client-side validation for the registration form.
 * Returns true only if every field passes.
 */
function validateRegForm() {
  let ok = true;
  const name     = document.getElementById('r-fullname').value.trim();
  const email    = document.getElementById('r-email').value.trim();
  const password = document.getElementById('r-password').value;
  const confirm  = document.getElementById('r-confirm').value;
  const front    = document.getElementById('r-front').files[0];
  const back     = document.getElementById('r-back').files[0];

  if (!name) {
    fieldErr('err-fullname', 'Full name is required.');
    ok = false;
  }

  const emailRe = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  if (!email || !emailRe.test(email)) {
    fieldErr('err-email', 'Enter a valid email address.');
    ok = false;
  }

  if (password.length < 8) {
    fieldErr('err-password', 'Password must be at least 8 characters.');
    ok = false;
  }

  if (password !== confirm) {
    fieldErr('err-confirm', 'Passwords do not match.');
    ok = false;
  }

  if (!front || !back) {
    fieldErr('err-images', 'Please upload both the front and back of your Ghana Card.');
    ok = false;
  }

  return ok;
}

/**
 * Show a status message in the auth panels.
 * type: 'success' | 'error' | 'info'
 */
function authStatus(panelId, msg, type = 'info') {
  const el = document.getElementById(panelId);
  if (!el) return;
  const colours = {
    success : 'var(--green-lt)',
    error   : 'var(--red-lt)',
    info    : 'var(--blue-lt)',
  };
  const textCol = { success: 'var(--green)', error: 'var(--red)', info: 'var(--blue)' };
  el.style.cssText = `
    display:block; margin-top:16px; padding:12px 16px;
    background:${colours[type]}; border-radius:var(--radius-sm);
    font-size:12.5px; color:${textCol[type]}; line-height:1.5;
  `;
  el.textContent = msg;
}

function hideAuthStatus(panelId) {
  const el = document.getElementById(panelId);
  if (el) el.style.display = 'none';
}

// -- Auth cross-link helpers -------------------------------------
function navToLogin() {
  goById('login');
}

function navToRegister() {
  goById('register');
}

// -- Registration form submit ------------------------------------
document.getElementById('register-form').addEventListener('submit', async function(e) {
  e.preventDefault();
  clearRegErrors();
  hideAuthStatus('reg-status');

  if (!validateRegForm()) return;

  const btn = document.getElementById('reg-btn');
  btn.disabled = true;
  btn.textContent = 'Verifying Ghana Card...';

  // Build FormData - multipart/form-data, images stay in memory
  const fd = new FormData();
  fd.append('full_name',   document.getElementById('r-fullname').value.trim());
  fd.append('email',       document.getElementById('r-email').value.trim());
  fd.append('password',    document.getElementById('r-password').value);
  fd.append('front_image', document.getElementById('r-front').files[0]);
  fd.append('back_image',  document.getElementById('r-back').files[0]);

  try {
    const resp = await fetch(`${API}/auth/register`, {
      method : 'POST',
      body   : fd,  // browser sets Content-Type: multipart/form-data automatically
    });

    const data = await resp.json();

    if (resp.status === 201) {
      // Success - show confirmation
      authStatus('reg-status',
        `Registration successful. Your Ghana Card was verified. Sign in now to open the dashboard.`,
        'success'
      );
      this.reset();
      document.getElementById('preview-front').style.display = 'none';
      document.getElementById('preview-back').style.display  = 'none';
      document.getElementById('zone-front').classList.remove('has-image');
      document.getElementById('zone-back').classList.remove('has-image');
      document.getElementById('l-email').value = fd.get('email');
      setTimeout(navToLogin, 900);
    } else if (resp.status === 409) {
      authStatus('reg-status', `Warning: ${data.detail}`, 'error');
    } else if (resp.status === 422) {
      // MRZ validation failed or unprocessable input
      const detail = data.detail;
      if (typeof detail === 'string') {
        authStatus('reg-status', `Verification failed: ${detail}`, 'error');
      } else if (Array.isArray(detail)) {
        // FastAPI validation errors (missing fields, etc.)
        authStatus('reg-status', detail.map(d => d.msg).join('; '), 'error');
      } else {
        authStatus('reg-status', 'Verification failed. Check your card images and try again.', 'error');
      }
    } else {
      authStatus('reg-status', `Unexpected error (${resp.status}). Please try again.`, 'error');
    }
  } catch (err) {
    authStatus('reg-status',
      'Could not reach the backend. Please try again shortly.',
      'error'
    );
  } finally {
    btn.disabled    = false;
    btn.innerHTML   = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" width="14" height="14"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg> Verify Identity &amp; Register`;
  }
});

// -- Login form submit -------------------------------------------
document.getElementById('login-form').addEventListener('submit', async function(e) {
  e.preventDefault();
  hideAuthStatus('login-status');
  fieldErr('err-l-email', '');
  fieldErr('err-l-password', '');

  const email    = document.getElementById('l-email').value.trim();
  const password = document.getElementById('l-password').value;
  let ok = true;

  if (!email) { fieldErr('err-l-email', 'Email is required.'); ok = false; }
  if (!password) { fieldErr('err-l-password', 'Password is required.'); ok = false; }
  if (!ok) return;

  const btn = document.getElementById('login-btn');
  btn.disabled    = true;
  btn.textContent = 'Signing in...';

  try {
    const resp = await fetch(`${API}/auth/login`, {
      method  : 'POST',
      headers : { 'Content-Type': 'application/json' },
      body    : JSON.stringify({ email, password }),
    });

    const data = await resp.json();

    if (resp.ok) {
      // Store token in sessionStorage for use in API calls
      sessionStorage.setItem('econshield_token', data.access_token);
      sessionStorage.setItem('econshield_user', JSON.stringify(data.user));
      currentUser = data.user;
      syncUserUI(data.user);
      authStatus('login-status',
        `Welcome back, ${data.user.full_name}. Opening dashboard...`,
        'success'
      );
      // Navigate to dashboard after a short delay
      setTimeout(() => {
        unlockApp('dashboard');
        loadProfile();
      }, 700);
    } else if (resp.status === 401) {
      authStatus('login-status', data.detail, 'error');
    } else if (resp.status === 403) {
      authStatus('login-status', `Warning: ${data.detail}`, 'error');
    } else {
      authStatus('login-status', `Login failed (${resp.status}).`, 'error');
    }
  } catch (err) {
    authStatus('login-status',
      'Could not reach the backend. Please try again shortly.',
      'error'
    );
  } finally {
    btn.disabled  = false;
    btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" width="14" height="14"><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><polyline points="10 17 15 12 10 7"/><line x1="15" y1="12" x2="3" y2="12"/></svg> Sign In`;
  }
});

document.getElementById('password-form').addEventListener('submit', async function(e) {
  e.preventDefault();
  hideAuthStatus('password-status');

  const currentPassword = document.getElementById('s-current').value;
  const newPassword = document.getElementById('s-new').value;
  const confirm = document.getElementById('s-confirm').value;

  if (newPassword.length < 8) {
    authStatus('password-status', 'New password must be at least 8 characters.', 'error');
    return;
  }
  if (newPassword !== confirm) {
    authStatus('password-status', 'New passwords do not match.', 'error');
    return;
  }

  try {
    const resp = await fetch(`${API}/auth/password`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || 'Password update failed.');
    this.reset();
    authStatus('password-status', data.message, 'success');
  } catch (err) {
    authStatus('password-status', err.message || 'Could not update password.', 'error');
  }
});

document.getElementById('delete-form').addEventListener('submit', async function(e) {
  e.preventDefault();
  hideAuthStatus('delete-status');

  const password = document.getElementById('s-delete-password').value;
  if (!password) {
    authStatus('delete-status', 'Enter your password to confirm account deletion.', 'error');
    return;
  }

  if (!confirm('Delete your EconShield account permanently?')) return;

  try {
    const resp = await fetch(`${API}/auth/account`, {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ password }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || 'Account deletion failed.');
    authStatus('delete-status', data.message, 'success');
    setTimeout(logout, 800);
  } catch (err) {
    authStatus('delete-status', err.message || 'Could not delete account.', 'error');
  }
});
