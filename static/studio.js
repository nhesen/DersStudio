'use strict';
const $ = id => document.getElementById(id);
const all = s => [...document.querySelectorAll(s)];
const show = (id,on) => { $(id).hidden = !on; };
const esc = v => String(v ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const paths = {
  edit:'M15 5l4 4M4 20l5-1L21 7a2 2 0 0 0 0-3l-1-1a2 2 0 0 0-3 0L5 15z',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1',
  folder:'M2 7a3 3 0 0 1 3-3h5l3 3h6a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3z',
  settings:'M9 3h6l.5 3 2.5 1.5 3-.4 2 5-2.7 2v3l-3.8 3.5-3-1.3-3.5.2-2 1.3-4.5-3.5.7-3.2L1 12l2-5 3 .5L8.5 6z M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  shield:'M12 2L3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6',
  plus:'M12 5v14M5 12h14', x:'M6 6l12 12M6 18L18 6',
  mic:'M9 5a3 3 0 1 1 6 0v6a3 3 0 1 1-6 0zM5 10v1a7 7 0 1 0 14 0v-1M12 18v4',
  import:'M12 16V3m-5 5 5-5 5 5M4 14v6h16v-6',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  sliders:'M3 7h9m4 0h5M3 17h4m4 0h10M16 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M11 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  video:'M3 6h13v12H3zM16 10l6-3v10l-6-3',
  audio:'M3 10v4M8 5v14m5-17v20m5-14v8m4-6v4',
  play:'M8 5l11 7-11 7z', pause:'M8 5v14M16 5v14',
  spark:'M10 4Q9 12 2 13q7 1 8 9 1-8 8-9-7-1-8-9zM19 2v6m-3-3h6'
};
const svg = name => '<svg aria-hidden="true" viewBox="0 0 24 24" fill="' +
  (name === 'play' ? 'currentColor' : 'none') + '" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="' + paths[name] + '"/></svg>';
const icon = name => '<i>' + svg(name) + '</i>';
all('[data-i]').forEach(el => { el.innerHTML = svg(el.dataset.i); });
$('wave').innerHTML = Array.from({length:39}, (_,i) => {
  const h = 2 + (4 + 11*Math.sin(.65*i)**2 + 10*Math.cos(1.48*i)**2)*Math.sin(Math.PI*i/42);
  return '<path stroke="#71bb9d" stroke-linecap="round" stroke-width="2.3" d="M' +
    (149 + 3.55*i) + ' ' + (34-h) + 'v' + 2*h + '"/>';
}).join('');

let state = {profiles:[], jobs:[], tools:{}}, notification, poll, activeView;
const profile = () => state.profiles.find(p => p.id === $('profile').value);
const format = () => $('produce').elements.format.value;
const asset = (p, key) => '/api/profiles/' + p.id + '/' + key;
function clock(seconds) {
  const n = Math.round(seconds);
  return Math.floor(n/60) + ':' + String(n%60).padStart(2,'0');
}
function toast(message) {
  clearTimeout(notification);
  $('toast').textContent = message;
  show('toast', true);
  notification = setTimeout(() => show('toast', false), 6000);
}
async function api(path, method='GET', body) {
  const headers = method === 'GET' ? {} : {'X-Ders-Token':state.token};
  const r = await fetch('/api/' + path, {method, headers, body});
  const result = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(result.detail || 'Sorğu alınmadı. Səhifəni yeniləyin.');
  return result;
}
function navigate() {
  const page = ['profiles','results','setup'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'studio';
  all('main .page').forEach(el => { el.hidden = el.id !== page; });
  all('nav a').forEach(el => el.classList.toggle('current', el.hash === '#' + page));
  all('main audio, main video').forEach(el => { if (el.closest('.page').hidden) el.pause(); });
  window.scrollTo(0,0);
}
window.addEventListener('hashchange', navigate);
navigate();
function stats() {
  const words = $('script').value.trim().match(/\S+/g)?.length || 0;
  $('words').textContent = words + ' söz';
  $('pace').textContent = Number($('speed').value).toFixed(2) + '×';
  $('timing').textContent = '~ ' + clock(words / (130 * $('speed').value) * 60);
}
$('speed').oninput = $('script').oninput = stats;
function setText(text) {
  if (text.length > 30000) return toast('Mətn 30 000 simvoldan çoxdur. Dərsi hissələrə bölün.');
  if ($('script').value.trim() && !confirm('Cari dərs mətni əvəz edilsin?')) return;
  $('script').value = text;
  stats();
}
$('sample').onclick = () => setText('Salam, uşaqlar! Bu gün işığın necə yayıldığını öyrənəcəyik.\n\nƏlinizi lampanın qarşısına tutun. Divarda nə görürsünüz? Əliniz işığın yolunu kəsir və divarda kölgə yaranır.');
$('import').onchange = async e => {
  const file = e.target.files[0];
  if (file && file.size < 150000) setText(await file.text());
  else if (file) toast('Kiçik mətn faylı seçin.');
  e.target.value = '';
};

function preview(id, source) {
  const el = $(id);
  if (el.src.startsWith('blob:')) URL.revokeObjectURL(el.src);
  el.pause();
  if (source) el.src = typeof source === 'string' ? source : URL.createObjectURL(source);
  else { el.removeAttribute('src'); el.load(); }
  show(id, !!source);
}
function previewClip() {
  const p = profile(), file = $('clip').files[0];
  $('profileclip').textContent = file ? 'Seçdiyiniz video istifadə ediləcək.' :
    p?.video ? 'Profildəki video seçilib. İstəsəniz, bu dərs üçün dəyişin.' : 'Bir nəfərin üzü aydın görünən video seçin.';
  preview('previewclip', file || (p?.video && asset(p, 'video')));
}
$('clip').onchange = previewClip;
$('recording').onchange = () => preview('track', $('recording').files[0]);
function playButton() {
  const enabled = !!profile()?.reference;
  const paused = $('refAudio').paused;
  $('listen').innerHTML = icon(!enabled ? 'plus' : paused ? 'play' : 'pause');
  $('listen').setAttribute('aria-label', !enabled ? 'Yeni profil' : paused ? 'Səs nümunəsini dinlə' : 'Səsi saxla');
}
$('refAudio').onplay = $('refAudio').onpause = playButton;
$('listen').onclick = async () => {
  if (!profile()?.reference) return newProfile();
  const player = $('refAudio');
  if (player.paused) await player.play().catch(() => toast('Səs nümunəsi açılmadı.'));
  else player.pause();
};
function selectedProfile() {
  const p = profile();
  $('refAudio').pause();
  if (p?.reference) $('refAudio').src = asset(p,'reference');
  else $('refAudio').removeAttribute('src');
  $('refstate').textContent = p?.reference ? 'Nümunə · ' + clock(p.duration) : 'Səs əlavə et';
  $('portraitHint').textContent = p?.portrait ? 'Profildəki portret hazırdır. İstəsəniz, bu dərs üçün dəyişin.' : 'Aydın, öndən çəkilmiş portret seçin.';
  playButton();
  previewClip();
}
$('profile').onchange = selectedProfile;

async function loadVoices() {
  $('vs').replaceChildren(new Option('Axtarılır…',''));
  try {
    const people = await api('voices');
    $('vs').replaceChildren(...people.map(p => new Option(p.name,p.id)));
    if (!people.length) $('vs').add(new Option('VoiceStudio-da profil yaradın',''));
  } catch (e) {
    $('vs').replaceChildren(new Option('VoiceStudio-nu açıb yeniləyin',''));
    toast(e.message);
  }
}
$('loadvoices').onclick = loadVoices;
let lastMode = '';
function controls() {
  const mode = $('engine').value, original = mode === 'original', upload = mode === 'upload';
  if (original) $('produce').elements.format.value = 'mp4';
  const movie = format() === 'mp4';
  if (original || lastMode === 'original') {
    $('swap').checked = original;
    $('lips').checked = !original && !!state.tools.face;
  }
  lastMode = mode;
  all('[name=format]').forEach(el => { el.disabled = original && el.value !== 'mp4'; });
  $('swap').disabled = $('lips').disabled = original;
  show('motion',movie);
  show('writing',!original && !upload);
  show('speedbox',!original && !upload);
  show('originalHint',original);
  show('audioinput',upload);
  show('externalVoices',mode === 'voicestudio');
  show('swapInput',$('swap').checked);
  $('script').required = !original && !upload;
  $('recording').required = upload;
  $('vs').required = mode === 'voicestudio';
  $('generate').querySelector('span').textContent = movie ? 'Video hazırla' : upload ? 'Səsi hazırla' : 'Səsləndir';
  const notes = [];
  if (!state.tools.ffmpeg) notes.push('FFmpeg tələb olunur.');
  if (['localdoc','omnivoice'].includes(mode) && !state.tools.voice)
    notes.push('Səs modulunu quraşdırın və ya hazır səs faylı seçin.');
  if (movie && ($('swap').checked || $('lips').checked) && !state.tools.face)
    notes.push('Üz və dodaq emalı üçün FaceFusion lazımdır.');
  const link = notes.length ? ' <a href="#setup">Quraşdırma</a>' : '';
  if (movie && !$('lips').checked && !original)
    notes.push('Dodaq sinxronu bağlıdır. Video yeni səslə birləşdiriləcək.');
  $('help').innerHTML = notes.join(' ') + link;
}
$('engine').onchange = () => {
  controls();
  if ($('engine').value === 'voicestudio') loadVoices();
};
all('[name=format], #swap, #lips').forEach(el => { el.onchange = controls; });

// Capture directly to a browser File.
let recorder, ticker, captureKey = 0;
function resetCapture() {
  clearInterval(ticker);
  $('pplayer').srcObject = null;
  $('pplayer').muted = false;
  $('film').innerHTML = icon('video') + 'Video çək';
  $('record').innerHTML = icon('mic') + 'Səs yaz';
  $('store').disabled = $('film').disabled = $('record').disabled = false;
  recorder = null;
}
function referenceChanged() {
  $('reference').disabled = $('extract').checked;
  $('record').disabled = $('extract').checked || !!recorder;
  $('transcript').required = $('extract').checked || !!$('reference').files[0];
  preview('refplayer', !$('extract').checked && $('reference').files[0]);
}
$('extract').onchange = $('reference').onchange = referenceChanged;
$('pvideo').onchange = () => preview('pplayer',$('pvideo').files[0]);
$('readthis').onclick = () => {
  $('transcript').value = 'Salam, əziz şagirdlər! Bu gün birlikdə yeni bir mövzu öyrənəcəyik. Əvvəlcə sadə bir nümunəyə baxaq, sonra isə suallara cavab verək.';
};
function newProfile() {
  $('newprofile').reset();
  $('problem').textContent = '';
  $('dialog').showModal();
  referenceChanged();
}
$('close').onclick = () => $('dialog').close();
$('dialog').onclose = () => {
  captureKey++;
  if (recorder && recorder.state !== 'inactive') recorder.stop();
  if (recorder) recorder.stream.getTracks().forEach(t => t.stop());
  resetCapture();
  preview('refplayer',null);
  preview('pplayer',null);
  $('newprofile').reset();
};
async function capture(video) {
  if (recorder) {
    if (recorder.state !== 'inactive') recorder.stop();
    return;
  }
  const key = ++captureKey, trigger = video ? $('film') : $('record');
  $('problem').textContent = '';
  $('store').disabled = $('record').disabled = $('film').disabled = true;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio:true,video: video && {width:{ideal:1280},height:{ideal:720}}});
    if (key !== captureKey) return stream.getTracks().forEach(t => t.stop());
    const r = recorder = new MediaRecorder(stream);
    const parts = [];
    r.ondataavailable = event => { if (event.data.size) parts.push(event.data); };
    r.onstop = () => {
      stream.getTracks().forEach(t => t.stop());
      if (key !== captureKey) return;
      resetCapture();
      const type = parts[0]?.type || r.mimeType;
      const ext = type.includes('mp4') ? (video ? '.mp4' : '.m4a') : type.includes('ogg') ? '.ogg' : '.webm';
      const file = new File(parts, 'ders' + ext, {type});
      const transfer = new DataTransfer();
      transfer.items.add(file);
      const input = video ? $('pvideo') : $('reference');
      input.files = transfer.files;
      input.onchange();
      referenceChanged();
    };
    if (video) {
      preview('pplayer',null);
      $('pplayer').srcObject = stream;
      $('pplayer').muted = true;
      show('pplayer',true);
      await $('pplayer').play();
    }
    if (key !== captureKey) return;
    r.start();
    trigger.disabled = false;
    const started = Date.now();
    const tick = () => {
      const elapsed = (Date.now()-started)/1000;
      trigger.textContent = 'Dayandır · ' + clock(elapsed);
      if (elapsed >= (video ? 90 : 10) && r.state === 'recording') r.stop();
    };
    tick();
    ticker = setInterval(tick,250);
  } catch {
    stream?.getTracks().forEach(t => t.stop());
    if (key !== captureKey) return;
    resetCapture();
    $('problem').textContent = 'Mikrofon və ya kamera açılmadı. Brauzer icazələrini yoxlayın və ya hazır fayl seçin.';
  }
}
$('record').onclick = () => capture(false);
$('film').onclick = () => capture(true);
function attach(data,key,id) {
  const file = $(id).files[0];
  if (file) data.append(key,file);
}
$('newprofile').onsubmit = async e => {
  e.preventDefault();
  const form = new FormData();
  form.append('name',$('pname').value);
  form.append('consent',$('agreement').checked);
  form.append('transcript',$('transcript').value);
  form.append('clip_audio',$('extract').checked);
  if (!$('extract').checked) attach(form,'reference','reference');
  attach(form,'video','pvideo');
  attach(form,'portrait','pportrait');
  $('store').disabled = true;
  $('problem').textContent = '';
  try {
    const saved = await api('profiles','POST',form);
    $('dialog').close();
    await refresh(saved.id);
    toast('Profil saxlanıldı.');
  } catch (err) { $('problem').textContent = err.message; }
  finally { $('store').disabled = false; }
};

