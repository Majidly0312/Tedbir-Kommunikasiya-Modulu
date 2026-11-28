# Tədbir Kommunikasiya Modulu (TKM)

**Versiya:** 1.0.1  
**Dil:** Azərbaycan dili  
**İstifadə məqsədi:** Azərbaycanda tədbir komandalarının qapalı lokal şəbəkədə operativ əlaqəsi və gündəlik əməliyyatlarının koordinasiyası.

TKM tədbir heyətinin eyni Wi-Fi şəbəkəsində və ya mobil hotspot üzərindən mesajlaşması, sürətli əmrlər göndərməsi, sifarişləri izləməsi və fasilə sorğularını idarə etməsi üçün hazırlanmış yüngül lokal veb tətbiqidir. Tətbiqin işləməsi zamanı brauzerdən internet bağlantısı tələb olunmur.

## İmkanlar

- PIN kodu ilə giriş.
- Üç rol: İdarəçi, Aparıcı və Nəzarətçi.
- Ümumi çat: normal, vacib və təcili mesajlar.
- Kateqoriyalara ayrılmış sürətli əmrlər və fərdi düymələr.
- Su, çay, qəhvə və kömək sifarişlərinin statusla izlənməsi.
- Fasilə sorğusu və idarəçi tərəfindən təsdiq/rədd.
- İstifadəçinin PIN kodunu dəyişməsi.
- İdarəetmə paneli: göstəricilər, hesablar, aktiv sessiyalar, sifarişlər, fasilələr və fərdi düymələr.
- Hesabların aktiv/deaktiv edilməsi, PIN-in sıfırlanması və sessiyaların uzaqdan bağlanması.
- Mobil və kompüter ekranlarına uyğun interfeys.
- Yeni mesajlar üçün `bip.mp3` səs siqnalı; səsi açıb-söndürmək mümkündür.
- Xarici CDN və brauzer kitabxanası asılılığı yoxdur; məlumatlar lokal HTTP sorğuları ilə yenilənir.

## Tələblər

- Python 3.10 və ya daha yeni.
- Lokal Wi-Fi şəbəkəsi və ya mobil hotspot.
- Paketləri ilk dəfə quraşdırmaq üçün internet bağlantısı (və ya əvvəlcədən yüklənmiş Python paketləri).

## Quraşdırma və başladılma

### Windows

`start_windows.bat` faylını başladın. Alternativ olaraq PowerShell-də:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

### Linux / macOS

```bash
chmod +x start_unix.sh
./start_unix.sh
```

Alternativ əl ilə quraşdırma:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Server standart olaraq `0.0.0.0:5000` ünvanında işləyir. Server kompüterində `http://127.0.0.1:5000` açın. Digər cihazlarda server kompüterinin lokal IP ünvanı ilə `http://SERVER-IP:5000` ünvanına daxil olun.

### Android hotspot ilə

1. Server olacaq Android telefona Termux quraşdırın.
2. Termux-da `pkg update` və `pkg install python` əmrlərini icra edin.
3. Layihəni telefona köçürün və layihə qovluğuna daxil olun.
4. `pip install -r requirements.txt` və `python app.py` icra edin.
5. Hotspot-u aktiv edin və digər cihazları ona qoşun.
6. Server telefonunun lokal IP ünvanını tapıb digər cihazların brauzerində `http://SERVER-IP:5000` açın.

Bəzi Android modelləri hotspot müştərilərinin host cihaza qoşulmasını bloklaya bilər. Tədbirdən əvvəl ən azı iki ayrı cihazla sınaq aparın; problem olarsa ayrıca Wi-Fi router istifadə edin.

## İlkin giriş məlumatları

| Rol | İstifadəçi adı | İlkin PIN |
|---|---|---|
| İdarəçi | `admin` | `1234` |
| Aparıcı | `aparici` | `1111` |

**Vacib:** İlk girişdən dərhal sonra hər iki PIN-i dəyişin. İdarəçi panelindən Nəzarətçi və digər hesabları yarada bilərsiniz. İstifadəçi adı 3–32 simvol; kiçik latın hərfləri, rəqəmlər, nöqtə, tire və alt xətdən ibarət olmalıdır. PIN 4–12 rəqəm olmalıdır.

