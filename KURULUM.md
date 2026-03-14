# 📋 İş Sunum Takip — Kurulum & Dağıtım Rehberi

## Adım 1: Google Cloud Service Account Oluştur

1. **Google Cloud Console**'a git: https://console.cloud.google.com/
2. Yeni proje oluştur (veya mevcut projeyi seç)
3. **APIs & Services > Library** bölümünden şu API'leri etkinleştir:
   - **Google Sheets API**
   - **Google Drive API**
4. **IAM & Admin > Service Accounts** bölümüne git
5. **"+ CREATE SERVICE ACCOUNT"** butonuna tıkla
6. İsim ver (örn: `is-takip-app`) ve oluştur
7. Oluşturduğun service account'a tıkla → **Keys** sekmesi → **Add Key > Create new key > JSON**
8. İndirilen `.json` dosyasını sakla (bu dosyadaki bilgiler `secrets.toml`'a girecek)

## Adım 2: Google Sheets Dosyası Oluştur

1. Google Drive'da yeni bir **Google Sheets** dosyası oluştur
2. Dosya adını **"İş Takip"** koy (veya istediğin ismi koy, `secrets.toml`'da aynısını yazacaksın)
3. Dosyayı **service account email'i ile paylaş**:
   - Paylaş butonuna tıkla
   - İndirdiğin JSON'daki `client_email` değerini yapıştır (örn: `is-takip-app@proje-id.iam.gserviceaccount.com`)
   - **Düzenleyici (Editor)** yetkisi ver
4. Sheets dosyası otomatik olarak "contacts", "notlar", "hatirlatmalar" sayfalarını oluşturacak

## Adım 3: Secrets Dosyasını Hazırla

### Lokal çalıştırma için:
`.streamlit/secrets.toml.example` dosyasını `.streamlit/secrets.toml` olarak kopyala ve JSON'daki bilgileri doldur:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

JSON dosyasından `secrets.toml`'a eşleştirme:
| JSON alanı | secrets.toml alanı |
|---|---|
| `project_id` | `project_id` |
| `private_key_id` | `private_key_id` |
| `private_key` | `private_key` |
| `client_email` | `client_email` |
| `client_id` | `client_id` |
| `client_x509_cert_url` | `client_x509_cert_url` |

## Adım 4: Lokal Test

```bash
# Sanal ortam oluştur
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate  # Mac/Linux

# Bağımlılıkları yükle
pip install -r requirements.txt

# Uygulamayı çalıştır
streamlit run app.py
```

## Adım 5: GitHub'a Yükle

```bash
git init
git add .
git commit -m "İş Sunum Takip uygulaması"
git remote add origin https://github.com/KULLANICI_ADIN/is-takip.git
git push -u origin main
```

## Adım 6: Streamlit Cloud'a Deploy Et

1. https://share.streamlit.io adresine git
2. GitHub hesabınla giriş yap
3. **"New app"** butonuna tıkla
4. Repository'ni seç → `main` branch → `app.py`
5. **Advanced settings** bölümünde **Secrets** kısmına `.streamlit/secrets.toml` içeriğini yapıştır
6. **Deploy** butonuna bas!

Birkaç dakika içinde uygulaman hazır olacak:
```
https://kullanici-adin-is-takip-app-xxxxx.streamlit.app
```

Bu URL'yi cep telefonuna kaydet — bilgisayar kapalı olsa bile her yerden erişebilirsin!

## 📱 Mobil Erişim

- Uygulama responsive tasarımlı, cep telefonunda rahat kullanılır
- URL'yi telefonun ana ekranına ekle (Chrome: Menü > Ana Ekrana Ekle)
- 7/24 erişim, bilgisayar açık olmak zorunda değil
- Veriler Google Sheets'te saklanır, hiçbir zaman kaybolmaz
