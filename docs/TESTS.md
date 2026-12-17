# Sınaqları kompüterdə işə salmaq

Bütün sınaqlar lokaldır. Bu layihəyə GitHub Actions iş axını daxil edilməyib. Müəlliminizdən material almadan da əsas testləri işlədə bilərsiniz.

## Proqram və media

Əsas quraşdırmadan sonra layihənin kök qovluğunda virtual mühitin Python proqramını istifadə edin. `ffmpeg` və `ffprobe` terminalda işləməlidir.

Windows PowerShell üçün

```powershell
if (Test-Path '.\.tools\ffmpeg\bin') { $env:Path = (Resolve-Path '.\.tools\ffmpeg\bin').Path + ';' + $env:Path }
.\.venv\Scripts\python.exe -m unittest discover -v
```

Linux və macOS üçün

```bash
.venv/bin/python -m unittest discover -v
```

Testlər real FFmpeg ilə səs və video yaradır. Profilin saxlanması, eyni qovluqda ikinci nüsxənin başladılması, zədələnmiş qeydlər, işin ləğvi, əvvəlki səsləndirmədən MP4 hazırlanması və faylların silinməsi yoxlanılır. Geniş ekranlı videonun nisbəti və son kadr ayrıca yoxlanılır. Neyron modelləri və VoiceStudio cavabları bu testlərdə təqlid edilir. Quraşdırma testləri yarımçıq yükləmələri və CUDA yoxlaması uğursuz olduqda əvvəlki üz emalı seçiminin saxlanmasını əhatə edir. Bu testlər üçün GPU lazım deyil.

## Brauzer sınağı

Aktiv Python mühitinizə Playwright və Chromium quraşdırın. Yalnız testlər üçün lazımdır.

```bash
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
```

Skript müvəqqəti qovluq və ayrıca yerli port açır. Sintetik kamera və mikrofonla qeyd, profilin dəyişdirilməsi, TXT idxalı, MP4, MP3 və WAV endirməsi, hazır səsin yenidən istifadəsi və dörd bölmənin 375 piksel enində görünüşü yoxlanılır. Başqa Chromium nüsxəsi üçün `DERS_CHROMIUM` dəyişənini onun tam yoluna təyin edin.

## Həqiqi modellərlə sınaq

Tam quraşdırmadan sonra virtual mühitin Python proqramı ilə işlədin. Aşağıdakı fayl yollarını öz materiallarınıza uyğun dəyişin. Səs yazısı 3–15 saniyə olmalıdır. Nümunədə deyilən sözləri dəqiq yazın. Yalnız icazə aldığınız materiallara `--consent` tətbiq edin.

```bash
python tests/live_models.py --consent --reference sample.wav --transcript "Salam, uşaqlar! Bu gün birlikdə yeni bir mövzu öyrənəcəyik." --video teacher.mp4 --text "Dərs başlayır!" --output check.mp4
```

Üz dəyişimini də sınamaq üçün əmrə `--portrait teacher.png` əlavə edin. Mövcud nəticənin üzərinə yazılmır. Sınaq profili silinir, seçilən nəticə qalır. Səs və görüntü kanalları sona qədər oxunur. Üzün bənzərliyi, təbii intonasiya və düzgün tələffüz ayrıca insan tərəfindən qiymətləndirilməlidir.

## Sınaqdan keçən hissələr

| Linux, CPU | Nəticə |
|---|---|
| Avtomatik testlər | 34 test keçdi |
| Chromium | Profil, səhifənin yenilənməsi, MP4 və WAV endirməsi, dar ekran |
| Brauzer yazısı | Süni kamera və mikrofon, WebM videodan səsin ayrılması, ayrıca səs yazısı |
| LocalDoc | Süni istinad səsi, Azərbaycan dilində qısa mətn, 24 kHz mono WAV |
| FaceFusion | Rəsm üzərində üz dəyişimi və dodaq sinxronu ayrı-ayrılıqda və birlikdə |
| Birgə sınaq | Saxlanmış profil və qısa mətn əsasında 1,60 saniyə, 40 kadr, H.264 və AAC |

Bu ölçmələr sürət və ya oxşarlıq vədi vermir. Sınaq kompüterində 1,09 saniyəlik kiçik klipin üz dəyişimi və dodaq emalı təxminən 63 saniyə çəkdi. Uzun dərs, müəllimin öz səsi və siması, ayrıca VoiceStudio tətbiqi, çoxdilli baza modelinin ayrıca çəkiləri, Windows və macOS-da yerli açılış, CUDA və MPS sınaqdan keçirilməyib.
