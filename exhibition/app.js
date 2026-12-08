'use strict';

const $ = (selector) => document.querySelector(selector);
const labels = {news: '뉴스·공시', economy: '거시경제', market: '시장·수급', semiconductor: '반도체 기술', integrator: '종합 분석'};
const stages = new Map([...document.querySelectorAll('.stage')].map(node => [node.dataset.role, node]));
const states = {waiting: '대기', running: '분석 중', playing: '재생 중', done: '완료', error: '중단'};
const form = $('#question-form');
const field = $('#question');
const modal = $('#report-dialog');
let sequence = 0;
let activeRequest;
let currentReport;
let configured = true;

function tag(name, text, className) {
  const node = document.createElement(name);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function fold(title, ...children) {
  const details = tag('details');
  details.append(tag('summary', title), ...children);
  return details;
}

function citations(list) {
  const group = tag('div', undefined, 'evidence');
  if (!list?.length) return group;
  for (const item of list) {
    const quote = tag('blockquote', item.quote);
    const id = tag('small', item.id);
    group.append(fold(item.title + (item.date ? ' · ' + item.date : ''), quote, id));
  }
  return group;
}

function description(label, value) {
  const line = tag('p');
  line.append(tag('strong', label + ' '), document.createTextNode(value));
  return line;
}

function analystBody(analysis) {
  const content = tag('div');
  if (!analysis.findings.length) {
    content.append(tag('p', '이 분야는 판단을 유보했습니다.', 'finding'));
    const notes = tag('ul');
    if (analysis.withheld_count) {
      notes.append(tag('li', '근거 검토에서 보류된 해석 ' + analysis.withheld_count + '건'));
    }
    for (const item of new Set(analysis.missing)) notes.append(tag('li', item));
    if (notes.childElementCount) content.append(fold('검토 내용 보기', notes));
    return content;
  }
  content.append(tag('small', analysis.summary_label), tag('p', analysis.summary, 'finding'));
  for (const [i, finding] of analysis.findings.entries()) {
    const details = fold('분석 ' + (i + 1) + ' · 근거 ' + finding.citations.length + '건');
    if (finding.text !== analysis.summary) details.append(tag('p', finding.text));
    details.append(citations(finding.citations));
    const conditions = [];
    if (finding.counter) conditions.push(description('반대 조건', finding.counter));
    if (finding.uncertainty) conditions.push(description('불확실성', finding.uncertainty));
    if (conditions.length) details.append(fold('판단 조건 보기', ...conditions));
    content.append(details);
  }
  if (analysis.withheld_count) content.append(tag('small', '근거 검토로 보류된 해석 ' + analysis.withheld_count + '건'));
  return content;
}

function renderReport(report) {
  const mode = report.mode === 'live' ? '실시간 API 분석' : '저장된 실제 사례';
  const parts = [tag('small', mode + ' · 자료 기준 ' + report.as_of + ' 09:00 KST'),
    tag('h2', report.company + ' 분석 리포트'), description('분석 질문', report.question),
    tag('h3', '종합 답변'), tag('p', report.answer), citations(report.answer_citations),
    tag('h3', '기간별 전망')];
  const directions = {UP: '상승', NON_UP: '비상승', ABSTAIN: '판단 유보'};
  for (const row of report.horizons) {
    const direction = directions[row.direction] || '검증 보류';
    const percent = typeof row.percent === 'number' ? ' · ' + row.percent.toFixed(2) + '%' : '';
    const nodes = [tag('p', row.reason)];
    if (row.counter) nodes.push(description('반대 조건', row.counter));
    if (row.limits) nodes.push(description('한계', row.limits));
    nodes.push(citations(row.citations));
    parts.push(fold(row.days + '달력일 · ' + direction + percent, ...nodes));
  }
  parts.push(tag('h3', '전문가 분석'));
  for (const analyst of report.analyses) parts.push(fold(labels[analyst.role], analystBody(analyst)));
  parts.push(tag('small', '전망은 자료 기준일 당시 근거로 산출한 모델 추정입니다.'));
  $('#report-content').replaceChildren(...parts);
}

function status(text, error = false) {
  $('#status').textContent = text;
  $('#status').classList.toggle('status-error', error);
}

function stage(role, state, content) {
  const row = stages.get(role);
  row.dataset.state = state;
  row.querySelector('.stage-state').textContent = states[state];
  if (content) row.querySelector('.stage-result').replaceChildren(tag('h3', labels[role]), content);
  const done = [...stages.values()].filter(node => node.dataset.state === 'done').length;
  $('#progress').textContent = done + ' / 5';
}

for (const row of stages.values()) {
  row.addEventListener('toggle', () => {
    if (!row.open) return;
    const panel = row.querySelector('.stage-result').getBoundingClientRect();
    const hidden = panel.top + Math.min(panel.height, 112) + 12 - window.innerHeight;
    if (hidden > 0) window.scrollBy(0, Math.ceil(hidden));
  });
}

function clearRun() {
  sequence++;
  if (location.search) history.replaceState(null, '', location.pathname);
  activeRequest?.abort();
  activeRequest = null;
  currentReport = null;
  if (modal.open) modal.close();
  $('#report-content').replaceChildren();
  $('#open-report').disabled = true;
  $('#start').disabled = !configured;
  $('#mode').textContent = '실시간 분석';
  for (const [role, row] of stages) {
    row.open = false;
    stage(role, 'waiting', tag('p', '이 단계의 결과를 기다리고 있습니다.'));
  }
  status(configured ? '질문을 입력하거나 저장 사례를 선택하세요.' : 'API 키가 설정되지 않았습니다. 저장 사례를 이용할 수 있어요.');
  return sequence;
}

function receive(event) {
  if (event.type === 'started') {
    const message = event.checking ? '기간별 전망의 설명과 근거를 대조하고 있습니다.' : labels[event.role] + ' 에이전트가 분석 중입니다.';
    stage(event.role, 'running', tag('p', message));
    status(message);
  } else if (event.type === 'agent') {
    stage(event.role, 'done', analystBody(event.analysis));
  } else if (event.type === 'report') {
    currentReport = event.report;
    const summary = tag('div');
    summary.append(tag('p', currentReport.answer), citations(currentReport.answer_citations));
    stage('integrator', 'done', summary);
    $('#open-report').disabled = false;
    status(currentReport.company + ' 분석을 모두 열어볼 수 있습니다.');
  } else if (event.type === 'error') {
    throw new Error(event.message);
  }
}

function fail(error) {
  const message = error.message === 'Failed to fetch' ? '로컬 서버 연결을 확인한 뒤 다시 시도해 주세요.' : error.message;
  for (const [role, row] of stages) {
    if (row.dataset.state === 'running') stage(role, 'error', tag('p', message));
  }
  status(message, true);
}

async function readLive(response, token) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  while (token === sequence) {
    const {value, done} = await reader.read();
    if (token !== sequence) return;
    pending += decoder.decode(value, {stream: !done});
    const lines = pending.split('\n');
    pending = lines.pop();
    for (const line of lines) if (line.trim()) receive(JSON.parse(line));
    if (done) {
      if (pending.trim()) receive(JSON.parse(pending));
      if (!currentReport) throw new Error('분석 연결이 종료됐습니다. 다시 시도하거나 저장 사례를 열어 주세요.');
      break;
    }
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  const question = field.value.trim();
  if (!question) { field.focus(); return; }
  const code = form.elements.company.value;
  const token = clearRun();
  activeRequest = new AbortController();
  $('#start').disabled = true;
  status('에이전트에 질문을 전달하고 있습니다.');
  try {
    const response = await fetch('/api/analyze', {method: 'POST',
      headers: {'Content-Type': 'application/json'}, signal: activeRequest.signal,
      body: JSON.stringify({code, question})});
    if (!response.ok) throw new Error((await response.json()).error);
    await readLive(response, token);
  } catch (error) {
    if (sequence === token) fail(error);
  } finally {
    if (sequence === token) $('#start').disabled = !configured;
  }
});

