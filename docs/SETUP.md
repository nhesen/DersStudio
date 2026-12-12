# DərsStudio-nun quraşdırılması

## Windows 10 və 11, 64 bit

1. Layihənin ZIP faylını tam açın. Qısa və yazmağa icazəniz olan qovluq seçin, məsələn `C:\DersStudio`. ZIP-in içindən başlatmayın.
2. İlk dəfə **`scripts\AI_Qur.cmd`** faylına iki dəfə klikləyin. Bu, əsas tətbiqi, Azərbaycan dili üçün səs modulunu və üz animasiyası üçün FaceFusion-u quraşdırıb proqramı açacaq. Standart modellər quraşdırma zamanı endirilir və SHA-256 ilə yoxlanılır. Model faylları təxminən 4,88 GB tutur. Python mühitləri və videonun emalı üçün əlavə boş yer saxlayın.
3. Növbəti dəfə **`Baslat.cmd`** kifayətdir. Yalnız hazır audio ilə montaj üçün də birbaşa bu faylı aça bilərsiniz.
4. Brauzer açılmasa, [127.0.0.1:8765](http://127.0.0.1:8765/) ünvanına keçin. İş bitənə qədər terminalı açıq saxlayın. Proqramı bağlamaq üçün terminalda `Ctrl+C` basın.

Quraşdırıcı mövcud 64 bit Python 3.12 və ya 3.11-dən istifadə edir. Heç biri yoxdursa, x64 Windows üçün [uv](https://github.com/astral-sh/uv/releases/tag/0.12.13) vasitəsilə Python 3.12-ni layihə qovluğuna endirir. `ffmpeg` və ya `ffprobe` tapılmasa, [FFmpeg 9.1 Essentials](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) yerli qovluğa endirilir. Arxivlər açılmadan əvvəl SHA-256 üzrə yoxlanılır. Daimi PATH dəyişikliyi edilmir.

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

Windows və Linux-da quraşdırıcı standart olaraq CPU paketlərindən istifadə edir. NVIDIA sürücüsü CUDA 12.8-i dəstəkləyirsə, səs modulu üçün `--voice --cuda` seçin. Bu seçim yalnız PyTorch-a aiddir. CPU-ya qayıtmaq üçün quraşdırıcını `--voice` ilə yenidən başladın. FaceFusion ayrıca CPU mühitində işləyir və xüsusən uzun videolarda ləng ola bilər. İlk sınağı bir neçə saniyəlik video ilə edin.

## Hansı fayllar hara yazılır?

- `.venv` əsas tətbiqin və əlavə səs modulunun Python mühitidir.
- `.tools/facefusion` daxilinə [FaceFusion 3.9.2](https://github.com/facefusion/facefusion/tree/decc6c9d8f8e014878624452c6e8fe208726b4ec) yoxlanmış arxivdən çıxarılır. Paketlər yalnız `.face-venv` daxilində quraşdırılır. Python 3.11 üçün NumPy 2.4.6 və SciPy 1.17.1 seçilir. Digər versiyalar həmin buraxılışdakı siyahıya uyğundur.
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

- **İnternet kəsildi.** Eyni əmri yenidən başladın. Yüklənmiş paketlər keşdə olduqca təkrar istifadə ediləcək. Model fayllarının yoxlanması üçün Windows-da `.\Baslat.cmd --full --setup-only`, Unix-də `bash start.sh --full --setup-only` işlədin. Qismən enmiş fayllar server imkan verdikdə qaldığı yerdən davam edir.
- **Port məşğuldur.** Açıq olan DərsStudio pəncərəsini yoxlayın və ya `--port 8766` seçin.
- **Windows-da Python və ya kitabxana açılmır.** Python 3.12 x64-ü [python.org](https://www.python.org/downloads/windows/) üzərindən quraşdırıb yenidən başladın. DLL xətalarında [Microsoft Visual C++ x64](https://aka.ms/vs/17/release/vc_redist.x64.exe) komponentini yoxlayın.
- **Qovluq köçürülüb və ya versiya uyğun gəlmir.** Proqramı dayandırın. Uyğun olmayan `.venv`, `.face-venv` və ya `.tools/facefusion` qovluğunun adını dəyişib lazım olan quraşdırmanı təkrar başladın. Sistem əvvəlki FaceFusion qovluğunu özbaşına silmir.
