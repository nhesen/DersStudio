'use strict';
const $ = id => document.getElementById(id);
const all = s => [...document.querySelectorAll(s)];
const show = (id,on) => { $(id).hidden = !on; };
const esc = v => String(v ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const paths = {
  home:'M3 10l9-8 9 8v11h-6v-7H9v7H3z',
  tiles:'M3 5q0-2 2-2h3q2 0 2 2v3q0 2-2 2H5q-2 0-2-2zM14 5q0-2 2-2h3q2 0 2 2v3q0 2-2 2h-3q-2 0-2-2zM3 16q0-2 2-2h3q2 0 2 2v3q0 2-2 2H5q-2 0-2-2zM14 16q0-2 2-2h3q2 0 2 2v3q0 2-2 2h-3q-2 0-2-2z',
  history:'M3 4v6h6M3 10a9 9 0 1 1 1 7M12 7v5l3 2',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0M16 16l5 5',
  eye:'M1 12q11-16 22 0-11 16-22 0ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  bell:'M4 14Q5 13 5 10a7 7 0 0 1 14 0q0 3 1 4 3 4-1 4H5q-4 0-1-4M10 21q2 2 4 0',
  cloud:'M7 19a5 5 0 1 1 0-10 7 7 0 0 1 13 2q6 7-2 8H7Z',
  monitor:'M4 3h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V5q0-2 2-2M12 16v5m-5 0h10',
  next:'M9 5l7 7-7 7',more:'M4 12h.6M11.7 12h.6M19.4 12h.6',
  refresh:'M21 11a9 9 0 1 0-3 8M21 4v7h-7',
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
  return '<path stroke="#71a9ff" stroke-linecap="round" stroke-width="2.3" d="M' +
    (149 + 3.55*i) + ' ' + (34-h) + 'v' + 2*h + '"/>';
}).join('');

