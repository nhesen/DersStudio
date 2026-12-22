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

Linux-da CUDA sürücüsünün şəbəkə filtri tətbiq edilməzdən əvvəl başladılması və 304 xətasının idarə olunması təqlid edilir. `libseccomp` varsa, ayrıca prosesdə filtrin əvvəlcədən yaradılmış axına da tətbiq edildiyi yoxlanılır. Canlı sessiya sınaqları quraşdırma addımlarını, fayl üzrə irəliləyişi və gizli məlumatların xəta mesajından çıxarılmasını yoxlayır.

Dodaq sinxronu testləri 16 kHz mono səsdən hazırlanmış bütöv və hissələrə bölünmüş girişləri nümunə-nümunə müqayisə edir. Son kadrlarda kifayət qədər səs məlumatının olması, bir kadr irəli və geri düzəliş, səssiz sonluq və yanlış dəyərlərin rədd edilməsi yoxlanılır.

## Brauzer sınağı

Aktiv Python mühitinizə Playwright və Chromium quraşdırın. Yalnız testlər üçün lazımdır.

```bash
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
```

Skript müvəqqəti qovluq və ayrıca yerli port açır. Sintetik kamera və mikrofonla qeyd, profilin dəyişdirilməsi, TXT idxalı, MP4, MP3 və WAV endirməsi, hazır səsin yenidən istifadəsi və dörd bölmənin 375 piksel enində görünüşü yoxlanılır. Sınaq həmçinin vaxt seçiminin görünməsini, sıfırlanmasını və serverə göndərilən müsbət və mənfi dəyərləri yoxlayır. Başqa Chromium nüsxəsi üçün `DERS_CHROMIUM` dəyişənini onun tam yoluna təyin edin.

## Həqiqi modellərlə sınaq

Tam quraşdırmadan sonra virtual mühitin Python proqramı ilə işlədin. Aşağıdakı fayl yollarını öz materiallarınıza uyğun dəyişin. Səs yazısı 3–15 saniyə olmalıdır. Nümunədə deyilən sözləri dəqiq yazın. Yalnız icazə aldığınız materiallara `--consent` tətbiq edin.

```bash
python tests/live_models.py --consent --reference sample.wav --transcript "Salam, uşaqlar! Bu gün birlikdə yeni bir mövzu öyrənəcəyik." --video teacher.mp4 --text "Dərs başlayır!" --output check.mp4
```

Dodaqlar bir kadr tez hərəkət edirsə, əmrə `--lip-offset-ms 40` əlavə edin. Bir kadr gecikirsə, `--lip-offset-ms -40` istifadə edin. Hər sınaq üçün yeni çıxış faylı seçin. Hecaları və sözlərarası fasilələri dinləyərək yoxlayın. Səs və video kanallarının eyni anda başlaması dodaqların hər səsə uyğun gəldiyini göstərmir.

Üz dəyişimini də sınamaq üçün əmrə `--portrait teacher.png` əlavə edin. Mövcud nəticənin üzərinə yazılmır. Sınaq profili silinir, seçilən nəticə qalır. Səs və görüntü kanalları sona qədər oxunur. Üzün bənzərliyi, təbii intonasiya və düzgün tələffüz ayrıca insan tərəfindən qiymətləndirilməlidir.

## Sınaqdan keçən hissələr

| Linux, CPU | Nəticə |
|---|---|
| Avtomatik testlər | 116 test keçdi |
| Chromium | Profil, səhifənin yenilənməsi, dodaqların vaxt seçimi, MP4, MP3 və WAV endirməsi, dar ekran |
| Brauzer yazısı | Süni kamera və mikrofon, WebM videodan səsin ayrılması, ayrıca səs yazısı |
| LocalDoc | Süni istinad səsi, Azərbaycan dilində qısa mətn, 24 kHz mono WAV |
| FaceFusion | Rəsm üzərində üz dəyişimi və dodaq sinxronu ayrı-ayrılıqda və birlikdə |
| Dodaq sinxronu | 25 kadr/s tezlikdə 2 saniyəlik MP4. Səsin son kadr üçün hazırlanması ayrıca 1–4 500 kadr aralığında müxtəlif uzunluqlarda yoxlanılıb. |
| Birgə sınaq | Saxlanmış profil və qısa mətn əsasında 1,60 saniyə, 40 kadr, H.264 və AAC |

Bu ölçmələr sürət və ya oxşarlıq vədi vermir. Sınaq kompüterində 1,09 saniyəlik kiçik klipin üz dəyişimi və dodaq emalı təxminən 63 saniyə çəkdi. Uzun dərsin başdan sona emalı, ayrıca VoiceStudio tətbiqi, çoxdilli baza modelinin ayrıca çəkiləri, Windows və macOS-da yerli açılış, CUDA və MPS sınaqdan keçirilməyib.

## Kaggle bağlantısının oflayn sınağı

`python -m unittest discover -v` şəxsi profilin yoxlanmasını, skriptin mətnlə təhlükəsiz yaradılmasını, GPU seçimini, növbəni, dayanmanı, yenidən qoşulmanı və WAV/MP4 nəticələrinin yoxlanmasını əhatə edir. Kaggle sorğuları və neyron modelləri təqlid edilir. Klaviaturadan giriş və GPU kvotası tələb edilmir.

Canlı sessiya sınaqları eyni Python nüvəsində iki dərsin hazırlanmasını, gizli ünvanın saxlanmamasını, bağlantı kəsildikdə təkrar göndərişin qarşısının alınmasını və yalnız yoxlanmış nəticənin qəbulunu əhatə edir. Lokal Jupyter Server sınağında nüvə eyni prosesdə işlədi, GPU aşkarlanması təqlid olundu. Şəxsi Kaggle sessiyasında model emalı təsdiqlənməyib.

`python -m unittest tests.test_live tests.test_live_download tests.test_live_runner` ilə canlı sessiyanın sınaqlarını ayrıca işə sala bilərsiniz. Sınaqlarda bağlantının kəsilməsi, həmin nüvəyə yenidən qoşulma, natamam endirmənin təmizlənməsi və köhnə işin identifikatoru ilə hazır nəticənin yoxlanması təqlid olunur. Sınaq MP4-ü real FFmpeg ilə oxunur.

Playwright və Chromium olan mühitdə `python tests/browser_cloud.py` hesab, şəxsi dataset seçimi, göndəriş, bərpa, axtarış və müxtəlif ekran ölçülərini yoxlayır. Canlı GPU sınağı üçün [şəxsi hesab təlimatını](KAGGLE.md) izləyin.
