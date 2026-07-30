# Yerel DNS "Sinkhole" (Mini Pi-hole)

Ağınızdaki cihazlardan (bilgisayar, akıllı telefon, Smart TV vb.) gelen alan adı (DNS) isteklerini UDP portu üzerinden dinleyen, kara listedeki reklam ağları, izleyiciler (telemetry) ve zararlı siteler için `0.0.0.0` sahte IP yanıtı dönerek erişimi ağ seviyesinde kesen **Mini Pi-hole DNS Sunucusu ve Web Kontrol Paneli**.

![Mini Pi-hole Dashboard](web/static/index.html)

---

## 📚 Neler Öğretir & Ağ Kavramları

### 1. UDP Trafiğinin Yönetimi (Port 53)
DNS protokolü, hızlı ve bağlantısız (connectionless) yapısı nedeniyle varsayılan olarak **UDP (User Datagram Protocol)** 53 numaralı portu kullanır. Bu projede Python `asyncio.DatagramProtocol` kullanılarak:
- İstemcilerden gelen ham UDP datagram paketleri yakalanır.
- DNS başlık (Header) ve sorgu (Question) bölümleri ayrıştırılır.
- Yanıtlar doğrudan istemcinin ip:port adresine UDP soketi ile gönderilir.

### 2. DNS Kayıt Tipleri ve Sinkhole Mantığı
Bir cihaz web sitesine girmek istediğinde DNS sunucusuna soru sorar:
- **`A` Kaydı**: Alan adının IPv4 karşılığını ister (ör. `google.com -> 142.250.185.78`).
- **`AAAA` Kaydı**: Alan adının IPv6 karşılığını ister.
- **`CNAME` Kaydı**: Bir alan adının başka bir alan adına yönlendirildiği takma adı temsil eder.

#### ⬛ Sinkhole Engelleme Mekanizması:
1. İstemci `ads.doubleclick.net` alan adını sorar.
2. Mini Pi-hole, alan adını **Kara Liste (Blocklist)** veri yapısında arar.
3. Eğer domain listede varsa:
   - Gerçek IP yerine sahte bir adres olan **`0.0.0.0`** (veya IPv6 için `::`) yanıtı döndürülür.
   - İstemci `0.0.0.0` adresine bağlanamayacağı için reklam veya takipçi istemi saniyeler içinde ağ seviyesinde engellenmiş olur.
4. Eğer domain temizse:
   - İstek **Upstream DNS** sunucusuna (Cloudflare `1.1.1.1` veya Google `8.8.8.8`) iletilir ve gelen orijinal IP yanıtı istemciye ulaştırılır.

---

## 🏗️ Proje Mimarisi

```
                                +-----------------------------+
                                |      İstemci Cihazlar       |
                                | (PC, Mobil, Smart TV vb.)   |
                                +--------------+--------------+
                                               |
                                        DNS İsteği (UDP:53/5353)
                                               v
+-----------------------------------------------------------------------------------+
| Mini Pi-hole DNS Engine                                                           |
|                                                                                   |
|  +--------------------+    Domain Kontrolü    +--------------------------------+  |
|  |  UDP Listener      | --------------------> | Blocklist Manager              |  |
|  |  (dnslib parser)   |                       | (StevenBlack hosts + Custom)   |  |
|  +---------+----------+                       +---------------+----------------+  |
|            |                                                  |                   |
|            |                              +-------------------+-------------------+
|            |                              |                                       |
|            v                              v                                       v
|   [ENGEL LİSTESİNDE VAR]        [BEYAZ LİSTEDE / İZİNLİ]             [İSTATİSTİK & LOG]
|   - Yanıt: 0.0.0.0              - Upstream Forwarding               - SQLite Kaydı
|   - TTL: 300s                     (1.1.1.1 / 8.8.8.8)                 - Real-time Dashboard
|                                                                                   |
+-----------------------------------------------------------------------------------+
                                            |
                                            v
                               +-------------------------+
                               |   FastAPI REST API &    |
                               |   Modern Web Dashboard  |
                               +-------------------------+
```

