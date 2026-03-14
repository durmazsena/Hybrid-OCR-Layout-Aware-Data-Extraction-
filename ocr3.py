import os
from google.api_core.client_options import ClientOptions
from google.cloud import documentai
from groq import Groq
from dotenv import load_dotenv
import json
import re

# --- 1. AYARLAR ---
load_dotenv() 

# Kendi Proje Bilgilerini Buraya Gir
PROJECT_ID = os.getenv("GOOGLE_PROJECT_ID")          
LOCATION = os.getenv("GOOGLE_LOCATION")                    
PROCESSOR_ID = os.getenv("GOOGLE_PROCESSOR_ID")  
CREDENTIALS_FILE = os.getenv("GOOGLE_APPLICATION_CREDENTIALS_PATH")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if CREDENTIALS_FILE:
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = CREDENTIALS_FILE

# --- 2. GOOGLE DOCUMENT AI (GÖZ) ---
def process_document_with_google(file_path):
    """
    Google'dan sadece HAM METNİ (Raw Text) alır.
    Tablo objeleriyle uğraşmaz, saf metin akışını çeker.
    """
    print(f"--- 1. Google Document AI (Göz) Çalışıyor... ---")
    
    opts = ClientOptions(api_endpoint=f"{LOCATION}-documentai.googleapis.com")
    client = documentai.DocumentProcessorServiceClient(client_options=opts)
    name = client.processor_path(PROJECT_ID, LOCATION, PROCESSOR_ID)

    with open(file_path, "rb") as image:
        image_content = image.read()

    raw_document = documentai.RawDocument(content=image_content, mime_type="image/jpeg")
    request = documentai.ProcessRequest(name=name, raw_document=raw_document)
    
    try:
        result = client.process_document(request=request)
        return result.document.text
    except Exception as e:
        print(f"   -> Google Hata: {e}")
        return None

# --- 3. YARDIMCI LLM FONKSİYONU ---
def run_llm(client, sys_prompt, user_data):
    """
    LLM'e sorgu atıp temiz JSON döndüren güvenli fonksiyon.
    """
    try:
        completion = client.chat.completions.create(
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"BELGE METNİ:\n{user_data}\n\nLütfen sadece geçerli bir JSON döndür."}
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.0
        )
        content = completion.choices[0].message.content.strip()
        
        # Markdown temizliği (```json ... ```)
        match = re.search(r"```(?:json)?\s*(\[.*\]|\{.*\})\s*```", content, re.DOTALL)
        if match: return match.group(1)
        
        # Ham metinden JSON bulma
        start = content.find('{'); end = content.rfind('}')
        if start != -1 and end != -1: return content[start:end+1]
        
        return content
    except Exception as e:
        return json.dumps({"error": str(e)})

# --- 4. AŞAMA 1: TEŞHİS (DIAGNOSIS) - GENİŞLETİLMİŞ ---
def diagnose_layout(client, raw_text):
    print("--- 2. Aşama: Belge Yapısı ve Okuma Yönü Teşhis Ediliyor... ---")
    
    system_prompt = """
    Sen bir "Veri Yapısı Dedektifi"sin. OCR metninin AKIŞ DÜZENİNİ tespit et.
    
    ANALİZ KRİTERLERİ:

    1. **STANDARD (Sıralı/Satır Bazlı):** - Veriler birbiri ardına mantıklı bir satır düzeninde akıyor mu?
       - Örn: `Tarih -> Barkod -> İsim -> Fiyat` ...sonraki satır... `Tarih -> Barkod...`
       - Küçük kaymalar olsa bile genel akış "Yatay" (Horizontal) mı?

    2. **SCATTERED (Dağınık/Parçalı/Sütun Bazlı):** - Veriler arasındaki bağ kopuk mu? 
       - **Senaryo A (Blok Blok):** Sayfadaki TÜM İsimler alt alta gelmiş, Fiyatlar bambaşka bir yerde toplanmış.
       - **Senaryo B (Parçalı):** Barkodlar bir yanda, İsimler başka bir yanda, Fiyatlar alakasız satırlarda çıkıyor.
       - **Senaryo C (Okuma Hatası):** Bir ürünün fiyatı, ürün isminden 3-4 satır aşağıda veya yukarıda kalmış.
    
    KARAR MANTIĞI:
    - Eğer emin değilsen veya metin çok karışıksa, güvenli liman olarak "SCATTERED" seç.

    Sadece şu JSON'ı döndür:
    { "layout_type": "STANDARD" }  veya { "layout_type": "SCATTERED" }
    """
    
    result = run_llm(client, system_prompt, raw_text[:2500]) 
    try:
        parsed = json.loads(result)
        return parsed.get("layout_type", "STANDARD")
    except:
        return "STANDARD"

# --- 5. AŞAMA 2: TEDAVİ (STRATEGIES) ---

