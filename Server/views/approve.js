'use strict';
const el = id => document.getElementById(id);
const batch = '/api/admin/batch';
let busy = false;

async function request(path, method='GET', body) {
  const response = await fetch(path, {
    method, cache:'no-store', signal:AbortSignal.timeout(10000),
    headers:{'X-Duct-Tape-Request':'1', 'Content-Type':'application/json'},
    body:JSON.stringify(body)
  });
  if (!response.ok) throw response;
  return response.json();
}

function card(pc) {
  const row = document.createElement('article');
  const name = document.createElement('strong');
  name.textContent = pc.hostname;
  const time = document.createElement('p');
  time.textContent = pc.requested_at ? '요청 ' + new Date(pc.requested_at*1000).toLocaleString('ko-KR') : '요청 시각 미기록';
  const button = document.createElement('button');
  button.textContent = '승인';
  button.onclick = () => refresh(() => request('/api/admin/agents/'+encodeURIComponent(pc.device_id)+'/approve','POST'));
  row.append(name, time, button);
  return row;
}

async function refresh(action) {
  if (busy) return;
  busy = true;
  document.querySelectorAll('button').forEach(b => b.disabled=true);
  try {
    if (action) await action();
    const [{agents}, {window:w}] = await Promise.all([request('/api/admin/agents'), request(batch)]);
    const pending = agents.filter(pc => !pc.approved);
    el('pending').replaceChildren(...pending.map(card));
    el('count').textContent = '승인 대기 ' + pending.length + '대';
    el('durations').hidden = !!w;
    el('stop').hidden = !w;
    el('status').textContent = w ? (w.used >= w.capacity ? '한도 도달' : Math.ceil(w.remaining/60)+'분 남음')
      + ' · '+w.used+' / '+w.capacity+'대' : '꺼짐 · 최대 50대';
    el('notice').textContent = '5초마다 갱신';
    el('content').hidden = false;
    el('login').hidden = true;
  } catch (error) {
    el('login').hidden = error.status !== 401;
    el('content').hidden = true;
    el('notice').textContent = error.status === 401 ? '관리자 로그인이 필요합니다.' : '요청 실패. 5초 후 다시 확인합니다.';
  } finally {
    busy = false;
    document.querySelectorAll('button').forEach(b => b.disabled=false);
  }
}

for (const button of document.querySelectorAll('[data-minutes]')) {
  button.onclick = () => refresh(() => request(batch,'POST',{minutes:Number(button.dataset.minutes)}));
}
el('stop').onclick = () => refresh(() => request(batch,'DELETE'));
refresh();
setInterval(refresh,5000);
