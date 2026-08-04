# Enterprise Sales & Transaction Consultation Platform 💼📊

Kurumsal düzeyde alım-satım işlemlerini, fizibilite analizlerini ve satış danışmanlığı süreçlerini değerlendiren, ağırlıklı puanlama ve otomatik SMTP e-posta bildirim sistemine sahip Flask tabanlı yönetim platformu.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0-000000?style=for-the-badge&logo=flask&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/ORM-SQLAlchemy-red?style=for-the-badge)
![Bootstrap 5](https://img.shields.io/badge/UI-Bootstrap%205-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)

---

## 📌 İş Mantığı ve Mimari (Business Logic)

**Sales Consultation Platform**, finans ve ticaret danışmanlarının alım/satım projelerini belirli risk ve uyumluluk kriterlerine göre puanlamalarını sağlar. Her değerlendirme şablonu (Template) farklı kategorilerdeki (Finans, Hukuk, Pazar, Risk, Lojistik) ağırlıklı alanlardan oluşur.

Değerlendirme sonucunda hesaplanan genel skor belirlenen kritik eşiği (örneğin `%60`) aştığında, sistem otomatik olarak **SMTP e-posta servisi** üzerinden ilgili yöneticilere ve paydaşlara bilgilendirme raporu gönderir.

```text
[ Danışman / Analist ] ──> 📋 Değerlendirme Formu Doldurma
                                  │
                                  ▼
[ Puanlama Motoru ]    ──> ⚖️ Kategori Ağırlıklı Skor Hesabı (%0 - %100)
                                  │
                                  ▼
[ Eşik Kontrolü ]      ──> 🚨 Skor >= %60 ise SMTP Otomatik E-Posta Bildirimi
                                  │
                                  ▼
[ Denetim Günlüğü ]    ──> 📜 Audit Log Kaydı (Kim, Ne Zaman, Hangi Değişikliği Yaptı)
```

---

## ✨ Öne Çıkan Kurumsal Özellikler

- 🔐 **Rol Tabanlı Erişim Kontrolü (RBAC):** Yönetici (Admin), Danışman (Consultant) ve İzleyici (Viewer) rol yetkilendirmeleri.
- 📋 **Dinamik Şablon ve Kriter Yönetimi:** Değerlendirme formlarına özel alanlar, açıklamalar ve ağırlık kat sayıları atama.
- 📧 **Otomatik E-Posta Tetikleyici (SMTP Service):** Eşik değerini geçen başarılı veya riskli raporlar için anlık e-posta bildirimleri.
- 📜 **Kurumsal Denetim İzi (Audit Logging):** Sistemdeki her veri değişikliğinin ve oturum hareketinin geriye dönük izlenebilirliği.
- 📊 **Yönetici Analiz Paneli:** Alım/Satım oranları, risk dağılım grafikleri ve süreç performans metrikleri.

---

## 🛠️ Teknik Özellikler ve Kütüphaneler

- **Backend Framework:** Flask 3.0
- **Veri Tabanı & ORM:** Flask-SQLAlchemy (SQLite / PostgreSQL uyumlu)
- **Oturum & Kimlik Yönetimi:** Flask-Login, Flask-Bcrypt
- **E-Posta Servisi:** Python `smtplib`, `email.mime` (Gmail / Kurumsal SMTP Desteği)
- **Arayüz (UI):** Bootstrap 5, FontAwesome, Chart.js

---

## ⚙️ Ortam Değişkenleri (`.env`)

Uygulama hassas ayarları `.env` üzerinden okur. `.env.example` şablonunu kopyalayarak kendi ortamınızı oluşturabilirsiniz:

```env
SECRET_KEY=your-super-secret-key-change-in-production
DATABASE_URL=sqlite:///consultation.db

# SMTP E-Posta Ayarları
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=True
MAIL_USERNAME=sizin_epostaniz@example.com
MAIL_PASSWORD=smtp_uygulama_sifreniz

# Otomatik E-Posta Bildirim Eşiği (%)
SCORE_THRESHOLD=60

# Varsayılan Yönetici Bilgileri
ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123
ADMIN_EMAIL=admin@example.com
```

---

## 🚀 Kurulum ve Çalıştırma Yönergeleri

### 1. Depoyu Klonlayın
```bash
git clone https://github.com/MehmetToprakKazan/sales-consultation-platform.git
cd sales-consultation-platform
```

### 2. Sanal Ortam Oluşturun ve Aktifleştirin
- **Windows:**
  ```bash
  python -m venv venv
  venv\Scripts\activate
  ```
- **macOS / Linux:**
  ```bash
  python3 -m venv venv
  source venv/bin/activate
  ```

### 3. Bağımlılıkları Yükleyin
```bash
pip install -r requirements.txt
```

### 4. Yapılandırma Dosyasını Hazırlayın
```bash
cp .env.example .env
```

### 5. Uygulamayı Başlatın
```bash
python app.py
```
Sunucu başlatıldığında **`http://127.0.0.1:5000`** adresinden giriş yapabilirsiniz. İlk çalıştırmada varsayılan yönetici hesabı (`admin` / `admin123`) ve örnek şablonlar otomatik olarak oluşturulacaktır.

---

## 📂 Proje Yapısı

```text
sales-consultation-platform/
├── app.py                  # Uygulama fabrikası ve veri tabanı tohumlama (Seeding)
├── email_service.py        # SMTP e-posta gönderim ve şablon oluşturma modülü
├── audit_helpers.py        # Kurumsal denetim (Audit log) işleyicisi
├── models/                 # SQLAlchemy veri modelleri (User, Report, Template vb.)
├── routes/                 # Blueprint rotaları (Auth, Admin, Reports, API)
├── templates/              # Jinja2 HTML şablonları
├── static/                 # CSS, JavaScript ve grafikler
├── .env.example            # Güvenli ortam değişkenleri şablonu
├── .gitignore              # Sürüm kontrolü dışı dosyalar
├── requirements.txt        # Bağımlılık listesi
└── README.md               # Kurumsal dokümantasyon
```

---

## 📝 Lisans

Bu proje [MIT](LICENSE) lisansı altında sunulmaktadır.