def strategy_standard(client, raw_text):
    print("   -> Teşhis: STANDARD. 'Konumsal Sütun Eşleştirici' (Positional Column Mapper)...")
    
    system_prompt = """
    Sen "Evrensel Tablo Okuyucusu"sun. 
    Görevin: Belgedeki SÜTUN SIRASINI çözmek ve verileri bu sıraya göre eşleştirmek.

    PRENSİP: "İSİMLERE DEĞİL, SIRAYA GÜVEN."
    Belgede "Maliyet" başta ise, satırdaki ilk para Maliyettir. "Fiyat" sondaysa, son para Fiyattır. Tahmin yapma, sırayı takip et.

    ADIM 1: BAŞLIK HARİTASINI ÇIKAR (HEADER MAPPING)
    - Metnin en tepesindeki sütun başlıklarını OKUMA SIRASINA göre tespit et.
    - Örn: Belgede sıra `A -> B -> C -> D` ise, senin şablonun budur.
    - Başlıkları `snake_case` formatına çevir (Örn: "Satış Fiyatı" -> `satis_fiyati`).

    ADIM 2: SATIRLARI VE BLOKLARI AYRIŞTIR
    - Satırları belirlemek için "Çapa" (Tarih/Barkod/SıraNo) mantığını kullan.
    - Her satırın içindeki verileri (Sayılar, Metinler) soldan sağa doğru listele.

    ADIM 3: EŞLEŞTİRME (MAPPING)
    - Bulduğun sayıları, ADIM 1'de çıkardığın başlık sırasına göre dağıt.
    - Örnek: Başlıklar ["maliyet", "kar", "fiyat"] ise;
      * Satırdaki 1. Para -> `maliyet`
      * Satırdaki 2. Para -> `kar`
      * Satırdaki 3. Para -> `fiyat`
    
    - **Küçük Tamsayılar (1, 2, 5):** Bunlar genelde "Miktar" veya "Adet" başlığının altına gelir. Yerini ona göre bul.
    - **Barkod:** 13 haneli sayıyı her zaman `barkod` anahtarına at.

    ÇIKTI FORMATI (JSON):
    {
      "metadata": { ... },
      "dip_toplamlar": { ... },
      "urunler": [
        {
           // ANAHTARLAR, BELGEDEKİ BAŞLIKLARIN KENDİSİ OLACAK
           "belgedeki_baslik_1": "...", 
           "belgedeki_baslik_2": "...",
           "barkod": "..."
        }
      ]
    }
    """
    return run_llm(client, system_prompt, raw_text)

def strategy_scattered(client, raw_text):
    print("   -> Teşhis: SCATTERED. 'Esnek Fermuar' (Flexible Zipper)...")
    
    system_prompt = """
    Sen "Esnek Veri Birleştirme Uzmanı"sın. Metin dağınık (sütun sütun) gelmiş.
    Görevin: Metindeki veri tiplerini tespit et ve BARKODLARI ve İSİMLERİ merkez alarak hizalamak.

    ADIM 1: MEVCUT VERİ TİPLERİNİ HAVUZLA (POOLING)
    Metni tara ve şu listeleri oluştur:
    - [ZORUNLU] **Barkodlar:** (13 haneli sayılar). En güvenilir hizalama aracıdır.
    - [ZORUNLU] **Ürün İsimleri:** (Büyük harfli metin blokları).
    - [ZORUNLU] **Paralar:** (Virgüllü sayılar).
    
    - [OPSİYONEL] **Tarihler:** (Varsa al, yoksa zorlama).
    - [OPSİYONEL] **Miktarlar:** (Küçük tamsayılar).
    - [OPSİYONEL] **Sıra No:** (1, 2, 3... düzenli artanlar).

    ADIM 2: EŞLEŞTİRME (ANCHOR ZIPPING)
    - En güvenilir listen hangisiyse (Barkod veya İsim) onu temel al.
    - 1. İsim + 1. Barkod + 1. Para Grubu'nu eşleştir.
    - Eğer Barkod sayısı ile İsim sayısı tutmuyorsa, hizalamayı Barkodlara göre yap (İsimler bazen bölünür, barkod bölünmez).

    ADIM 3: PARA AYRIŞTIRMA
    - Eğer her ürün için 2 para değeri düşüyorsa: Küçük=`birim_fiyat`, Büyük=`toplam_tutar`.
    - Eğer tek para varsa: `tutar` kabul et.
    - Eğer "Paralar" listesinden hariç, satır sonlarında ayrı bir "Toplam" sütunu varsa onu da al.

    ADIM 4: DİNAMİK BAŞLIKLAR
    - JSON anahtarlarını belgedeki sütun isimlerine göre ver (Örn: `stok_mik`).

    ÇIKTI FORMATI (JSON):
    {
      "metadata": { ... },
      "dip_toplamlar": { ... },
      "urunler": [
        {
          "barkod": "...", 
          "urun_adi": "...",
          "belgeden_gelen_sutunlar...": "..."
        }
      ]
    }
    """
    return run_llm(client, system_prompt, raw_text)

# --- 6. ANA AKIŞ ---
def process_report_adaptive(file_path):
    client = Groq(api_key=GROQ_API_KEY)
    
    # 1. Ham Metni Al
    raw_text = process_document_with_google(file_path)
    if not raw_text: return
    
    # Debug için ham metni kısaca göster (Sorun olursa buraya bakılır)
    print(f"\n[HAM METİN (DEBUG)]:\n{raw_text}\n")

    # 2. Teşhis Et
    layout_type = diagnose_layout(client, raw_text)
    
    # 3. Uygun Stratejiyi Uygula
    if layout_type == "SCATTERED":
        final_json = strategy_scattered(client, raw_text)
    else:
        final_json = strategy_standard(client, raw_text)
        
    print("\n" + "="*40)
    print(f"FİNAL SONUÇ ({layout_type} Modu)")
    print("="*40)
    print(final_json)

# --- ÇALIŞTIRMA ---
if __name__ == "__main__":
    # Test etmek istediğin dosya yolunu buraya yaz
    resim_yolu = "test_images/WhatsApp Image 2026-01-19 at 16.30.32 (4).jpeg" 
    
    if os.path.exists(resim_yolu):
        process_report_adaptive(resim_yolu)
    else:
        print(f"Dosya bulunamadı: {resim_yolu}")