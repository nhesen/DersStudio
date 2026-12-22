# Kaggle GPU ilə dərs

DərsStudio brauzerdə öz kompüterinizdə açılır. Hər dərs üçün hesabınızda ayrıca şəxsi Kaggle işi yaradılır. Əvvəl açdığınız notebooka dəyişiklik edilmir. Növbədə gözləmək və hər yeni iş üçün modelləri yenidən yükləmək lazım gələ bilər.

## İlk dəfə

1. Layihənin ZIP faylını tam açın. Windows 10/11 x64-də **Kaggle_Baslat.cmd** faylını başladın. macOS və Linux-da [əsas tələbləri](SETUP.md) quraşdırıb `bash start.sh --kaggle` işlədin. Yerli kompüterə tətbiq, FFmpeg və [Kaggle CLI](https://github.com/Kaggle/kaggle-cli) quraşdırılır. Bu rejimdə kompüterin öz GPU-su tələb olunmur.
2. Brauzerdə müəllimin şəxsi profilini saxladığınız Kaggle hesabına daxil olun. Əvvəl giriş etmisinizsə, proqram mövcud girişi istifadə edə bilər. Tətbiq açılmasa, terminaldakı ünvanı yoxlayın. Standart ünvan [127.0.0.1:8765](http://127.0.0.1:8765)-dir.
3. **Ayarlar → Girişi yoxla** seçin. Göstərilən hesab adını yoxlayın. Proqram həmin hesabda “DersStudio” adına uyğun şəxsi datasetləri axtarır. Siyahıdan profilinizi seçin və ya **Müəllim profilinin ünvanı** sahəsinə `istifadəçi/profil` yazın. Tam `https://www.kaggle.com/datasets/istifadəçi/profil` linki də keçərlidir. **Saxla** seçin. Link bu brauzerdə saxlanır, giriş məlumatlarını Kaggle müştərisi idarə edir.
4. **Yeni dərs** açın. **Kaggle GPU** rejimində bir-iki cümlə yazın. **Nümunə** düyməsi “Salam, əziz tələbələr!” yazır. Əvvəl səsi dinləmək üçün **WAV**, video üçün **MP4** seçin. Sürət və dodaq sinxronunu istəyə görə dəyişin, icazəni təsdiqləyin və hazırlama düyməsinə basın.
5. **Nəticələr** bölməsində növbəni və emalı izləyin. Fayl endiriləndən sonra onu dinləyə, izləyə və saxlaya bilərsiniz. Eyni profillə növbəti sınaq üçün mətni dəyişin.

## İş növbədə qalırsa

**Queued** görünəndə Kaggle hələ işi başlatmayıb. Mətni qısaltmaq bu gözləmə müddətini dəyişmir. **Running** görünürsə, cari işi izləyin. **Complete** görünürsə, **Nəticələr** bölməsini yoxlayın.

Eyni sessiyada bir neçə mətn sınamaq üçün studiyada **Notebook endir** seçin. Bu düymə redaktordakı hazırkı mətni, sürəti, formatı və dodaq vaxtını `.ipynb` faylına yazır. Müəllimin səsi, videosu, dataset ünvanı və hesab açarı fayla daxil edilmir. Endirmə yeni GPU işi başlatmır.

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

## Məxfilik və GPU vaxtı

- Göndərişdən əvvəl hesab sahibi və datasetin **Private** olması yoxlanır. Hesab açarınızı mətnə, profilə, koda və çata yazmayın. Başqa şəxslə paylaşılmış dataset və ya hesab istifadə etməyin.
- GPU tapşırığına dərs mətni, format, sürət və vaxt düzəlişi əlavə edilir. Kaggle həmin şəxsi datasetdən oxuyur. Skript, mətn, iş qeydləri və nəticə hesabda qala bilər. **Yerli nüsxəni sil** yalnız kompüterdəki nüsxəni silir. Uzaq işi və profili ayrıca Kaggle-dan idarə edin.
- Tətbiq T4 ×2 resursu tələb edir. İki kartın eyni anda tam istifadəsinə zəmanət verilmir. Kaggle GPU kvotası, internet icazəsi və boş resurs lazımdır. Növbə və quraşdırma müddəti dəyişir. Hər yeni göndəriş ayrıca GPU vaxtı sərf edə bilər. GPU alınmasa, proqram CPU rejimində davam etmir.
- **İzləməni dayandır** yerli yoxlamanı saxlayır. GPU-nu sərbəst buraxmaq üçün **Kaggle-da aç** seçib aktiv işi orada dayandırın. Proqram bağlanıbsa və ya internet kəsilibsə, **Nəticələr → İzləməni bərpa et** eyni işin nəticəsini yoxlayır və yeni iş göndərmir. Tətbiq göndəriş zamanı bağlanıbsa, təkrar başlamazdan əvvəl hesabınızdakı Code bölməsinə baxın.
- MP4 seçəndə səs yenidən yaradılır. Əvvəlki WAV-dan istifadə, slayd, əlavə fon, üz dəyişimi və MP3 üçün **Bu kompüter** rejimini seçin. Yerli üz emalı ayrıca quraşdırılır.
- Giriş alınmasa, terminalı bağlayıb başladıcı faylı yenidən açın. Hesabı dəyişmək üçün rəsmi Kaggle müştərisindən çıxıb yenidən daxil olun. Tapşırıq xətası üçün **Kaggle-da aç → Logs** bölməsinə baxın. Şəxsi məlumatları paylaşmayın.

## Emalın quruluşu

[Şəxsi skript](../studio/kaggle_runner.py) müvəqqəti qovluqda [sabit mühərrik versiyasını](https://github.com/nhesen/DersStudio/tree/f59d4a47bf1364dc9e17dd713f85f037f1183d37) götürür. Python 3.12 mühitində səs üçün PyTorch CUDA, video üçün əlavə ONNX CUDA yoxlaması aparılır. DərsStudio yalnız `result.wav` və ya `result.mp4` faylını arxivə qəbul edir. Masaüstündə media FFmpeg ilə yoxlanır. Hazırkı işin icra müddəti üçün Kaggle-a 7200 saniyəlik limit ötürülür.

[Lokal testlər](TESTS.md) real GPU kvotası işlətmir. Səs oxşarlığını və dodaq sinxronunu təsdiqləmək üçün şəxsi hesabda qısa nümunəni izləyin. İstifadə şərtləri üçün [README](../README.md) faylına baxın.