let state = {profiles:[], jobs:[], tools:{}}, notification, poll, activeView;
let profileId, submitting = false, stateVersion = 0;
const profile = () => state.profiles.find(p => p.id === $('profile').value);
const cloudMode = () => $('produce').elements.backend.value === 'kaggle';
const liveMode = () => cloudMode() && $('liveMode').checked;
const format = () => $('produce').elements.format.value;
const lipSyncEnabled = () => format() === 'mp4' && $('engine').value !== 'original' && $('lips').checked;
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
  const r = await fetch('/api/' + path, {method, headers, body}).catch(() => {
    throw new Error('DərsStudio ilə əlaqə kəsildi. Proqramın açıq olduğunu yoxlayın.');
  });
  const result = await r.json().catch(() => null);
  if (!r.ok || !result) throw Object.assign(new Error(result?.detail || 'Sorğu alınmadı. Səhifəni yeniləyin.'), {status:r.status});
  return result;
}
function navigate() {
  const page = ['studio','profiles','results','setup'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'home';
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
$('sample').onclick = () => setText(cloudMode() ? 'Salam, əziz tələbələr!' : 'Salam, uşaqlar! Bu gün işığın necə yayıldığını öyrənəcəyik.\n\nƏlinizi lampanın qarşısına tutun. Divarda nə görürsünüz? Əliniz işığın yolunu kəsir və divarda kölgə yaranır.');
$('openText').onclick = () => $('import').click();
$('import').onchange = async e => {
  const file = e.target.files[0];
  try {
    if (file && file.size < 150000) setText(await file.text());
    else if (file) toast('Kiçik mətn faylı seçin.');
  } catch { toast('Mətn faylı açılmadı. Yenidən seçin.'); }
  finally { e.target.value = ''; }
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
  $('lipOffset').value = '0';
  const p = profile(), file = $('clip').files[0];
  $('profileclip').textContent = file ? 'Seçdiyiniz video istifadə ediləcək.' :
    p?.video ? 'Profildəki video seçilib. İstəsəniz, bu dərs üçün dəyişin.' : 'Bir nəfərin üzü aydın görünən video seçin.';
  preview('previewclip', file || (p?.video && asset(p, 'video')));
}
function portraitHint() {
  $('portraitHint').textContent = $('portrait').files.length ? 'Bu dərsdə seçdiyiniz portret istifadə ediləcək.' :
    profile()?.portrait ? 'Profildəki portret seçilib. İstəsəniz, bu dərs üçün dəyişin.' : 'Aydın, öndən çəkilmiş portret seçin.';
}
let savedAudio = '';
const reusable = j => j.status === 'done' && ['wav','mp3'].includes(j.format);
function setRecording(job) {
  $('lipOffset').value = '0';
  savedAudio = job?.id || '';
  $('savedAudio').textContent = job ? 'Arxivdən seçildi · ' + job.name + ' · ' + clock(job.duration) : '';
  show('savedAudio',!!job);
  $('recordingLabel').textContent = job ? 'Başqa səs faylı ilə əvəz et' : 'Hazır səsləndirmə';
  $('permission').checked = false;
  preview('track',job ? '/api/jobs/' + job.id + '/file' : $('recording').files[0]);
  fileButtons();
}
function fileButtons() {
  all('[data-clear]').forEach(btn => {
    const input = $(btn.dataset.clear);
    btn.hidden = input.disabled || (!input.files.length && !(input.id === 'recording' && savedAudio));
  });
}
all('[data-clear]').forEach(btn => {
  const input = $(btn.dataset.clear);
  input.addEventListener('change',fileButtons);
  btn.onclick = () => {
    input.value = '';
    input.dispatchEvent(new Event('change'));
    input.focus();
  };
});
all('#produce input[type=file]:not(#import), #engine, #vs').forEach(el => {
  el.addEventListener('change', () => { $('permission').checked = false; });
});
$('portrait').onchange = portraitHint;
$('clip').onchange = previewClip;
$('recording').onchange = () => { setRecording(); controls(); };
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
function selectedProfile(audioJob) {
  const p = profile();
  if (!audioJob && profileId === $('profile').value) return;
  if (profileId !== undefined) {
    if (!audioJob && (savedAudio || ['clip','portrait','recording'].some(id => $(id).files.length) || $('vs').value))
      toast('Profil dəyişdi. Əvvəlki müəllim üçün seçdiyiniz səs, video və portret bu dərsdən çıxarıldı.');
    $('clip').value = $('portrait').value = '';
    $('vs').value = '';
    $('recording').value = '';
    setRecording(audioJob);
  }
  profileId = $('profile').value;
  $('refAudio').pause();
  if (p?.reference) $('refAudio').src = asset(p,'reference');
  else $('refAudio').removeAttribute('src');
  $('refstate').textContent = p?.reference ? 'Nümunə · ' + clock(p.duration) : 'Yeni profil';
  fileButtons();
  portraitHint();
  playButton();
  previewClip();
  controls();
}
$('profile').onchange = () => selectedProfile();

async function loadVoices() {
  if ($('loadvoices').disabled) return;
  $('loadvoices').disabled = true;
  const selected = $('vs').value, owner = profileId;
  $('vs').replaceChildren(new Option('Axtarılır…',''));
  try {
    const people = await api('voices');
    $('vs').replaceChildren(new Option(people.length ? 'Səs seçin' : 'VoiceStudio-da profil yaradın',''),
      ...people.map(p => new Option(p.name,p.id)));
    if (owner === profileId && people.some(p => p.id === selected)) $('vs').value = selected;
  } catch (e) {
    $('vs').replaceChildren(new Option('VoiceStudio-nu açıb yeniləyin',''));
    toast(e.message);
  } finally { $('loadvoices').disabled = false; }
}
$('loadvoices').onclick = loadVoices;
let beforeOriginal;
function controls() {
  const cloud = cloudMode();
  show('gpuPanel',cloud);
  show('localPanel',!cloud);
  show('cloudSync',cloud && format() === 'mp4');
  cloudControls();
  $('permissionText').textContent = cloud ? 'Mətnin şəxsi Kaggle hesabına göndərilməsinə, səs və görüntüdən istifadəyə icazəm var.' :
    'Bu materiallardan istifadə üçün icazəm var.';
  document.querySelector('[name=format][value=mp3]').parentElement.hidden = cloud;
  if (cloud) {
    for (const el of all('[name=format]')) el.disabled = el.value === 'mp3';
    for (const id of ['motion','lipTiming','originalHint','audioinput','externalVoices','swapInput']) show(id,false);
    for (const id of ['recording','vs']) $(id).required = false;
    $('script').required = true;
    show('writing',true);
    show('speedbox',true);
    $('help').textContent = liveMode() ? 'İlk dərsdə modellər yüklənir. Növbəti dərslər üçün sessiyanı açıq saxlayın.' : format() === 'mp4' ?
      'Şəxsi Kaggle tapşırığı səsi yaradır və dodaqları videoya uyğunlaşdırır.' :
      'Şəxsi Kaggle tapşırığı yalnız səsi hazırlayır.';
    $('generate').disabled = !state.token || submitting || !!state.active || (liveMode() && (!state.live?.connected || liveBusy));
    $('generate').querySelector('span').textContent = submitting ? 'Göndərilir…' : state.active ?
      'Dərs hazırlanır…' : liveMode() ? (format() === 'mp4' ? 'Sessiyada video hazırla' : 'Sessiyada səsləndir') :
      format() === 'mp4' ? 'Kaggle-da video hazırla' : 'Kaggle-da səsləndir';
    return;
  }
  const mode = $('engine').value, original = mode === 'original', upload = mode === 'upload';
  if (original && !beforeOriginal) {
    beforeOriginal = {format:format(), swap:$('swap').checked, lips:$('lips').checked};
    $('produce').elements.format.value = 'mp4';
    $('swap').checked = true;
    $('lips').checked = false;
  } else if (!original && beforeOriginal) {
    $('produce').elements.format.value = beforeOriginal.format;
    $('swap').checked = beforeOriginal.swap;
    $('lips').checked = beforeOriginal.lips;
    beforeOriginal = null;
  }
  const movie = format() === 'mp4';
  if (savedAudio && (!upload || !movie || !state.jobs.some(j => j.id === savedAudio && reusable(j)))) setRecording();
  if (!movie) $('previewclip').pause();
  if (!upload) $('track').pause();
  all('[name=format]').forEach(el => { el.disabled = original && el.value !== 'mp4'; });
  $('swap').disabled = $('lips').disabled = original;
  show('motion',movie);
  const sync = lipSyncEnabled();
  show('lipTiming',sync);
  $('lipOffset').disabled = !sync;
  if (!sync) $('lipOffset').value = '0';
  show('writing',!original && !upload);
  show('speedbox',!original && !upload);
  show('originalHint',original);
  show('audioinput',upload);
  show('externalVoices',mode === 'voicestudio');
  show('swapInput',$('swap').checked);
  $('script').required = !original && !upload;
  $('recording').required = upload && !savedAudio;
  $('vs').required = mode === 'voicestudio';
  $('generate').disabled = !state.token || submitting || !!state.active;
  $('generate').querySelector('span').textContent = submitting ? 'Göndərilir…' : state.active ? 'Dərs hazırlanır…' :
    movie ? 'Video hazırla' : upload ? 'Səsi hazırla' : 'Səsləndir';
  const notes = [];
  if (!state.tools.ffmpeg) notes.push('FFmpeg tələb olunur.');
  if (['localdoc','omnivoice'].includes(mode) && !state.tools.voice)
    notes.push('Səs modulunu quraşdırın və ya “Səs mənbəyi” bölməsindən “Hazır səs faylı” seçin.');
  if (mode === 'localdoc' && state.localdoc_incomplete)
    notes.push('LocalDoc yarımçıq yüklənib. Quraşdırmanı təkrar başladın.');
  if (movie && ($('swap').checked || $('lips').checked) && !state.tools.face)
    notes.push('Üz və dodaq emalı üçün FaceFusion lazımdır.');
  const link = notes.length ? ' <a href="#setup">Quraşdırma</a>' : '';
  if (['localdoc','omnivoice'].includes(mode) && !profile()?.reference)
    notes.push('Səs nümunəsi olan profil seçin və ya yeni profil yaradın.');
  if (mode === 'voicestudio') notes.push('Səs üçün VoiceStudio profili istifadə ediləcək.');
  if (movie && !$('lips').checked && !original)
    notes.push('Dodaq sinxronu bağlıdır. Video yeni səslə birləşdiriləcək.');
  $('help').innerHTML = notes.join(' ') + link;
}
$('engine').onchange = () => {
  $('lipOffset').value = '0';
  controls();
  if ($('engine').value === 'voicestudio') loadVoices();
};
all('[name=format], #swap, #lips').forEach(el => { el.onchange = controls; });

// Capture directly to a browser File.
let recorder, ticker, captureKey = 0, saving = false;
function resetCapture() {
  clearInterval(ticker);
  $('pplayer').srcObject = null;
  $('pplayer').muted = false;
  $('pplayer').controls = true;
  $('film').innerHTML = icon('video') + 'Video çək';
  $('record').innerHTML = icon('mic') + 'Səs yaz';
  $('store').disabled = $('film').disabled = $('pvideo').disabled = $('extract').disabled = false;
  recorder = null;
  referenceChanged();
  preview('pplayer',$('pvideo').files[0]);
}
function referenceChanged() {
  if (recorder) return;
  $('reference').disabled = $('extract').checked;
  $('record').disabled = $('extract').checked;
  $('pvideo').required = $('extract').checked;
  $('filmHint').textContent = $('extract').checked ? 'Kamera ilə çəkiliş 10 saniyədən sonra dayanır. Videoda dediyiniz sözləri yuxarıda yazın.' :
    'Kamera ilə çəkiliş 90 saniyədən sonra dayanır.';
  $('transcript').required = $('extract').checked || !!$('reference').files[0];
  preview('refplayer', !$('extract').checked && $('reference').files[0]);
  fileButtons();
}
$('extract').onchange = $('reference').onchange = referenceChanged;
$('pvideo').onchange = () => preview('pplayer',$('pvideo').files[0]);
$('readthis').onclick = () => {
  if ($('transcript').value.trim() && !confirm('Nümunədə dediyiniz sözlər əvəz edilsin?')) return;
  $('transcript').value = 'Salam, əziz şagirdlər! Bu gün birlikdə yeni bir mövzu öyrənəcəyik. Əvvəlcə sadə bir nümunəyə baxaq.';
};
function newProfile() {
  $('newprofile').reset();
  $('newprofile').querySelector('details').open = false;
  $('problem').textContent = '';
  $('dialog').showModal();
  referenceChanged();
}
$('close').onclick = () => $('dialog').close();
$('dialog').oncancel = event => { if (saving) event.preventDefault(); };
$('dialog').onclose = () => {
  captureKey++;
  if (recorder && recorder.state !== 'inactive') recorder.stop();
  if (recorder) recorder.stream.getTracks().forEach(t => t.stop());
  $('newprofile').reset();
  resetCapture();
};
async function capture(video) {
  if (recorder) {
    if (recorder.state !== 'inactive') recorder.stop();
    return;
  }
  const key = ++captureKey, trigger = video ? $('film') : $('record');
  const limit = video && !$('extract').checked ? 90 : 10;
  $('problem').textContent = '';
  for (const id of ['store','record','film','pvideo','extract','reference']) $(id).disabled = true;
  all('audio,video').forEach(el => el.pause());
  fileButtons();
  trigger.textContent = 'İcazə gözlənilir…';
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio:true,video: video && {width:{ideal:1280},height:{ideal:720}}});
    if (key !== captureKey) return stream.getTracks().forEach(t => t.stop());
    const r = recorder = new MediaRecorder(stream);
    const parts = [];
    r.onerror = () => {
      if (key !== captureKey) return;
      captureKey++;
      stream.getTracks().forEach(t => t.stop());
      resetCapture();
      $('problem').textContent = 'Yazı alınmadı. Yenidən cəhd edin və ya hazır fayl seçin.';
    };
    r.ondataavailable = event => { if (event.data.size) parts.push(event.data); };
    r.onstop = () => {
      stream.getTracks().forEach(t => t.stop());
      if (key !== captureKey) return;
      try {
        if (!parts.length) throw new Error();
        const type = parts[0].type || r.mimeType;
        const ext = type.includes('mp4') ? (video ? '.mp4' : '.m4a') : type.includes('ogg') ? '.ogg' : '.webm';
        const transfer = new DataTransfer();
        transfer.items.add(new File(parts, 'ders' + ext, {type}));
        $(video ? 'pvideo' : 'reference').files = transfer.files;
      } catch {
        $('problem').textContent = 'Yazı saxlanmadı. Yenidən cəhd edin və ya hazır fayl seçin.';
      }
      resetCapture();
    };
    if (video) {
      preview('pplayer',null);
      $('pplayer').srcObject = stream;
      $('pplayer').muted = true;
      $('pplayer').controls = false;
      show('pplayer',true);
      await $('pplayer').play();
    }
    if (key !== captureKey) return;
    r.start();
    trigger.disabled = false;
    const started = Date.now();
    const tick = () => {
      const elapsed = (Date.now()-started)/1000;
      trigger.textContent = 'Dayandır · ' + clock(Math.floor(elapsed));
      if (elapsed >= limit && r.state === 'recording') r.stop();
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
  if ($('store').disabled) return;
  const form = new FormData();
  form.append('name',$('pname').value);
  form.append('consent',$('agreement').checked);
  form.append('transcript',$('transcript').value);
  form.append('clip_audio',$('extract').checked);
  if (!$('extract').checked) attach(form,'reference','reference');
  attach(form,'video','pvideo');
  attach(form,'portrait','pportrait');
  saving = $('newprofile').inert = $('store').disabled = true;
  $('store').textContent = 'Saxlanılır…';
  $('problem').textContent = '';
  let saved;
  try {
    saved = await api('profiles','POST',form);
  } catch (err) { $('problem').textContent = err.message; return; }
  finally {
    saving = $('newprofile').inert = $('store').disabled = false;
    $('store').textContent = 'Profili saxla';
  }
  $('dialog').close();
  if (await refresh(saved.id)) {
    if (cloudMode()) location.hash = '#profiles';
    toast('Profil kompüterdə saxlanıldı.');
  }
};

function profileCard(p) {
  const features = [p.reference && clock(p.duration) + ' səs', p.video && 'Video', p.portrait && 'Portret'].filter(Boolean);
  return '<article><div><h3>' + esc(p.name) + '</h3><p>' + features.join(' · ') + '</p></div>' +
    (p.reference ? '<audio controls preload="none" src="' + asset(p,'reference') + '"></audio>' : '') +
    (p.video ? '<details><summary>Videoya bax</summary><video controls playsinline preload="none" src="' + asset(p,'video') + '"></video></details>' : '') +
    '<div class="row actions"><button class="link danger" data-remove="profiles/' + p.id +
    '">Profili sil</button>' + (p.reference ? '<button class="link" data-pack="' + p.id + '">Profil ZIP</button>' : '') +
    '<button class="btn" data-choose="' + p.id + '">İstifadə et</button></div></article>';
}
function jobCard(j) {
  const running = j.status === 'running', ready = j.status === 'done';
  const kaggle = ['kaggle','kaggle_live'].includes(j.engine);
  const url = '/api/jobs/' + j.id + '/file', tag = j.format === 'mp4' ? 'video' : 'audio';
  let output = '';
  if (running) output = '<progress max="100" value="' + j.progress + '"></progress><button type="button" class="link danger" data-stop="' + j.id + '">Dayandır</button>';
  if (running && kaggle) {
    output = '<progress aria-label="Kaggle işi"></progress>' +
      '<button type="button" class="link danger" data-stop="' + j.id + '">İzləməni dayandır</button><p>' +
      (j.engine === 'kaggle_live' ? 'Bu düymə yalnız izləməni dayandırır. Sessiyanı açıq saxlayıb nəticəni sonra yoxlaya bilərsiniz.' :
        'Bu düymə yalnız izləməni dayandırır. GPU işini Kaggle-da dayandırın.') + '</p>';
  }
  if (j.engine === 'kaggle_live' && !running && !ready) {
    output = '<p>Hazır faylı eyni Kaggle sessiyasında yoxlaya bilərsiniz. Dərs təkrar göndərilmir.</p>' +
      '<button type="button" class="btn" data-resume="' + j.id + '">Nəticəni yoxla</button>';
  }
  if (ready) {
    output = '<' + tag + ' preload="none" playsinline controls src="' + url + '"></' + tag + '>' +
      '<div class="row actions"><p>' + clock(j.duration) + ' · ' + (j.size/1048576).toFixed(2) + ' MB</p>' +
      '<a download href="' + url + '?download=true" class="btn primary">' + icon('download') + j.format.toUpperCase() + ' endir</a></div>';
    if (reusable(j)) output += '<button type="button" class="btn" data-reuse="' + j.id + '">' + icon('video') + 'Bu səslə video hazırla</button>';
    if (j.lip_sync || j.swap) output += '<p>Üz aşkarlanmasa, bəzi kadrlar dəyişməyə bilər. Paylaşmazdan əvvəl videonu yoxlayın.</p>';
  }
  if (j.engine === 'kaggle' && /^[a-zA-Z0-9_-]+\/dersstudio-[0-9a-f]{32}\/[1-9][0-9]*$/.test(j.remote || '')) {
    const path = j.remote.split('/').slice(0,2).join('/');
    output += '<div class="row actions"><a target="_blank" rel="noopener noreferrer" class="link" href="https://www.kaggle.com/code/' + path + '">Kaggle-da aç ↗</a>' +
      (!running && !ready ? '<button type="button" class="btn" data-resume="' + j.id + '">İzləməni bərpa et</button>' : '') + '</div>';
  }
  return '<div class="row"><h3>' + esc(j.name) + '</h3><span class="tag">' +
    (running && !kaggle ? j.progress + '%' : j.format.toUpperCase()) + '</span></div><div><p>' +
    (j.profile ? esc(j.profile) + ' · ' : '') + new Date(j.created).toLocaleString('az-AZ') + '</p><p class="' +
    (j.status === 'error' ? 'bad' : '') + '">' + esc(j.message) + '</p></div>' + output;
}
function renderJobs() {
  $('count').textContent = state.jobs.length || '';
  $('jobList').innerHTML = state.jobs.map(j => '<article class="job" id="job-' + j.id + '">' + jobCard(j) +
    (j.status === 'running' ? '' : '<button class="link danger" data-remove="jobs/' + j.id + '">Yerli nüsxəni sil</button>') + '</article>').join('') ||
    '<article class="empty">' + icon('folder') + '<h3>Hələ dərs yoxdur</h3><p>Hazırladığınız səs və videolar burada görünəcək.</p><a class="btn" href="#studio">Studiyaya keç</a></article>';
  const current = state.jobs.find(j => j.id === activeView);
  $('progresscard').className = 'job';
  $('progresscard').innerHTML = current ? jobCard(current) : '';
  show('progresscard',!!current);
}
async function watch(id, version) {
  if (version !== stateVersion) return;
  try {
    const j = await api('jobs/' + id);
    if (version !== stateVersion) return;
    if (j.status !== 'running') {
      if (await refresh()) toast(j.status === 'done' ? 'Dərs hazırdır.' : j.message);
      return;
    }
    $('progresscard').innerHTML = jobCard(j);
    show('progresscard',true);
    if ($('job-' + id)) $('job-' + id).innerHTML = jobCard(j);
  } catch (err) {
    if (version !== stateVersion) return;
    // The job may have disappeared or the server may have restarted.
    if (err.status !== 404) toast(err.message);
    return refresh();
  }
  poll = setTimeout(() => watch(id,version),1500);
}
async function refresh(preferred) {
  clearTimeout(poll);
  const version = ++stateVersion;
  let next;
  try {
    next = await api('state');
  } catch (err) {
    if (version !== stateVersion) return false;
    toast(err.message);
    poll = setTimeout(() => refresh(preferred),5000);
    return false;
  }
  if (version !== stateVersion) return false;
  const first = !state.token;
  const selected = preferred ?? $('profile').value;
  state = next;
  if (first && state.live?.connected && cloudMode() && !editorTouched &&
      !$('lesson').value && !$('script').value && !$('permission').checked) $('liveMode').checked = true;
  const choices = state.profiles.map(p => new Option(p.name,p.id));
  $('profile').replaceChildren(new Option(choices.length ? 'Profilsiz' : 'Profil seçilməyib',''),...choices);
  $('profile').value = state.profiles.some(p => p.id === selected) ? selected :
    first ? choices[0]?.value || '' : '';
  if (first && !beforeOriginal) $('lips').checked = state.tools.face;
  selectedProfile();
  controls();
  $('profileList').innerHTML = state.profiles.map(profileCard).join('') ||
    '<article class="empty">' + icon('user') + '<h3>İlk profilinizi yaradın</h3><p>Səsinizi və videonuzu bir dəfə yazın. Hər yeni dərsdə eyni profili seçə bilərsiniz.</p><button data-new class="btn">Yeni profil</button></article>';
  const names = {ffmpeg:'FFmpeg · Montaj', voice:'OmniVoice · Səsləndirmə', face:'FaceFusion · Üz və dodaq'};
  if (state.face_cuda) names.face += ' · CUDA';
  $('tools').innerHTML = Object.entries(names).map(([key,label]) => '<div class="row">' + label +
    (state.tools[key] ? '<span class="tag">Quraşdırılıb' : '<span class="tag bad">Tapılmadı') + '</span></div>').join('');
  if (state.localdoc_incomplete)
    $('tools').insertAdjacentHTML('beforeend','<div class="row">LocalDoc<span class="tag bad">Yarımçıq yüklənib</span></div>');
  if (state.active) activeView = state.active;
  else if (!state.jobs.some(j => j.id === activeView)) activeView = null;
  renderJobs();
  dashboard();
  filterJobs();
  if (state.active) poll = setTimeout(() => watch(next.active,version), 1000);
  return true;
}
$('refresh').onclick = async () => { if (await refresh()) toast('Yoxlama bitdi.'); };
function reuseAudio(id) {
  selectBackend('local');
  const job = state.jobs.find(j => j.id === id && reusable(j));
  if (!job) return toast('Bu səs artıq arxivdə yoxdur.');
  all('main audio, main video').forEach(el => el.pause());
  beforeOriginal = null;
  $('engine').value = 'upload';
  $('produce').elements.format.value = 'mp4';
  $('swap').checked = false;
  $('lips').checked = !!state.tools.face;
  $('background').value = '';
  $('profile').value = state.profiles.some(p => p.id === job.profile_id) ? job.profile_id : '';
  selectedProfile(job);
  const title = $('lesson').value.trim();
  if (!title || state.jobs.some(j => j.name === title)) $('lesson').value = job.name;
  location.hash = '#studio';
  window.scrollTo(0,0);
}
document.addEventListener('click', async event => {
  const btn = event.target.closest('button');
  if (!btn) return;
  const {choose,remove,stop,reuse} = btn.dataset;
  if (reuse) return reuseAudio(reuse);
  if (btn.hasAttribute('data-new')) return newProfile();
  if (choose) {
    selectBackend('local');
    $('profile').value = choose;
    selectedProfile();
    location.hash = '#studio';
  }
  try {
    if (remove && confirm(remove.startsWith('profiles/') ?
      'Profil və ona aid nümunələr silinsin? Hazır dərslər ayrıca saxlanır.' : 'Yerli nüsxə silinsin? Kaggle-dakı iş və nəticə hesabda qalır.')) {
      await api(remove,'DELETE');
      await refresh();
    }
    if (stop) {
      await api('jobs/' + stop + '/cancel','POST');
      const engine = state.jobs.find(j => j.id === stop)?.engine;
      toast(engine === 'kaggle_live' ? 'İzləmə dayandırılır. Nəticəni almaq üçün sessiyanı açıq saxlayın.' :
        engine === 'kaggle' ? 'İzləmə dayandırılır. GPU-nu Kaggle-da dayandırın.' : 'Emal dayandırılır.');
    }
  } catch (err) { toast(err.message); }
});
$('produce').onsubmit = async event => {
  event.preventDefault();
  if ($('generate').disabled) return;
  if (cloudMode()) return submitCloud();
  const engine = $('engine').value, movie = format() === 'mp4';
  if (['localdoc','omnivoice'].includes(engine) && !profile()?.reference) return newProfile();
  const data = new FormData();
  const params = {name:$('lesson').value, engine, format:format(), profile:$('profile').value,
    text:['upload','original'].includes(engine) ? '' : $('script').value, speed:$('speed').value,
    vs_id:$('vs').value, consent:$('permission').checked, lip_sync:lipSyncEnabled(),
    swap:movie && $('swap').checked};
  if (params.lip_sync) params.lip_offset_ms = Number($('lipOffset').value);
  for (const [key,value] of Object.entries(params)) data.append(key,value);
  if (engine === 'upload') {
    if (savedAudio && movie) data.append('saved_audio', savedAudio);
    else attach(data,'recording','recording');
  }
  if (movie) {
    for (const key of ['clip','background']) attach(data,key,key);
    if (params.swap) attach(data,'portrait','portrait');
  }
  submitting = true;
  controls();
  try {
    const job = await api('jobs','POST',data);
    state.active = activeView = job.id;
    if (await refresh()) $('progresscard').scrollIntoView({behavior:'smooth',block:'center'});
  } catch (err) {
    toast(err.message);
    if (!err.status || [403,404,409].includes(err.status)) await refresh();
  } finally {
    submitting = false;
    controls();
  }
};