function profileCard(p) {
  const features = [p.reference && clock(p.duration) + ' səs', p.video && 'Video', p.portrait && 'Portret'].filter(Boolean);
  return '<article><div><h3>' + esc(p.name) + '</h3><p>' + features.join(' · ') + '</p></div>' +
    (p.reference ? '<audio controls preload="none" src="' + asset(p,'reference') + '"></audio>' : '') +
    (p.video ? '<details><summary>Videoya bax</summary><video controls playsinline preload="none" src="' + asset(p,'video') + '"></video></details>' : '') +
    '<div class="row actions"><button class="link danger" data-remove="profiles/' + p.id +
    '">Profili sil</button><button class="btn" data-choose="' + p.id + '">İstifadə et</button></div></article>';
}
function jobCard(j) {
  const running = j.status === 'running', ready = j.status === 'done';
  const url = '/api/jobs/' + j.id + '/file', tag = j.format === 'mp4' ? 'video' : 'audio';
  let output = '';
  if (running) output = '<progress max="100" value="' + j.progress + '"></progress><button type="button" class="link danger" data-stop="' + j.id + '">Dayandır</button>';
  if (ready) {
    output = '<' + tag + ' preload="metadata" playsinline controls src="' + url + '"></' + tag + '>' +
      '<div class="row actions"><p>' + clock(j.duration) + ' · ' + (j.size/1048576).toFixed(2) + ' MB</p>' +
      '<a download href="' + url + '?download=true" class="btn primary">' + icon('download') + j.format.toUpperCase() + ' endir</a></div>';
    if (j.lip_sync || j.swap) output += '<p>Üz aşkarlanmasa, bəzi kadrlar dəyişməyə bilər. Paylaşmazdan əvvəl videonu yoxlayın.</p>';
  }
  return '<div class="row"><h3>' + esc(j.name) + '</h3><span class="tag">' +
    (running ? j.progress + '%' : j.format.toUpperCase()) + '</span></div><div><p>' +
    (j.profile ? esc(j.profile) + ' · ' : '') + new Date(j.created).toLocaleString('az-AZ') + '</p><p class="' +
    (j.status === 'error' ? 'bad' : '') + '">' + esc(j.message) + '</p></div>' + output;
}
function renderJobs() {
  $('count').textContent = state.jobs.length || '';
  $('jobList').innerHTML = state.jobs.map(j => '<article class="job" id="job-' + j.id + '">' + jobCard(j) +
    (j.status === 'running' ? '' : '<button class="link danger" data-remove="jobs/' + j.id + '">Nəticəni sil</button>') + '</article>').join('') ||
    '<article class="empty">' + icon('folder') + '<h3>Hələ dərs yoxdur</h3><p>Hazırladığınız səs və videolar burada görünəcək.</p><a class="btn" href="#studio">Studiyaya keç</a></article>';
  const current = state.jobs.find(j => j.id === activeView);
  $('progresscard').className = 'job';
  $('progresscard').innerHTML = current ? jobCard(current) : '';
  show('progresscard',!!current);
}
async function watch(id) {
  clearTimeout(poll);
  if (activeView !== id) return;
  try {
    const j = await api('jobs/' + id);
    if (activeView !== id) return;
    if (j.status !== 'running') {
      await refresh();
      toast(j.status === 'done' ? 'Dərs hazırdır.' : j.message);
      return;
    }
    $('progresscard').innerHTML = jobCard(j);
    show('progresscard',true);
    if ($('job-' + id)) $('job-' + id).innerHTML = jobCard(j);
  } catch (err) { toast(err.message); }
  poll = setTimeout(() => watch(id),1500);
}
async function refresh(preferred) {
  const first = !state.token;
  const selected = preferred ?? $('profile').value;
  state = await api('state');
  const choices = state.profiles.map(p => new Option(p.name,p.id));
  $('profile').replaceChildren(new Option(choices.length ? 'Profilsiz' : 'Profil seçilməyib',''),...choices);
  $('profile').value = state.profiles.some(p => p.id === selected) ? selected :
    (selected || first) ? choices[0]?.value || '' : '';
  if (first) $('lips').checked = state.tools.face;
  selectedProfile();
  controls();
  $('profileList').innerHTML = state.profiles.map(profileCard).join('') ||
    '<article class="empty">' + icon('user') + '<h3>İlk profilinizi yaradın</h3><p>Səsinizi və videonuzu bir dəfə yazın. Hər yeni dərsdə eyni profili seçə bilərsiniz.</p><button data-new class="btn">Yeni profil</button></article>';
  const names = {ffmpeg:'FFmpeg · Montaj', voice:'OmniVoice · Səsləndirmə', face:'FaceFusion · Üz və dodaq'};
  $('tools').innerHTML = Object.entries(names).map(([key,label]) => '<div class="row">' + label +
    (state.tools[key] ? '<span class="tag">Quraşdırılıb' : '<span class="tag bad">Tapılmadı') + '</span></div>').join('');
  if (state.active) activeView = state.active;
  renderJobs();
  $('generate').disabled = !!state.active;
  clearTimeout(poll);
  if (state.active) poll = setTimeout(() => watch(state.active), 500);
}
$('refresh').onclick = () => refresh().then(() => toast('Yoxlama bitdi.')).catch(e => toast(e.message));
document.addEventListener('click', async event => {
  const btn = event.target.closest('button');
  if (!btn) return;
  const {choose,remove,stop} = btn.dataset;
  if (btn.hasAttribute('data-new')) return newProfile();
  if (choose) {
    $('profile').value = choose;
    selectedProfile();
    location.hash = '#studio';
  }
  try {
    if (remove && confirm(remove.startsWith('profiles/') ?
      'Profil və ona aid nümunələr silinsin? Hazır dərslər ayrıca saxlanır.' : 'Nəticə kompüterdən silinsin?')) {
      await api(remove,'DELETE');
      await refresh();
    }
    if (stop) {
      await api('jobs/' + stop + '/cancel','POST');
      toast('Emal dayandırılır.');
    }
  } catch (err) { toast(err.message); }
});
$('produce').onsubmit = async event => {
  event.preventDefault();
  const engine = $('engine').value, movie = format() === 'mp4';
  if (['localdoc','omnivoice'].includes(engine) && !profile()?.reference) return newProfile();
  const data = new FormData();
  const params = {name:$('lesson').value, engine, format:format(), profile:$('profile').value,
    text:['upload','original'].includes(engine) ? '' : $('script').value, speed:$('speed').value,
    vs_id:$('vs').value, consent:$('permission').checked, lip_sync:movie && $('lips').checked,
    swap:movie && $('swap').checked};
  for (const [key,value] of Object.entries(params)) data.append(key,value);
  if (engine === 'upload') attach(data,'recording','recording');
  if (movie) {
    for (const key of ['clip','background']) attach(data,key,key);
    if (params.swap) attach(data,'portrait','portrait');
  }
  $('generate').disabled = true;
  try {
    const job = await api('jobs','POST',data);
    activeView = job.id;
    await refresh();
    $('progresscard').scrollIntoView({behavior:'smooth',block:'center'});
  } catch (err) {
    $('generate').disabled = false;
    toast(err.message);
  }
};
stats();
refresh().catch(e => toast(e.message));
