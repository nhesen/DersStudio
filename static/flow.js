'use strict';
function waves(){
 const heights=[12,24,16,37,61,41,80,97,69,44,54,32,17,24,11]
 const threads=Array.from({length:38},(_,i)=>'<path d="M-20 '+(139+i*3)+' C255 '+(120+i*3.3)+' 345 '+(343-i*2.6)+' 590 '+(167-i*1.8)+' S852 '+(4+i*2.2)+' 1030 '+(58+i*.8)+' Q1130 '+(95-i*1.8)+' 1250 '+(-9-i*1.6)+'"/>').join('')
 const back=Array.from({length:25},(_,i)=>'<path d="M240 '+(220+i*6)+' C550 '+(70+i*4)+' 725 '+(260-i*3)+' 956 '+(170-i)+' S1130 '+(81+i*3)+' 1250 '+(20+i*3)+'"/>').join('')
 return '<svg class="silk" viewBox="0 0 1200 235" fill="none" preserveAspectRatio="none" aria-hidden="true"><g stroke="#fff" stroke-width="1" opacity=".57">'+threads+'</g><g stroke="#fff" opacity=".39" stroke-width="1">'+back+'</g><path d="M270 320C677 334 651 -85 996 49Q1143 112 1270 -18L1260 -90Q1120 17 992 6C738 -82 627 154 437 221Z" fill="white" fill-opacity=".12"/></svg><div class="equalizer" aria-hidden="true"><div class="wave">'+heights.map((v,i)=>'<b style="--h:'+v+'%;--dur:'+(1.1+(i*13%7)/8)+'s;--delay:-'+i*.31+'s"></b>').join('')+'</div></div>'
}