---

## 🛠️ Kurulum ve Çalıştırma

### Gereksinimler
- Python 3.10+
- `dig` veya `nslookup` (Test aracı)

### 1. Yerel Ortamda Çalıştırma

```bash
# Bağımlılıkları yükleyin
pip install -r requirements.txt

# DNS Sunucu ve Web Dashboard'u Başlatın (Port 5353 & 8053)
python3 main.py --dns-port 5353 --web-port 8053 --sync-lists
```

Web Kontrol Paneline erişmek için tarayıcınızda açın:
👉 **`http://localhost:8053`**

### 2. Standart DNS Portunda (Port 53) Çalıştırma (`sudo`)
Linux sistemlerde 1024'ün altındaki portları dinlemek `sudo` gerektirir:

```bash
sudo ./venv/bin/python3 main.py --dns-port 53 --web-port 80
```

### 3. Docker Compose ile Çalıştırma
```bash
docker-compose up -d --build
```

---

## 🧪 Test Etme (`dig` ve `nslookup`)

Geliştirme portunda (5353) çalışan DNS Sinkhole sunucunuzu test etmek için aşağıdaki komutları kullanabilirsiniz:

### 1. Engellenen Bir Alan Adını Sorgulama (Beklenen Yanıt: `0.0.0.0`)
```bash
dig @127.0.0.1 -p 5353 ads.doubleclick.net
```
**Çıktı Örneği:**
```text
;; ANSWER SECTION:
ads.doubleclick.net.	300	IN	A	0.0.0.0
```

### 2. İzin Verilen Bir Alan Adını Sorgulama (Beklenen Yanıt: Orijinal IP)
```bash
dig @127.0.0.1 -p 5353 google.com
```
**Çıktı Örneği:**
```text
;; ANSWER SECTION:
google.com.		258	IN	A	142.250.185.78
```

### 3. Otomatik Unit Testleri Çalıştırma
```bash
pytest tests/test_dns_sinkhole.py -v
```

---

## 📊 Web Dashboard Özellikleri

- **Canlı Metrikler**: Toplam sorgu, engellenen sorgu sayısı ve engelleme yüzdesi.
- **Trafik & Dağılım Grafikleri**: Chart.js ile sorgu durum dağılımı ve en çok engellenen 10 reklam/izleyici sitesi.
- **Canlı Sorgu Log Akışı**: Tüm DNS sorgularının zamanı, istemci IP'si, sorgulanan domain, tip (A/AAAA) ve yanıt süreleri.
- **Alan Adı Simülatörü**: İstediğiniz bir alan adının Sinkhole tarafından nasıl işleneceğini test etme ekranı.
- **Özel Kural Yöneticisi**: Arayüz üzerinden tek tıkla özel Kara Liste veya Beyaz Liste kuralı ekleme ve silme.
- **Kara Liste Güncelleme**: StevenBlack ve AdAway güncel engelleme listelerini tek tıkla internetten çekme.

---

## 📁 Proje Yapısı

```text
dns-sinkhole/
├── api/
│   └── api_server.py        # FastAPI REST API endpoints
├── core/
│   ├── database.py          # SQLite log kaydı ve metrik sorguları
│   └── dns_server.py        # Asyncio UDP DNS Server & Protocol
├── services/
│   └── blocklist_manager.py # Kara/Beyaz liste yönetimi & parser
├── web/
│   └── static/
│       ├── index.html       # Web Kontrol Paneli HTML
│       ├── style.css        # Dark Glassmorphic CSS teması
│       └── app.js           # Chart.js & Canlı API akışı JS
├── tests/
│   └── test_dns_sinkhole.py # Pytest unit testleri
├── config.py                # Konfigürasyon sabitleri
├── main.py                  # Giriş noktası (DNS + Web server runner)
├── Dockerfile               # Docker imajı
├── docker-compose.yml       # Container orchestration
└── requirements.txt         # Python bağımlılıkları
```