## Məlumatların saxlanması və ehtiyat nüsxə

- Verilənlər bazası: `data/communication.db`
- Tətbiqin imza açarı: `data/.secret_key`
- Ehtiyat nüsxə üçün tətbiqi dayandırın və `data` qovluğunun surətini təhlükəsiz yerdə saxlayın.
- `data` qovluğunu silmək hesabları, mesajları, sifarişləri və fasilə tarixçəsini silir.
- `SECRET_KEY`, `HOST` və `PORT` mühit dəyişənləri ilə uyğun parametrləri təyin etmək mümkündür.

## Təhlükəsizlik qeydləri

- PIN-lər Werkzeug parol heşləməsi ilə saxlanılır.
- Server tərəfdə ayrıca sessiya qeydləri saxlanılır; hesab deaktiv ediləndə və ya idarəçi sessiyanı bağlayanda giriş ləğv olunur.
- Dinamik brauzer məzmunu təhlükəsiz DOM elementləri və `textContent` ilə göstərilir.
- Sessiya cookie-ləri `HttpOnly` və `SameSite=Lax` parametrləri ilə qurulur.
- Cavablara `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` və `Cache-Control` başlıqları əlavə edilir.
- Bu versiyada HTTPS/TLS və CSRF token müdafiəsi yoxdur. Tətbiq yalnız etibarlı, qapalı lokal tədbir şəbəkəsində işlədilməlidir. Açıq internetə çıxarmayın.
- Wi-Fi şəbəkəsinə girişə nəzarət edin, ilkin PIN-ləri dəyişin və server kompüterinin firewall-ını məhdudlaşdırın.

Daha ətraflı: [SECURITY.md](SECURITY.md).

## Layihə strukturu

```text
communication-hub/
├── app.py
├── requirements.txt
├── templates/
├── static/
├── data/                 # ilk işə düşəndə yaradılır
├── LICENSE
├── NOTICE
├── SECURITY.md
├── CONTRIBUTING.md
├── CHANGELOG.md
├── start_windows.bat
└── start_unix.sh
```

## Lisenziya

Bu layihə Apache License 2.0 şərtləri ilə yayımlanır. Tam mətn üçün [LICENSE](LICENSE) faylına baxın.

## GitHub üçün qısa təsvir

Azərbaycan dilində tədbir komandaları üçün lokal kommunikasiya və əməliyyat idarəetmə modulu. Canlı mesajlaşma, sürətli əmrlər, sifarişlərin izlənməsi, fasilə sorğuları və idarəçi paneli.

## Buraxılışın yoxlanması

Bu paketdə Python sintaksis yoxlaması və JavaScript fayllarının sintaksis yoxlaması aparılıb. Hazırlandığı mühitdə Flask/Werkzeug paketləri mövcud olmadığı və paket deposuna çıxış olmadığı üçün canlı Flask serveri və çoxcihazlı inteqrasiya sınağı icra edilməyib. İlk real tədbirdən əvvəl ayrıca kompüterdə və ən azı iki müştəri cihazında giriş, mesaj, sifariş, fasilə, rol icazələri və sessiyanın bağlanmasını yoxlayın.

## Mesaj səsi və telefon bildirişləri

- Yeni gələn mesajlar üçün `static/bip.mp3` səsləndirilir. Səs düyməsi ilə funksiyanı söndürmək/açmaq olar; seçim həmin cihazın brauzerində yadda saxlanır.
- Android və iPhone-da səsin işləməsi brauzerin media siyasətindən asılıdır. İlk dəfə səsi aktivləşdirmək üçün tətbiqdə **Səs: Açıq** düyməsinə toxunun və cihazın səs səviyyəsini yoxlayın.
- Bu buraxılış ekran sönülü və ya brauzer bağlanmış halda zəmanətli Push bildirişi göndərmir. Bunun üçün HTTPS, Push serveri və Service Worker lazımdır. iPhone-da əlavə olaraq TKM-in ana ekrana quraşdırılmış veb tətbiq kimi istifadəsi tələb oluna bilər. Hazırkı lokal HTTP şəbəkəsində bu funksiya zəmanətli deyil.
