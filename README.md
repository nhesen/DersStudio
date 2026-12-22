# DərsStudio

Müəllim bir dəfə öz səsini və görüntüsünü yazır. Sonrakı dərslərdə profili seçir, Azərbaycan dilində mətn daxil edir və MP3, WAV və ya danışan müəllim videosu hazırlayır. Emal üçün Kaggle GPU və ya şəxsi kompüter seçilir. Standart funksiyalar üçün ödənişli API və abunə tələb olunmur.

## Windows-da qısa RTX sınağı

Səs nümunəsi və avatar videosu olan şəxsi `DersStudio_Profil.zip` faylını `RTX_Sina.cmd` ilə eyni qovluğa qoyun. Profili ZIP-dən çıxarmayın. **RTX_Sina.cmd** faylını açın. İcazəniz varsa, **1** seçib “Salam, əziz tələbələr!” cümləsi ilə sınaq videosu yaradın. **2** seçimi profili kompüterə əlavə edir və öz mətninizi yazmaq üçün Studiyanı ayrıca pəncərədə açır.

Bu rejim GPU yaddaşına qənaət edir. 4 GB VRAM olan kartda nəticə zəmanətli deyil. Quraşdırma, sınaq müddəti və şəxsi fayllar haqqında [təlimata baxın](docs/SETUP.md#rtx).

## Eyni Kaggle GPU sessiyasında bir neçə dərs

Windows-da **Baslat.cmd** faylını açın. Şəxsi Kaggle notebookuna bir dəfə **Add Input** ilə öz profilinizi qoşun, GPU və interneti aktiv edin. **Run → Kaggle Jupyter Server → Start Session** seçin. **VSCode Compatible URL** ünvanını yalnız öz kompüterinizdə **Studiya → Kaggle GPU → Canlı sessiya** sahəsinə yapışdırıb **Qoşul** basın. Bu gizli ünvanı paylaşmayın.

Hər dərs üçün mətni Studiyada yazın, icazənizi təsdiqləyin və **Sessiyada video hazırla** seçin. Hazır WAV və ya MP4 **Nəticələr** bölməsinə endirilir. Notebook import etməyə ehtiyac yoxdur. Sessiyanı hər dərsdən sonra açıq saxlasanız, quraşdırılmış modullar növbəti dərsdə də istifadə olunur. İşiniz bitdikdə GPU vaxtına qənaət üçün sessiyanı Kaggle-da dayandırın. [Qoşulma və məxfilik](docs/KAGGLE.md).

Canlı bağlantı kəsilsə, tətbiq başlamış işin nəticəsini avtomatik yoxlamağa çalışır. **Nəticələr → Nəticəni yoxla** ilə də eyni sessiyadan hazır faylı dərsi təkrar göndərmədən ala bilərsiniz. Kaggle mühiti sıfırlandıqda saxlanılmamış nəticə itə bilər.

## Kaggle-da ayrıca iş göndərmək

1. [Layihəni ZIP kimi endirin](https://github.com/nhesen/DersStudio/archive/refs/heads/main.zip) və tam açın. Windows-da **Kaggle_Baslat.cmd** faylını başladın, macOS və Linux-da `bash start.sh --kaggle` işlədin. Kaggle hesabınıza daxil olun.
2. **Ayarlar → Girişi yoxla** seçin. Şəxsi DərsStudio datasetinizi seçin və ya profil linkini daxil edib **Saxla** basın.
3. **Yeni dərs → Kaggle GPU → Yeni iş** bölməsində mətni yazın. MP4 ilə dodaq hərəkətləri uyğunlaşdırılır, WAV yalnız səsi yaradır. İcazəni təsdiqləyib başlayın. Faylı **Nəticələr** bölməsindən endirin.

Hər dərs şəxsi Kaggle işi yaradır. Növbə və quraşdırma vaxt aparır. **İzləməni dayandır** yalnız kompüterdə izləməni saxlayır. Uzaq işi Kaggle-da dayandırın. Mətn və nəticə Kaggle hesabında qala bilər. [Profil hazırlığı, məxfilik və GPU təlimatı](docs/KAGGLE.md).

## İlk dərs kompüterdə

1. [Layihəni ZIP kimi endirin](https://github.com/nhesen/DersStudio/archive/refs/heads/main.zip) və tam açın. Windows 10/11 x64-də **`scripts\AI_Qur.cmd`** faylını işə salın. Uyğun NVIDIA kartı olan kompüterdə [GPU üçün quraşdırmanı](docs/SETUP.md#nvidia-gpu) seçə bilərsiniz. macOS və Linux-da [ilkin tələbləri](docs/SETUP.md) quraşdırıb layihə qovluğunda `bash start.sh --full` işlədin. Paketlərə əlavə olaraq təxminən **4,88 GB** model faylı endiriləcək.
2. Brauzerdə [DərsStudio](http://127.0.0.1:8765/) açıldıqda **Yeni profil** seçin. Ada məsələn, “Fizika” yazın. **Oxumaq üçün nümunə əlavə et** düyməsini basın.
3. **Video çək** seçin. Sakit otaqda kameraya baxaraq mətni olduğu kimi oxuyun və 8–10 saniyə sonra çəkilişi dayandırın. **Səs nümunəsini bu videodan götür** seçimini işarələyin. Dediyiniz sözlərlə yazı fərqlənirsə, yazını düzəldin. İcazənizi təsdiqləyib profili saxlayın.
4. **Studiya → Bu kompüter** bölməsində dərsin adını və mətnini yazın. İlk sınaqda iki qısa cümlə kifayətdir. **LocalDoc**, sonra **MP4** seçin. Dodaq sinxronunu işarələyin. Müəllimin öz videosu ilə işləyirsinizsə, üz dəyişimini bağlı saxlayın.
5. **Video hazırla** düyməsinə basın. Terminalı açıq saxlayın. Videonu **Nəticələr** bölməsində izləyib endirin. Sonrakı açılışlar üçün Windows-da **`Baslat.cmd`**, macOS və Linux-da `bash start.sh` kifayətdir.

> **Oxşarlıq üçün ən yaxşı başlanğıc** müəllimin öz videosudur. Kameranı göz səviyyəsində sabitləyin, üzü öndən işıqlandırın və kadrda yalnız bir nəfər olsun. Şəkildən təkbaşına video yaranmır. Qısa videonun hərəkətləri uzun dərsdə təkrarlanacaq. Daha müxtəlif hərəkətlər üçün 30–90 saniyəlik ayrıca video ilə 8–10 saniyəlik səs nümunəsi istifadə edin.

## Kompüterdə hansı rejimi seçməli?

| Məqsəd | Addımlar |
|---|---|
| ChatGPT və ya Claude-da hazırlanmış dərs | Mətni köçürün və ya UTF-8 TXT/MD açın. Slayd şəklini və ya hazır ekran videosunu MP4 üçün fon kimi əlavə edin. Müəllim sağ alt küncdə görünür. |
| Səsi əvvəlcədən dinləmək | WAV və ya MP3 yaradın. **Nəticələr** bölməsində səsləndirməni dinləyib **Bu səslə video hazırla** seçin. Hazır səs birbaşa MP4 üçün işlədilir. Mətn təkrar səsləndirilmir. |
| Hazır avatardakı üzü dəyişmək | İcazəli avatar videosunu və aydın portreti seçin. Səsi saxlamaq üçün **Videonun öz səsi** seçin. Yeni mətnlə səsləndirmək üçün **LocalDoc** və MP4-də hər iki üz seçimini işarələyin. |
| Öz səs yazısı ilə sadə montaj | **Hazır səs faylı** seçin, video əlavə edin. Sinxron və üz dəyişimi bağlı olanda yalnız FFmpeg işləyir. Bu rejim üçün əsas quraşdırma kifayətdir. |
| VoiceStudio-da saxlanmış profil | [VoiceStudio](https://github.com/debpalash/VoiceStudio) tətbiqini ayrıca açın, uyğun yerli API-ni aktiv edin. Səs mənbəyində **VoiceStudio** seçin, **Yenilə** düyməsini basın. Azərbaycan dilinin keyfiyyəti həmin tətbiqdəki modeldən asılıdır. |

DərsStudio ayrıca proqramdır. ChatGPT və Claude hesabına daxil olmur. Dərs mətnini həmin tətbiqlərdən əl ilə köçürə bilərsiniz. Slayd və ekran videosunun öz səsi montaja daxil edilmir. Bir dərs üçün bir fon faylı seçilir.

## Dodaq hərəkətlərinin vaxtı

MP4 üçün **Dodaq hərəkətlərini yeni səsə uyğunlaşdır** seçimini aktiv edin. Əvvəlcə **Avtomatik** ilə qısa bir cümlə hazırlayın. Proqram hər kadr üçün səsin uyğun hissəsini hesablayır. Uzun videonun hissələri birləşəndə də model növbəti hissənin başlanğıcını eşidir.

- Ağız səsdən əvvəl açılırsa, **40 ms daha gec** seçin.
- Söz başlayandan sonra açılırsa, **40 ms daha tez** seçin.

Bir addım bir kadra uyğundur. Hər iki istiqamətdə 200 ms-ə qədər düzəliş edə bilərsiniz. Düzəliş yalnız ağız hərəkətinə aiddir. Eyni səslə bir neçə variantı müqayisə etmək üçün əvvəlcə WAV hazırlayın və hər sınaqda **Nəticələr** bölməsindən **Bu səslə video hazırla** seçin.

## Səs və görüntü necə hazırlanır?

- [LocalDoc](https://huggingface.co/LocalDoc/omnivoice-azerbaijani) Azərbaycan dilində mətn üçün standart seçimdir. [OmniVoice](https://github.com/k2-fsa/OmniVoice) nümunənin səs xüsusiyyətlərini çıxarır və eyni profilin gələcək dərsləri üçün saxlayır. Hər müəllim üçün modeli yenidən təlim keçməyə ehtiyac yoxdur.
- Uzun mətn cümlələr üzrə hissələrə ayrılır. Sadə rəqəmlər, onluq kəsrlər, sıra sayları, faizlər və bəzi ölçü vahidləri oxunuşa çevrilir. Məsələn, `20 m/s` ifadəsi “saniyədə iyirmi metr” kimi oxunur. Tarixləri, düsturları və ixtisarları sözlə yazın. Hədd 30 000 simvoldur. Sürət 0,75–1,25 aralığında dəyişir.
- [FaceFusion 3.9.2](https://github.com/facefusion/facefusion/tree/decc6c9d8f8e014878624452c6e8fe208726b4ec) dodaq hərəkətlərini uyğunlaşdırır və istəyə görə üzü dəyişir. [FFmpeg](https://ffmpeg.org/) səs və görüntünü birləşdirir. Nəticə H.264/AAC MP4 kimi saxlanır.
- Emal eyni anda bir dərs üçün aparılır. Yerli rejimdə **Dayandır** əmri yarımçıq nəticəni ləğv edir. CPU-da qısa videoya dəqiqələr sərf oluna bilər. Uzun dərsi əvvəlcə hissələrə bölmək məsləhətdir.

## Məxfilik və istifadə şərtləri

Proqram `127.0.0.1` ünvanında işləyir. Quraşdırma zamanı proqram paketləri və modellər internetdən endirilir. Yerli standart səs və üz emalı üçün müəllimin materiallarını buluda yükləmək lazım deyil. Əlavə çoxdilli model ilk istifadədə internet tələb edə bilər. VoiceStudio-nun öz parametrlərini ayrıca yoxlayın.

Nümunə, onun mətni, səs xüsusiyyətləri və video [şəxsi məlumat qovluğunda](docs/SETUP.md) saxlanılır. Fayllar ayrıca şifrələnmir. Paylaşılan kompüterdə profilinizi mühafizə edin. **Profili sil** əmri hazır nəticələri silmir. Onları **Nəticələr** bölməsindən ayrıca silin. Endirdiyiniz nüsxələr ayrıca qalır.

Yalnız öz materiallarınızdan və ya açıq razılıq aldığınız şəxsin materiallarından istifadə edin. Nəticədə AI istifadəsini qeyd edin. Səsin, tələffüzün, üzün və dodaqların eyniliyinə zəmanət verilmir. Üz görünməyəndə bəzi kadrlar dəyişməz qala bilər. Dərsi paylaşmazdan əvvəl yoxlayın.

İnterfeysin Inter şrifti [SIL OFL 1.1](static/Inter-OFL.txt) ilə verilir. Bu repodakı orijinal kod [MIT](LICENSE) ilə verilir. Üçüncü tərəf kodu və çəkiləri ayrıca endirilir. [LocalDoc və baza modelinin şərtləri](https://huggingface.co/LocalDoc/omnivoice-azerbaijani#license) qeyri-kommersiya istifadəsini nəzərdə tutur. [FaceFusion və ayrı-ayrı modellərin lisenziyaları](https://docs.facefusion.io/introduction/licenses) fərqlidir. Ödənişli kurs və monetizasiya üçün hüquqları ayrıca yoxlayın.

**[Quraşdırma və problemlərin həlli](docs/SETUP.md) · [Lokal testlər](docs/TESTS.md)**
