# Kaggle GPU ilə dərs

## Canlı sessiya

DərsStudio [Kaggle Jupyter Server](https://www.kaggle.com/docs/notebooks) vasitəsilə açıq GPU sessiyanıza qoşulur. Bu funksiya Kaggle-da eksperimentaldır. DərsStudio-da **Canlı sessiya** rejimi üçün notebook faylı yükləmək, Kaggle CLI qurmaq və ya ayrıca API açarı yaratmaq lazım deyil.

1. Əvvəlki studiya pəncərəsini işiniz bitəndə bağlayın. Yeni ZIP-i ayrıca qovluğa açın. Windows-da **Baslat.cmd**, macOS və Linux-da **bash start.sh** işlədin.
2. Öz şəxsi [notebookunuzu](https://www.kaggle.com/code/new) açın. **Private** olmasını yoxlayın. **Add Input** ilə bir DərsStudio profili qoşun. Sonrakı sessiyalarda həmin notebooku yenidən aça bilərsiniz. Qoşulmuş profil varsa onu təkrar əlavə etməyin.
3. İnterneti aktivləşdirin, **Settings → Accelerator → GPU T4 x2** seçin. **Run → Kaggle Jupyter Server** bölməsindən sessiyanı başladın. GPU ayrıldıqdan sonra **Manually Connect → VSCode Compatible URL** ünvanını köçürün.
4. DərsStudio-da **Studiya → Kaggle GPU → Canlı sessiya** seçin, ünvanı yapışdırıb **Qoşul** basın. Proqram bu sessiyada öz Python nüvəsini açır və GPU-nun adını yoxlayır. **Ayarlar** bölməsindəki dataset seçimi yalnız **Yeni iş** rejiminə aiddir.
5. Mətni yazın, formatı seçin, icazəni təsdiqləyin və **Sessiyada video hazırla** və ya **Sessiyada səsləndir** basın. Proqramı açıq saxlayın. MP4 və WAV faylları əvvəlcə Kaggle-da `/kaggle/working` qovluğuna yazılır, sonra DərsStudio onları endirib yoxlayır. **Nəticələr** bölməsindən faylı açın.
6. Növbəti dərs üçün mətni dəyişin və əməliyyatı təkrarlayın. Eyni bağlantıda quraşdırılmış modullar saxlanılır. WAV-dan MP4-ə ilk keçiddə üz emalı da quraşdırılır. GPU kvotası və sessiya müddəti Kaggle tərəfindən idarə olunur.

**Ünvan məxfidir.** Bu ünvan sessiyada kod işlətməyə və faylları oxumağa imkan verir. Yalnız özünüzün açdığınız şəxsi sessiyadan istifadə edin. Ünvanı mesaj, şəkil və ya repoda paylaşmayın, brauzerdə yadda saxlamayın. DərsStudio sessiya ünvanını tətbiqin yaddaşında müvəqqəti saxlayır. Proqramı yenidən açanda və ya sessiya bitəndə yenidən qoşulun.

**İzləməni dayandır** yalnız kompüterdə izləməni saxlayır. **Bağlantını kəs** düyməsi Kaggle GPU sessiyasını bağlamır. Hazır faylları endirəndən sonra GPU vaxtına qənaət üçün Kaggle-da **Stop Session** seçin.

### Canlı bağlantı kəsiləndə

1. Dərsin başladığı təsdiqlənibsə, DərsStudio eyni Python nüvəsinin vəziyyətini avtomatik yoxlayır. Nüvə işi bitirəndə proqram hazır faylı axtarır. Dərs ikinci dəfə göndərilmir.
2. Avtomatik yoxlama alınmadıqda və ya izləməni dayandırmısınızsa, **Nəticələr** bölməsində həmin dərsin vaxtına baxaraq **Nəticəni yoxla** seçin. Bağlantı yoxdursa, eyni notebookun hazırkı **VSCode Compatible URL** ünvanı ilə qoşulub düyməni yenidən basın. Tətbiq yalnız bu dərsə aid faylı axtarır və FFmpeg ilə yoxlayır.
3. Fayl tapılmasa, Kaggle-da həmin sessiyanın **Output → /kaggle/working** qovluğunu yeniləyin. İş davam edirsə, bitəndə yenidən yoxlayın. Hazır faylı birbaşa oradan da endirə bilərsiniz. Başqa notebookda və ya yeni sessiyada əvvəlki işin nəticəsi görünməyə bilər.
4. Əvvəlki sessiya bitibsə və nəticə saxlanılmayıbsa, müvəqqəti faylları bərpa etmək olmur. Yalnız əvvəlki işin dayanmasını yoxladıqdan sonra dərsi yenidən başladın. Uzun quraşdırmada canlı bağlantı tez-tez kəsilirsə, **Yeni iş** rejimini sınayın. Bu rejimdə GPU növbəsi ola bilər.

### Quraşdırma dayananda

İlk dərsdə canlı sessiya kartında cari addımı izləyin. Məsələn, **LocalDoc model faylları • 3/8 • 47%** üçüncü faylın 47 faizinin endirildiyini göstərir. Ümumi video emalının müddəti ayrıca dəyişir. Xəta baş verərsə, dəstək üçün yalnız kartdakı xəta mətnini paylaşın.

**FaceFusion üçün ONNX və CUDA sınağı** zamanı **CUDA 304** görsəniz, DərsStudio-nun son versiyasını açın və eyni şəxsi notebooka yenidən qoşulun. Yenilənmiş proqram Linux-da NVIDIA sürücüsünü üz emalının şəbəkə məhdudiyyətindən əvvəl işə salır. Həm quraşdırma, həm video emalı zamanı ONNX sınağı GPU-da keçməlidir. Bu addım yenə alınmasa, səsi yoxlamaq üçün **WAV** seçə bilərsiniz. WAV üçün FaceFusion tələb olunmur.

## Yeni iş

DərsStudio hər dərs üçün hesabınızda ayrıca şəxsi Kaggle işi yaradır. Bu rejimdə açıq notebook tələb olunmur. Növbədə gözləmək və hər yeni iş üçün modelləri yenidən yükləmək lazım gələ bilər.

1. Layihənin ZIP faylını tam açın. Windows 10/11 x64-də **Kaggle_Baslat.cmd** faylını başladın. macOS və Linux-da [əsas tələbləri](SETUP.md) quraşdırıb `bash start.sh --kaggle` işlədin. Yerli kompüterə tətbiq, FFmpeg və [Kaggle CLI](https://github.com/Kaggle/kaggle-cli) quraşdırılır. Bu rejimdə kompüterin öz GPU-su tələb olunmur.
2. Brauzerdə müəllimin şəxsi profilini saxladığınız Kaggle hesabına daxil olun. Əvvəl giriş etmisinizsə, proqram mövcud girişi istifadə edə bilər. Tətbiq açılmasa, terminaldakı ünvanı yoxlayın. Standart ünvan [127.0.0.1:8765](http://127.0.0.1:8765)-dir.
3. **Ayarlar → Girişi yoxla** seçin. Göstərilən hesab adını yoxlayın. Proqram həmin hesabda “DersStudio” adına uyğun şəxsi datasetləri axtarır. Siyahıdan profilinizi seçin və ya **Müəllim profilinin ünvanı** sahəsinə `istifadəçi/profil` yazın. Tam `https://www.kaggle.com/datasets/istifadəçi/profil` linki də keçərlidir. **Saxla** seçin. Link bu brauzerdə saxlanır, giriş məlumatlarını Kaggle müştərisi idarə edir.
4. **Yeni dərs** açın. **Kaggle GPU** rejimində bir-iki cümlə yazın. **Nümunə** düyməsi “Salam, əziz tələbələr!” yazır. Əvvəl səsi dinləmək üçün **WAV**, video üçün **MP4** seçin. Sürət və dodaq sinxronunu istəyə görə dəyişin, icazəni təsdiqləyin və hazırlama düyməsinə basın.
5. **Nəticələr** bölməsində növbəni və emalı izləyin. Fayl endiriləndən sonra onu dinləyə, izləyə və saxlaya bilərsiniz. Eyni profillə növbəti sınaq üçün mətni dəyişin.

## Yeni iş növbədə qalırsa

**Queued** görünəndə Kaggle hələ işi başlatmayıb. Mətni qısaltmaq bu gözləmə müddətini dəyişmir. **Running** görünürsə, cari işi izləyin. **Complete** görünürsə, **Nəticələr** bölməsini yoxlayın.

Mətnləri DərsStudio-dan göndərmək üçün yuxarıdakı **Canlı sessiya** rejimini seçin. Kodu Kaggle redaktorunda əl ilə işlətmək üçün **Notebook endir** seçə bilərsiniz. Bu düymə redaktordakı hazırkı mətni, sürəti, formatı və dodaq vaxtını `.ipynb` faylına yazır. Müəllimin səsi, videosu, dataset ünvanı və hesab açarı fayla daxil edilmir. Endirmə yeni GPU işi başlatmır.

1. Əvvəlki işi davam etdirmək istəmirsinizsə, Kaggle-da **View Active Events** bölməsində həmin işin adını yoxlayıb **⋮ → Stop Session** seçin. İşin dayandığını təsdiqləyin. Eyni dərsi paralel başlatmayın.
2. [Yeni notebook](https://www.kaggle.com/code/new) açın, **Private** saxlayın və **File → Import Notebook** ilə endirdiyiniz faylı seçin. **Add Input** ilə öz hesabınızdakı şəxsi DərsStudio profilini qoşun. Bu rejimdə məxfiliyi özünüz yoxlayın.
3. **Settings → Accelerator → GPU T4 x2** seçin, interneti aktiv edin. Səs və görüntü sahibinin icazəsi ilə redaktorda **Run All** seçin. **Save & Run All** ayrıca iş başladır. İnteraktiv rejimdə də boş GPU və kvota tələb olunur.
4. Hazır faylı sessiyanı bağlamazdan əvvəl **Output → /kaggle/working** bölməsindən endirin. İnteraktiv nəticə masaüstünə avtomatik köçürülmür. Yeni mətn üçün son xanada **METN** dəyərini dəyişib **Shift + Enter** basın. Eyni sessiyada quraşdırılmış modullar yenidən istifadə olunur. WAV-dan MP4-ə ilk keçiddə video modulu da qurulur.

## Müəllim profili

Əvvəlki **DersStudio_Profil.zip** şəxsi dataset kimi hesabınızdadırsa, həmin dataset kifayətdir. Başqa müəllim üçün **Profillər → Yeni profil** açın. Təmiz səs nümunəsini, dəqiq transkripti və video istəyirsinizsə aydın üz videosunu əlavə edin. Yadda saxlayıb **Profil ZIP** seçin. Arxivi yalnız sahibinin icazəsi ilə [Kaggle Datasets](https://www.kaggle.com/datasets) bölməsində **Private** olaraq öz hesabınıza yükləyin. ZIP-i açılmış halda da yükləyə bilərsiniz. Hər datasetdə bir profil saxlayın.

| Fayl | Məzmun |
|---|---|
| `DersStudio_Profil.json` | `schema` dəyəri 1 və `transcript` sahəsində səs nümunəsinin mətni |
| `DersStudio_Ses.wav` | 3–15 saniyəlik PCM WAV |
| `DersStudio_Avatar.mp4` | Yalnız MP4 çıxışı üçün müəllimin videosu. Səsi istifadə olunmur. |

## Yeni iş rejimində məxfilik və GPU vaxtı

- Göndərişdən əvvəl hesab sahibi və datasetin **Private** olması yoxlanır. Hesab açarınızı mətnə, profilə, koda və çata yazmayın. Başqa şəxslə paylaşılmış dataset və ya hesab istifadə etməyin.
- GPU tapşırığına dərs mətni, format, sürət və vaxt düzəlişi əlavə edilir. Kaggle həmin şəxsi datasetdən oxuyur. Skript, mətn, iş qeydləri və nəticə hesabda qala bilər. **Yerli nüsxəni sil** yalnız kompüterdəki nüsxəni silir. Uzaq işi və profili ayrıca Kaggle-dan idarə edin.
- Tətbiq T4 ×2 resursu tələb edir. İki kartın eyni anda tam istifadəsinə zəmanət verilmir. Kaggle GPU kvotası, internet icazəsi və boş resurs lazımdır. Növbə və quraşdırma müddəti dəyişir. Hər yeni göndəriş ayrıca GPU vaxtı sərf edə bilər. GPU alınmasa, proqram CPU rejimində davam etmir.
- **İzləməni dayandır** yerli yoxlamanı saxlayır. GPU-nu sərbəst buraxmaq üçün **Kaggle-da aç** seçib aktiv işi orada dayandırın. Proqram bağlanıbsa və ya internet kəsilibsə, **Nəticələr → İzləməni bərpa et** eyni işin nəticəsini yoxlayır və yeni iş göndərmir. Tətbiq göndəriş zamanı bağlanıbsa, təkrar başlamazdan əvvəl hesabınızdakı Code bölməsinə baxın.
- MP4 seçəndə səs yenidən yaradılır. Əvvəlki WAV-dan istifadə, slayd, əlavə fon, üz dəyişimi və MP3 üçün **Bu kompüter** rejimini seçin. Yerli üz emalı ayrıca quraşdırılır.
- Giriş alınmasa, terminalı bağlayıb başladıcı faylı yenidən açın. Hesabı dəyişmək üçün rəsmi Kaggle müştərisindən çıxıb yenidən daxil olun. Tapşırıq xətası üçün **Kaggle-da aç → Logs** bölməsinə baxın. Şəxsi məlumatları paylaşmayın.

## Emalın quruluşu

[Şəxsi skript](../studio/kaggle_runner.py) müvəqqəti qovluqda [sabit mühərrik versiyasını](https://github.com/nhesen/DersStudio/tree/c8b4c1097433c73dfd211d830742552828b262ab) götürür. Python 3.12 mühitində səs üçün PyTorch CUDA, video üçün əlavə ONNX CUDA yoxlaması aparılır. DərsStudio yalnız `result.wav` və ya `result.mp4` faylını arxivə qəbul edir. Masaüstündə media FFmpeg ilə yoxlanır. Hazırkı işin icra müddəti üçün Kaggle-a 7200 saniyəlik limit ötürülür.

[Lokal testlər](TESTS.md) real GPU kvotası işlətmir. Səs oxşarlığını və dodaq sinxronunu təsdiqləmək üçün şəxsi hesabda qısa nümunəni izləyin. İstifadə şərtləri üçün [README](../README.md) faylına baxın.
