# Hybrid OCR & Layout-Aware 데이터 Extraction (LLM Tabanlı Belge Analiz Hattı)

Bu proje, karmaşık belge yapılarını (fatura, rapor, makbuz vb.) analiz eden ve bu belgelerden yapılandırılmış JSON verisi çıkaran hibrit bir OCR-LLM (Optical Character Recognition - Large Language Model) iş akışıdır. 

Sıradan OCR sistemlerinin aksine, Bahri belgenin görsel düzenini (layout) önce teşhis eder ve veriyi bu düzene en uygun stratejiyle ("Standard" veya "Scattered") ayıklar.

## 🚀 Öne Çıkan Özellikler

- **Hibrit Mimari:** Google Document AI'nın yüksek doğruluklu metin okuma gücü ile Groq (Llama 3.3 70B) modelinin anlamsal zekasını birleştirir.
- **Düzen Farkındalığı (Layout Awareness):** Metni sadece düz bir yazı olarak görmez; sütunlu, dağınık veya sıralı yapıları otomatik tespit eder.
- **Akıllı Eşleştirme:** Barkodları (13 haneli) çapa noktası olarak kullanarak verileri (fiyat, miktar, isim) hatasız bir şekilde birbirine bağlar.
- **Dinamik JSON Çıktısı:** Belgedeki sütun isimlerini (Header Mapping) otomatik algılar ve anahtar-değer (key-value) çiftleri oluşturur.

## 🛠️ Mimari Akış

1.  **Görsel İşleme:** `google-cloud-documentai` kullanılarak belgedeki ham metin alınır.
2.  **Teşhis (Diagnosis):** LLM, metni tarayarak belgenin tipini belirler (`STANDARD` veya `SCATTERED`).
3.  **Stratejik Çıkarma:** 
    - `STANDARD`: Sütun sırasına göre veri eşleştirme.
    - `SCATTERED`: Barkod ve isim odaklı "fermuar" (zipping) birleştirme.
4.  **Temizlik:** Markdown bloklarından ve gereksiz metinlerden arındırılmış saf JSON çıktısı üretilir.

## 📦 Kurulum ve Çalıştırma

### 1. Gereksinimler
- Python 3.8+
- Google Cloud Service Account (Document AI API yetkili)
- Groq API Key

### 2. Bağımlılıkları Yükle
```bash
pip install -r requirements.txt
```

### 3. Yapılandırma
Proje kök dizininde bir `.env` dosyası oluşturun ve aşağıdaki bilgileri doldurun:
```env
GROQ_API_KEY=your_groq_api_key_here
GOOGLE_PROJECT_ID=your_project_id
GOOGLE_LOCATION=us
GOOGLE_PROCESSOR_ID=your_processor_id
GOOGLE_APPLICATION_CREDENTIALS_PATH=credentials.json
```

*Not: `credentials.json` dosyanızın proje ana dizininde olduğundan emin olun.*

### 4. Çalıştırma
`ocr3.py` içerisindeki `resim_yolu` değişkenini test etmek istediğiniz dosya ile güncelleyin ve çalıştırın:
```bash
python ocr3.py
```

## 🔐 Güvenlik Notu
Bu proje GitHub'a pushlanmaya uygun şekilde optimize edilmiştir:
- Hassas bilgiler (API Key, ID'ler) `.env` üzerinden yönetilir.
- `.gitignore` dosyası ile servis anahtarları ve sanal ortam dosyaları dışarıda tutulur.

---
*Geliştiren: Bahri OCR Project Team*
