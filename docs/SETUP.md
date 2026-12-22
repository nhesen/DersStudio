# DərsStudio-nun quraşdırılması

**Kaggle GPU** istifadə edəcəksinizsə, [bu təlimatla](KAGGLE.md) başlayın. Aşağıdakı tam quraşdırma kompüterdə yerli AI emalı üçündür.

## Windows 10 və 11, 64 bit

1. Layihənin ZIP faylını tam açın. Qısa və yazmağa icazəniz olan qovluq seçin, məsələn `C:\DersStudio`. ZIP-in içindən başlatmayın.
2. İlk dəfə **`scripts\AI_Qur.cmd`** faylına iki dəfə klikləyin. Bu, əsas tətbiqi, Azərbaycan dili üçün səs modulunu və üz animasiyası üçün FaceFusion-u quraşdırıb proqramı açacaq. Standart modellər quraşdırma zamanı endirilir və SHA-256 ilə yoxlanılır. Model faylları təxminən 4,88 GB tutur. Python mühitləri və videonun emalı üçün əlavə boş yer saxlayın.
3. Növbəti dəfə **`Baslat.cmd`** kifayətdir. Yalnız hazır audio ilə montaj üçün də birbaşa bu faylı aça bilərsiniz.
4. Brauzer açılmasa, [127.0.0.1:8765](http://127.0.0.1:8765/) ünvanına keçin. İş bitənə qədər terminalı açıq saxlayın. Proqramı bağlamaq üçün terminalda `Ctrl+C` basın.

Quraşdırıcı mövcud 64 bit Python 3.12 və ya 3.11-dən istifadə edir. Heç biri yoxdursa, x64 Windows üçün [uv](https://github.com/astral-sh/uv/releases/tag/0.12.13) vasitəsilə Python 3.12-ni layihə qovluğuna endirir. `ffmpeg` və ya `ffprobe` tapılmasa, [FFmpeg 9.1 Essentials](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) yerli qovluğa endirilir. Arxivlər açılmadan əvvəl SHA-256 üzrə yoxlanılır. Daimi PATH dəyişikliyi edilmir.

<a id="rtx"></a>
## Yaddaşı məhdud NVIDIA kartında yerli sınaq

1. Layihəni ayrıca qısa qovluğa tam açın. Əvvəldən işləyən Kaggle studiyasının fayllarını dəyişməyin. İlk dəfə model və proqramların yüklənməsi üçün internet lazımdır. Diskdə paketlər və müvəqqəti fayllar üçün təxminən 25 GB boş yer saxlamaq məsləhətdir.
2. İstifadəsinə razılıq verilmiş səs və avatar videosu olan `DersStudio_Profil.zip` faylı `RTX_Sina.cmd` ilə yanaşı olmalıdır. İctimai repositoriyada şəxsi profil yoxdur. Profil yaratmaq üçün adi Studiyada **Profillər → Profil ZIP** seçin. Video əlavə edilmiş profil istifadə edin.
3. **RTX_Sina.cmd** faylını açın. İlkin proqramlar qurulandan sonra **1** yazıb **Enter** basın. Proqram NVIDIA sürücüsünü və profili yoxlayır, əvvəlcə səsi yaradır, sonra FaceFusion ilə dodaqları uyğunlaşdırır. Model faylları ilk istifadədə ayrıca endirilir. Terminalı bağlamayın.
4. Sınağın nəticələri `Netice` daxilində hər dəfə yeni qovluqda saxlanılır. `Ses.wav` ayrıca dinlənə bilər. `Ders.mp4` yalnız görüntü və səsin oxunması yoxlanandan sonra görünür. `Vaxt.txt` səs və video üçün hazırlığı, emalı və sınaq müddətini saniyələrlə göstərir. Menyudan əvvəlki ilkin proqram quraşdırması bu ölçüyə daxil deyil.
5. Öz mətninizi daxil etmək üçün **RTX_Sina.cmd** faylını yenidən açın və **2** seçin. Profil `%LOCALAPPDATA%\DersStudio-RTX` qovluğuna köçürülür. [Studiya](http://127.0.0.1:8766/?local=mp4#studio) **Bu kompüter** və **MP4** seçimləri ilə açılır. Müəllim profilini yoxlayın, mətni yazın, icazəni təsdiqləyin və **Video hazırla** basın. Hazır videolar **Nəticələr** bölməsindədir. Profili **Profillər** bölməsindən silə bilərsiniz. Növbəti dəfə **2** seçsəniz, paketdəki profil yenidən əlavə oluna bilər.

Səs modelinin əsas hissəsi GPU-da, səs kodeki CPU-da işləyir. Səs prosesi bitəndən sonra üz emalı başlayır. Video ölçüsü üfüqi kadrda ən çox 1280×720, şaquli kadrda 720×1280 olur. Dodaq sinxronu ən çox 12 saniyəlik hissələrə bölünür. CUDA sınağının uğurlu olması modelin 4 GB-a sığacağına zəmanət vermir. Səs üçün GPU yaddaşı çatmasa, ilk sınaqda yalnız səsi CPU-da təkrar yaratmaq təklif olunur. Video üçün yenə CUDA tələb olunur. Video alınmasa, hazır WAV faylı qovluqda qalır.

Quraşdırma yarımçıq dayansa, eyni qovluqda **RTX_Sina.cmd** faylını təkrar açın. Hazır modellər yenidən endirilmir. Yerli sınaq Kaggle sessiyasını idarə etmir. Profil ZIP-ni, `Netice` qovluğunu və yerli proqram məlumatlarını məxfi saxlayın.

## macOS və Linux

64 bit Python 3.12 və ya 3.11, `venv`, `curl`, `ffmpeg` və `ffprobe` lazımdır. macOS-da Homebrew ilə `brew install python@3.12 ffmpeg` istifadə edə bilərsiniz. Ubuntu 24.04-də `sudo apt install python3.12-venv ffmpeg curl` kifayətdir. Digər distributivlərdə paket adları fərqlənə bilər. Layihənin kök qovluğunda terminal açın.

```bash
bash start.sh --full
```

Sonrakı açılışlarda `bash start.sh` işlədin. Apple Silicon-da səs modulu uyğun PyTorch mövcud olduqda MPS-dən istifadə edir. Intel Mac üçün seçilmiş PyTorch versiyasının uyğun paketləri olmaya bilər. Bu halda əsas montaj və hazır audio ilə başlayın.

## Ayrı modullar və seçimlər

| Məqsəd | Windows PowerShell | macOS / Linux |
|---|---|---|
| Əsas interfeys, hazır audio və montaj | `.\Baslat.cmd` | `bash start.sh` |
| Yalnız səs modulunu əlavə etmək | `.\Baslat.cmd --voice` | `bash start.sh --voice` |
| Yalnız üz modullarını əlavə etmək | `.\Baslat.cmd --face` | `bash start.sh --face` |
| Hər ikisini əlavə etmək | `.\Baslat.cmd --full` | `bash start.sh --full` |
| Açmadan quraşdırmaq | `.\Baslat.cmd --full --setup-only` | `bash start.sh --full --setup-only` |
| Brauzeri avtomatik açmadan başqa portda başlatmaq | `.\Baslat.cmd --port 8766 --no-browser` | `bash start.sh --port 8766 --no-browser` |

## NVIDIA GPU

Windows və Linux x64-də standart quraşdırma CPU üçündür. CUDA 12.8-i dəstəkləyən NVIDIA sürücüsü və uyğun videokartınız varsa, əvvəlcə proqramı bağlayın. Windows-da **`scripts\GPU_Qur.cmd`** faylını açın. Linux-da **`bash start.sh --full --cuda`** işlədin. CUDA kitabxanaları üçün əlavə disk sahəsi lazımdır. Sonrakı açılışlarda adi `Baslat.cmd` və ya `bash start.sh` kifayətdir.

| Hansı hissə GPU-da işləsin? | Windows PowerShell | Linux |
|---|---|---|
| Səs və üz emalı | `.\Baslat.cmd --full --cuda` | `bash start.sh --full --cuda` |
| Yalnız səs modulunu dəyiş | `.\Baslat.cmd --voice --cuda` | `bash start.sh --voice --cuda` |
| Yalnız üz modulunu dəyiş | `.\Baslat.cmd --face --cuda` | `bash start.sh --face --cuda` |

Səs quraşdırıcısı PyTorch ilə kiçik CUDA hesablaması aparır. FaceFusion üçün [ONNX Runtime](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html) ayrıca yoxlanılır. Bu yoxlama və model fayllarının təsdiqi uğurla bitəndə [CUDA rejimi](https://docs.facefusion.io/usage/cli-arguments/execution) yadda saxlanılır. Səs mərhələsində aktiv cihaz göstərilir. Üz emalı üçün seçilən rejimi **Quraşdırma** bölməsində yoxlayın. MP4 yığılması və H.264 kodlaşdırması CPU-da qalır.

Əvvəlcə qısa mətnlə sınayın. CUDA sınağı uğurlu olsa belə, böyük model üçün videoyaddaş kifayət etməyə bilər. CPU-ya qayıtmaq üçün eyni quraşdırma əmrindən `--cuda` seçimini çıxarın. Windows-da hər iki modulu CPU-ya qaytarmaq üçün `scripts\AI_Qur.cmd` işlədə bilərsiniz.

## Hansı fayllar hara yazılır?

- `.venv` əsas tətbiqin və əlavə səs modulunun Python mühitidir.
- `.tools/facefusion` daxilinə [FaceFusion 3.9.2](https://github.com/facefusion/facefusion/tree/decc6c9d8f8e014878624452c6e8fe208726b4ec) yoxlanmış arxivdən çıxarılır. CPU paketləri `.face-venv`, CUDA 12 paketləri isə `.face-cuda-venv` daxilindədir. GPU versiyası üçün həmin buraxılışın [CUDA 12 seçiminə](https://github.com/facefusion/facefusion/blob/decc6c9d8f8e014878624452c6e8fe208726b4ec/facefusion/installer.py) uyğun `onnxruntime-gpu==1.24.4` işlədilir. Python 3.11 üçün NumPy 2.4.6 və SciPy 1.17.1 seçilir.
- [LocalDoc](https://huggingface.co/LocalDoc/omnivoice-azerbaijani) və [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) üçün standart Azərbaycan dili modeli və [səs tokenizer-i](https://huggingface.co/eustlb/higgs-audio-v2-tokenizer) `.tools/localdoc` qovluğuna endirilir. Əlavə çoxdilli OmniVoice ilk istifadədə Hugging Face keşinə, FaceFusion modelləri isə quraşdırma zamanı `.tools/facefusion/.assets/models` qovluğuna yazılır. Lisenziya şərtləri modelə görə dəyişir. İstinad olaraq [FaceFusion model lisenziyalarına](https://docs.facefusion.io/introduction/licenses) baxın. LocalDoc və OmniVoice çəkiləri qeyri-kommersiya istifadəsi üçündür.
- Şəxsi profillər və nəticələr Windows-da `%LOCALAPPDATA%\DersStudio`, macOS-da `~/Library/Application Support/DersStudio`, Linux-da `~/.local/share/DersStudio` daxilindədir. Yalnız özünüzə aid və ya açıq icazə aldığınız səs və görüntünü istifadə edin. Bu qovluqları paylaşmayın.

## Mövcud quraşdırmanı istifadə etmək

FaceFusion prosesi işləyərkən model axtarışı üçün şəbəkəyə çıxmır. Kənar FaceFusion quraşdırmasında `scripts/face-files.json` siyahısındakı fayllar əvvəlcədən `.assets/models` qovluğunda olmalıdır. Əvvəlcədən ayrıca quraşdırılmış modullar üçün aşağıdakı mühit dəyişənlərini proqramı açacağınız terminalda təyin edin. Sonra `Baslat.cmd` və ya `bash start.sh` işlədin. Bu halda `--full` işlətməyə ehtiyac yoxdur.

| Dəyişən | Dəyər |
|---|---|
| `DERS_FACE_DIR` | `facefusion.py` olan qovluğun tam yolu |
| `DERS_FACE_PYTHON` | FaceFusion mühitindəki Python proqramının tam yolu |
| `DERS_VOICE_PYTHON` | `requirements-voice.txt` paketləri olan Python proqramının tam yolu |
| `DERS_LOCALDOC_MODEL`, `DERS_OMNIVOICE_MODEL` | Uyğun modelin tam yerli qovluğu və ya Hugging Face identifikatoru |
| `DERS_VS_PORT`, `DERS_VS_KEY` | Ayrıca VoiceStudio tətbiqinin portu (standart 3900) və tələb edilərsə yerli API açarı |
| `DERS_HOME` | Profil və nəticələr üçün şəxsi qovluq. Git qovluğundan kənarda saxlayın. |

## Çətinlik yaranarsa

- **İnternet kəsildi.** Eyni əmri yenidən başladın. GPU istifadə edirsinizsə, `--cuda` seçimini saxlayın. Qismən enmiş fayllar server imkan verdikdə qaldığı yerdən davam edir. İnterfeys çatışmayan faylları və ölçüləri yoxlayır. SHA-256 yoxlamasını təkrarlamaq üçün quraşdırma əmrinə `--setup-only` əlavə edin.
- **Port məşğuldur.** Açıq olan DərsStudio pəncərəsini yoxlayın. Portu başqa proqram tutubsa, `--port 8766` seçin. Eyni məlumat qovluğu ilə iki DərsStudio nüsxəsi işləmir. Ayrı nüsxə üçün həm başqa port, həm də ayrıca `DERS_HOME` qovluğu seçin.
- **Windows-da Python və ya kitabxana açılmır.** Python 3.12 x64-ü [python.org](https://www.python.org/downloads/windows/) üzərindən quraşdırıb yenidən başladın. DLL xətalarında [Microsoft Visual C++ x64](https://aka.ms/vs/17/release/vc_redist.x64.exe) komponentini yoxlayın.
- **Qovluq köçürülüb və ya versiya uyğun gəlmir.** Proqramı dayandırın. Uyğun olmayan `.venv`, `.face-venv` və ya `.tools/facefusion` qovluğunun adını dəyişib lazım olan quraşdırmanı təkrar başladın. Sistem əvvəlki FaceFusion qovluğunu özbaşına silmir.