document.querySelector('.hero').insertAdjacentHTML('afterbegin',waves());
$('cloudOffset').innerHTML = $('lipOffset').innerHTML;
let account, localFormat = 'mp3', cloudFormat = 'mp4';
function saved(key) {
  try { return localStorage.getItem('ders.'+key) || ''; } catch { return ''; }
}
function save(key, value) {
  try { localStorage.setItem('ders.'+key, value); }
  catch { toast('Brauzer ayarı saxlaya bilmədi. Bu sessiyada istifadə edə bilərsiniz.'); }
}
function datasetFrom(value) {
  const m = value.trim().match(/^(?:https:\/\/(?:www\.)?kaggle\.com\/datasets\/)?([a-z0-9][a-z0-9_-]{0,49}\/[a-z0-9][a-z0-9_-]{0,99})\/?$/i);
  return m ? m[1].toLowerCase() : '';
}
function setDataset(ref, resetOffset = true) {
  $('dataset').value = $('cloudDataset').value = ref;
  $('permission').checked = false;
  if (resetOffset) $('cloudOffset').value = '0';
  if (ref !== saved('dataset')) save('dataset',ref);
  connections();
}
function connections() {
  const ref = datasetFrom($('cloudDataset').value);
  $('datasetName').textContent = ref || 'Şəxsi dataset';
  $('datasetState').textContent = ref ? 'Seçilib' : 'Əlavə et';
  const live = state.live?.connected;
  $('connection').textContent = live ? 'Canlı sessiya' : account ? 'Qoşulub' : 'Giriş';
  $('connection').classList.toggle('ok',!!(live || account));
  $('accountName').textContent = live ? state.live.gpu : account ? '@' + account.username : 'NVIDIA T4 ×2';
  $('gpuState').textContent = live ? 'Canlı sessiya' : account ? 'Qoşulub' : 'Yoxla';
  document.querySelector('.hero').classList.toggle('connected',!!(live || account));
  $('localName').textContent = state.tools.voice ? 'LocalDoc' : 'FFmpeg';
  $('localState').textContent = state.tools.ffmpeg ? 'Aktivdir' : 'Quraşdır';
  $('localState').classList.toggle('ok',!!state.tools.ffmpeg);
}
async function checkAccount() {
  if ($('checkAccount').disabled) return;
  for(const id of ['checkAccount','gpuState','checkHome']) $(id).disabled = true;
  show('suggestions',false);
  $('loginState').textContent = 'Hesab yoxlanılır…';
  $('gpuState').textContent = 'Gözlə…';
  try {
    account = await api('kaggle/account','POST');
    $('loginState').textContent = '@' + account.username;
    const profiles = (account.datasets || []).filter(ref => datasetFrom(ref) === ref);
    $('privateProfiles').replaceChildren(new Option('Profil seçin',''),...profiles.map(ref => new Option(ref,ref)));
    show('suggestions',profiles.length > 0);
    if (profiles.length === 1 && !$('dataset').value.trim()) {
      $('dataset').value = profiles[0];
      $('saved').textContent = 'Şəxsi dataset tapıldı. Ünvanı yoxlayıb “Saxla” seçin.';
    }
    if (profiles.includes($('dataset').value)) $('privateProfiles').value = $('dataset').value;
    $('quota').textContent = account.remaining_hours == null ? 'Hesab təsdiqləndi. GPU kvotasını Kaggle-da yoxlayın.' :
      'Qalan GPU vaxtı təxminən ' + account.remaining_hours.toFixed(1) + ' saatdır.';
    toast($('loginState').textContent + ' · ' + $('quota').textContent);
  } catch (e) {
    account = null;
    $('loginState').textContent = 'Kaggle hesabı təsdiqlənmədi';
    $('quota').textContent = e.message + ' Proqramı bağlayıb Kaggle_Baslat.cmd ilə açın.';
    toast($('quota').textContent);
  } finally {
    for (const id of ['checkAccount','gpuState','checkHome']) $(id).disabled = false;
    connections();
  }
}
$('checkAccount').onclick = checkAccount;
$('gpuState').onclick = $('checkHome').onclick = () => {
  if (!state.live?.connected) return checkAccount();
  $('liveMode').checked = true;
  $('permission').checked = false;
  selectBackend('kaggle');
  location.hash = '#studio';
};
$('profileSettings').onsubmit = e => {
  e.preventDefault();
  const val = $('dataset').value.trim(), ref = datasetFrom(val);
  if (val && !ref) {
    $('saved').textContent = 'Şəxsi dataset linkini və ya istifadəçi/profil adını yazın.';
    return $('dataset').focus();
  }
  setDataset(ref);
  $('saved').textContent = ref ? 'Ünvan saxlanıldı. Göndəriş zamanı məxfilik yoxlanacaq.' : 'Ünvan silindi.';
};
$('privateProfiles').onchange = () => {
  $('dataset').value = $('privateProfiles').value;
  $('saved').textContent = 'Seçimi təsdiqləmək üçün “Saxla” düyməsinə basın.';
};
$('dataset').oninput = () => { $('privateProfiles').value = ''; $('saved').textContent = ''; };
$('cloudDataset').oninput = () => { $('permission').checked = false; $('cloudOffset').value = '0'; };
$('cloudDataset').onchange = () => {
  const ref = datasetFrom($('cloudDataset').value);
  if (ref) setDataset(ref);
};
$('guide').onclick = () => $('intro').showModal();
$('goSetup').onclick = $('dismiss').onclick = () => $('intro').close();
function contrast(on) {
  document.body.classList.toggle('strong',on);
  $('contrast').setAttribute('aria-pressed', String(on));
}
contrast(saved('contrast') === '1');
$('contrast').onclick = () => {
  const on = !document.body.classList.contains('strong');
  contrast(on);
  save('contrast', on ? '1' : '0');
};
let liveBusy = false, editorTouched = false;
$('produce').addEventListener('input', () => { editorTouched = true; }, {once:true});
function cloudControls() {
  const live = liveMode(), connected = !!state.live?.connected;
  const batch = cloudMode() && !live;
  show('batchPanel',batch);
  show('notebookPanel',batch);
  $('cloudDataset').required = batch;
  show('livePanel',live);
  show('liveSetup',!connected);
  show('liveSession',connected);
  $('kaggleMode').classList.toggle('connected',connected);
  $('liveGpu').textContent = connected ? 'Qoşulub · ' + (state.live.gpu || 'Kaggle GPU') : '';
  $('liveUrl').disabled = !live || connected || liveBusy;
  if ($('liveUrl').disabled) $('liveUrl').value = '';
  $('liveConnect').disabled = $('liveUrl').disabled || !state.token;
  $('liveConnect').textContent = liveBusy && !connected ? 'Gözləyin…' : 'Qoşul';
  $('liveDisconnect').disabled = liveBusy || submitting || !!state.active;
}
for (const input of all('[name=kaggleMode]')) input.onchange = () => {
  $('permission').checked = false;
  show('liveError',false);
  controls();
};
window.addEventListener('pagehide', () => { $('liveUrl').value = ''; });
window.addEventListener('hashchange', () => { $('liveUrl').value = ''; });
async function changeSession(connect) {
  if (!liveMode() || liveBusy || !state.token) return;
  let body;
  if (connect) {
    if (!$('liveUrl').value.trim()) return $('liveUrl').focus();
    body = new FormData();
    body.append('url',$('liveUrl').value.trim());
  }
  liveBusy = true;
  $('permission').checked = false;
  show('liveError',false);
  controls();
  try {
    const result = await api('kaggle/live/' + (connect ? 'connect' : 'disconnect'),'POST',body);
    state.live = {connected:connect && !!result.connected, gpu:connect ? result.gpu : ''};
    const recovery = $('progresscard').querySelector('[data-resume]');
    if (state.live.connected && liveMode() && recovery && state.jobs.some(j => j.id === recovery.dataset.resume && j.engine === 'kaggle_live')) {
      toast('Qoşuldunuz. Dərsin kartında “Nəticəni yoxla” seçin.');
      recovery.focus();
    } else {
      toast(connect ? 'Kaggle sessiyasına qoşuldunuz.' : 'Bağlantı kəsildi. GPU sessiyasını Kaggle-da ayrıca dayandırın.');
    }
  } catch (err) {
    $('liveError').textContent = /https?:|[?=]/i.test(err.message) ? 'Bağlantı alınmadı. Sessiyanı Kaggle-da yoxlayın.' : err.message;
    show('liveError',true);
    if (!err.status || [403,409].includes(err.status)) await refresh();
  } finally {
    liveBusy = false;
    connections();
    controls();
  }
}
$('liveForm').onsubmit = event => {
  event.preventDefault();
  return changeSession(true);
};
$('liveDisconnect').onclick = () => changeSession(false);
function selectBackend(mode, fmt) {
  const cloud = mode === 'kaggle';
  const previous = $('produce').dataset.mode;
  if (previous !== mode) {
    if (previous === 'kaggle') cloudFormat = format();
    else if (previous) localFormat = format();
    $('produce').elements.backend.value = mode;
    $('produce').dataset.mode = mode;
    for (const el of all('#studio audio,#studio video')) el.pause();
    $('permission').checked = false;
    $('produce').elements.format.value = cloud ? cloudFormat : localFormat;
    save('mode',mode);
  }
  if (fmt) $('produce').elements.format.value = fmt;
  controls();
}
for (const input of all('[name=backend]')) input.onchange = () => selectBackend(input.value);
for (const input of all('[name=format]')) input.addEventListener('change', () => {
  if (cloudMode()) {
    $('permission').checked = false;
    if (format() === 'wav') $('cloudOffset').value = '0';
  }
});
function filterJobs() {
  const q = $('filter').value.trim().toLocaleLowerCase('az');
  let matches = 0;
  for (const job of state.jobs) {
    const match = [job.name,job.format,job.profile].join(' ').toLocaleLowerCase('az').includes(q);
    if ($('job-' + job.id)) show('job-' + job.id, match);
    if (match) matches++;
  }
  show('noMatch', !matches && !!state.jobs.length);
}
$('filter').oninput = filterJobs;
$('search').onclick = () => {
  location.hash = '#results';
  navigate();
  $('filter').focus();
};
function listRow(action, color, title, detail, end) {
  return '<button ' + action + '><span class="mini ' + color + '"><span class="illus"></span></span><span><b>' + esc(title) +
    '</b><small>' + esc(detail) + '</small></span><em>' + esc(end) + '</em>' + icon('next') + '</button>';
}
function dashboard() {
  show('runningBadge',!!state.active);
  const recent = state.jobs.slice(0,3);
  $('recentTitle').textContent = recent.length ? 'Son dərslər' : 'İlk dərsin';
  $('recentLink').href = recent.length ? '#results' : '#setup';
  $('recentLink').innerHTML = (recent.length ? 'Hamısı' : 'Quraşdırma') + icon('next');
  const statuses = {running:'Hazırlanır', stopped:'Dayanıb', error:'Xəta', done:'Hazırdır'};
  $('recent').innerHTML = recent.map(j => listRow('data-result="' + j.id + '"', j.format === 'mp4' ? 'blue' : 'gold',
    j.name,j.format.toUpperCase() + ' · ' + new Date(j.created).toLocaleString('az-AZ'),statuses[j.status])).join('') ||
    listRow('data-open="setup"','violet','Profili qoş','Şəxsi Kaggle datasetini seç','01') +
    listRow('data-mode="wav"','gold','Mətni səsləndir','Qısa bir cümlə ilə sına','02') +
    listRow('data-mode="mp4"','blue','Video hazırla','Avatar və dodaq sinxronu','03');
  connections();
}
function cloudInputs() {
  const body = new FormData();
  for (const [key,value] of Object.entries({text:$('script').value, speed:$('speed').value,
    format:format(), lip_offset_ms:format() === 'mp4' ? $('cloudOffset').value : 0})) body.append(key,value);
  return body;
}
$('exportNotebook').onclick = async () => {
  const button = $('exportNotebook');
  if (!cloudMode() || button.disabled) return;
  if (!$('script').value.trim()) {
    $('script').focus();
    return toast('Dərs mətnini daxil edin.');
  }
  if (!state.token) return toast('DərsStudio ilə bağlantını yoxlayın.');
  button.disabled = true;
  try {
    const r = await fetch('/api/kaggle/notebook', {
      method:'POST', headers:{'X-Ders-Token':state.token}, body:cloudInputs()
    });
    if (!r.ok) {
      const error = await r.json().catch(() => null);
      return toast(error?.detail || 'Notebook hazırlamaq alınmadı.');
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(await r.blob());
    link.download = 'DersStudio_Interactive.ipynb';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),60000);
    $('notebookGuide').open = true;
    toast('Notebook hazırdır. Kaggle-da eyni dərsi iki dəfə başlatmayın.');
  } catch {
    toast('Notebook endirilmədi. DərsStudio ilə bağlantını yoxlayın.');
  } finally { button.disabled = false; }
};
async function submitCloud() {
  const live = liveMode(), dataset = live ? '' : datasetFrom($('cloudDataset').value);
  if (live && !state.live?.connected) return toast('Əvvəlcə Kaggle sessiyasına qoşulun.');
  if (!live && !dataset) {
    $('cloudDataset').focus();
    return toast('Şəxsi Kaggle datasetinin linkini daxil edin.');
  }
  if (!$('script').value.trim()) return toast('Dərs mətnini daxil edin.');
  const body = cloudInputs();
  body.append('name',$('lesson').value);
  if (!live) body.append('dataset',dataset);
  body.append('consent',$('permission').checked);
  submitting = true;
  controls();
  try {
    const job = await api(live ? 'kaggle/live/jobs' : 'kaggle/jobs','POST',body);
    state.active = activeView = job.id;
    if (live) $('permission').checked = false;
    else setDataset(dataset,false);
    if (await refresh()) $('progresscard').scrollIntoView({behavior:'smooth',block:'center'});
  } catch (err) {
    toast(err.message);
    if (live || !err.status || [403,409].includes(err.status)) await refresh();
  } finally { submitting = false; controls(); }
}
async function packProfile(button) {
  if (!confirm('Profilin səsi, mətni və varsa videosu ZIP kimi endirilsin? Paketi yalnız şəxsi hesabınızda Private saxlayın.')) return;
  button.disabled = true;
  button.textContent = 'Hazırlanır…';
  try {
    const r = await fetch('/api/profiles/' + button.dataset.pack + '/pack',{method:'POST',headers:{'X-Ders-Token':state.token}});
    if (!r.ok) throw new Error((await r.json()).detail || 'Paket hazırlanmadı.');
    const link = document.createElement('a');
    link.href = URL.createObjectURL(await r.blob());
    link.download = 'DersStudio_Profil.zip';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),60000);
  } catch (err) { toast(err.message); }
  finally { button.disabled = false; button.textContent = 'Profil ZIP'; }
}
document.addEventListener('click', async e => {
  const button = e.target.closest('button');
  if (!button) return;
  const {mode,open,result,pack,resume} = button.dataset;
  if (mode) {
    selectBackend(mode === 'local' ? 'local' : 'kaggle', mode === 'local' ? '' : mode);
    location.hash = '#studio';
    navigate();
    if (mode !== 'local') $('script').focus({preventScroll:true});
  }
  if (open) location.hash = '#' + open;
  if (result) {
    $('filter').value = '';
    filterJobs();
    location.hash = '#results';
    navigate();
    setTimeout(() => $('job-' + result)?.scrollIntoView({block:'center'}),80);
  }
  if (pack) return packProfile(button);
  if (resume) {
    const live = state.jobs.find(j => j.id === resume)?.engine === 'kaggle_live';
    if (live && !state.live?.connected) {
      if (state.active || liveBusy) return toast('Əvvəlcə cari əməliyyatın bitməsini gözləyin.');
      $('liveMode').checked = true;
      $('permission').checked = false;
      selectBackend('kaggle');
      activeView = resume;
      renderJobs();
      filterJobs();
      toast('Eyni Kaggle sessiyasının cari VSCode Compatible URL ünvanını yapışdırıb “Qoşul” seçin.');
      if (location.hash === '#studio') return $('liveUrl').focus();
      window.addEventListener('hashchange', () => $('liveUrl').focus(), {once:true});
      location.hash = '#studio';
      return;
    }
    button.disabled = true;
    try {
      await api('kaggle/jobs/' + resume + '/resume','POST');
      if (live) activeView = resume;
      await refresh();
    } catch (err) {
      toast(err.message);
      if (live) await refresh();
    }
    finally { button.disabled = false; }
  }
});
setDataset(datasetFrom(saved('dataset')));
if (new URLSearchParams(location.search).get('local') === 'mp4') selectBackend('local','mp4');
else selectBackend(saved('mode') === 'local' ? 'local' : 'kaggle');
stats();
refresh();