$('#replay').addEventListener('click', async () => {
  const code = form.elements.company.value;
  const token = clearRun();
  activeRequest = new AbortController();
  $('#mode').textContent = '저장 사례 재생';
  status('이전에 생성된 실제 분석을 불러오고 있습니다.');
  try {
    const response = await fetch('/api/replay/' + code, {signal: activeRequest.signal});
    if (!response.ok) throw new Error('저장 사례를 읽을 수 없습니다.');
    const report = await response.json();
    if (token !== sequence) return;
    field.value = report.question;
    for (const role of stages.keys()) {
      const message = labels[role] + ' · 저장된 분석을 재생하고 있습니다.';
      stage(role, 'playing', tag('p', message));
      status(message);
      await new Promise(resolve => setTimeout(resolve, 450));
      if (token !== sequence) return;
      if (role === 'integrator') receive({type: 'report', report});
      else stage(role, 'done', analystBody(report.analyses.find(analysis => analysis.role === role)));
    }
  } catch (error) {
    if (sequence === token) fail(error);
  }
});

for (const radio of form.elements.company) radio.addEventListener('change', () => {
  clearRun(); field.value = '';
});
$('#reset').addEventListener('click', () => { clearRun(); field.value = ''; field.focus(); });
$('#open-report').addEventListener('click', () => {
  if (!currentReport) return;
  if (currentReport.run_id) history.replaceState(null, '', '?report=' + currentReport.run_id);
  renderReport(currentReport);
  modal.showModal();
  modal.scrollTop = 0;
});
$('#close-report').addEventListener('click', () => modal.close());
async function openSavedRun(id) {
  const token = clearRun();
  try {
    const response = await fetch('/api/report/' + encodeURIComponent(id));
    if (!response.ok) throw new Error('이 노트북에서 해당 리포트를 찾을 수 없습니다.');
    const report = await response.json();
    if (sequence !== token) return;
    form.elements.company.value = report.code;
    field.value = report.question;
    $('#mode').textContent = '완료된 API 분석';
    for (const analysis of report.analyses) receive({type: 'agent', role: analysis.role, analysis});
    receive({type: 'report', report});
    $('#open-report').click();
  } catch (error) {
    if (sequence === token) fail(error);
  }
}
const savedId = new URLSearchParams(location.search).get('report');
if (savedId) openSavedRun(savedId);
fetch('/api/status').then(response => response.json()).then(info => {
  configured = info.configured;
  if (!configured) {
    $('#start').disabled = true;
    if (!sequence) clearRun();
  }
}).catch(() => { if (!sequence) status('전시 서버 연결을 확인해 주세요.', true); });
