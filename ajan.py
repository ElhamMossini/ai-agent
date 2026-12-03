# Tarih ve saat bilgisi almak için standart kütüphane (notlar.txt kayıt zamanı için)
from datetime import datetime

# Web sitesine HTTP isteği atıp sayfa kaynağını indirmek için kullanılır
import requests

# İndirilen HTML kodunu parçalayıp içindeki düz metinleri ayıklamak için kullanılır
from bs4 import BeautifulSoup

# Google Gemini modelleriyle konuşmak için resmi GenAI SDK
from google import genai

# Model ayarları (system_instruction, tools, temperature vb.) için tip tanımları
from google.genai import types

# .env dosyasındaki değişkenleri (örneğin GEMINI_API_KEY) ortam değişkeni olarak yükler
from dotenv import load_dotenv

# .env dosyasını okur; böylece API anahtarını koda açıkça yazmadan güvenli şekilde kullanırız
load_dotenv()

# Ortam değişkenlerindeki GEMINI_API_KEY bilgisini otomatik okuyarak Gemini istemcisini başlatır
client = genai.Client()

# Analiz raporlarının kaydedileceği varsayılan metin dosyasının adı
NOTES_FILE = "notlar.txt"


# =====================================================================
# 1. AJANIN GERÇEK DÜNYA ARACI (TOOL) - WEB SAYFASI TARAYICI
# =====================================================================
def fetch_website_content(url: str) -> str:
    """Verilen URL'deki web sayfasının metin içeriğini çeker ve temizler."""
    # Ajanın bu fonksiyonu çağırdığını terminalde görünür kılmak için bilgilendirme logu
    print(f"🌐 [ARAÇ ÇALIŞTI] Web sitesi taranıyor: {url}")

    # Kullanıcı "example.com" gibi protokolsuz bir adres girerse başına "https://" ekler
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    # Bazı web siteleri Python'un varsayılan istek başlığını bot sanıp engelleyebilir;
    # standart bir tarayıcı (Chrome/macOS) gibi görünmek için User-Agent başlığı ekliyoruz
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
    }

    try:
        # Belirtilen URL'ye en fazla 12 saniye bekleyerek GET isteği gönderir
        response = requests.get(url, headers=headers, timeout=12)
        # HTTP 4xx veya 5xx gibi bir hata kodu dönerse istisna (exception) fırlatır
        response.raise_for_status()

        # Ham HTML metnini BeautifulSoup ile ayrıştırılabilir nesneye dönüştürür
        soup = BeautifulSoup(response.text, "html.parser")

        # Sayfadaki JavaScript, CSS, noscript ve SVG/path gibi analizde işimize yaramayacak
        # veya metin kalabalığı yaratacak etiketleri DOM ağacından tamamen siler
        for tag in soup(["script", "style", "noscript", "svg", "path"]):
            tag.decompose()

        # Kalan HTML içindeki görünür metinleri satır sonlarıyla birleştirir
        text = soup.get_text(separator="\n", strip=True)

        # Her satırın başındaki/sonundaki fazla boşlukları temizler ve boş satırları eler
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        cleaned_text = "\n".join(lines)

        # Çok uzun sayfalarda modelin bağlam penceresini şişirmemek ve maliyeti/gecikmeyi
        # kontrol altında tutmak için metni ilk 12.000 karakterle sınırlar
        max_chars = 12000
        if len(cleaned_text) > max_chars:
            cleaned_text = cleaned_text[:max_chars] + "\n...[İçerik kısaltıldı]..."

        # Temiz metin varsa döndürür; tamamen boş/görselsel bir sayfaysa uyarı mesajı verir
        return cleaned_text if cleaned_text else "Sayfadan okunabilir metin çıkarılamadı."

    # Bağlantı zaman aşımı, DNS hatası veya HTTP durum hatası oluşursa programı çökertmeden
    # hatayı metin olarak döner; böylece ajan hatayı görüp kullanıcıya açıklayabilir
    except requests.RequestException as exc:
        return f"Web sitesine erişilirken hata oluştu: {exc}"


# =====================================================================
# 2. KAYIT FONKSİYONU - RAPORU METİN DOSYASINA YAZMA
# =====================================================================
def save_report_to_notes(url: str, report: str, filename: str = NOTES_FILE) -> None:
    """Analiz raporunu tarih, saat ve URL bilgisiyle dosyaya ekler."""
    # Kayıt anının tarih ve saatini "Yıl-Ay-Gün Saat:Dakika:Saniye" formatında üretir
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Dosyaya eklenecek okunaklı blok yapısını oluşturur
    entry = (
        "=" * 60 + "\n"
        f"Tarih: {timestamp}\n"
        f"URL: {url}\n"
        + "-" * 60 + "\n"
        f"{report.strip()}\n\n"
    )

    # Dosyayı "a" (append / ekleme) modunda ve UTF-8 karakter desteğiyle açar;
    # önceki kayıtları silmeden yeni analizi dosyanın sonuna ekler
    with open(filename, "a", encoding="utf-8") as file:
        file.write(entry)

    # Kullanıcının işlemin tamamlandığını görmesi için terminal mesajı basar
    print(f"💾 Rapor '{filename}' dosyasına kaydedildi.")


# =====================================================================
# 3. AJANIN BEYNİ VE ÇALIŞMA DÖNGÜSÜ
# =====================================================================
def run_research_agent(target_url: str) -> str:
    """Verilen URL için ajanı çalıştırır, web sayfasını okutur ve analiz raporu döndürür."""
    # Ajanın yerine getirmesini istediğimiz görev tanımı
    goal = (
        f"{target_url} adresindeki web sitesini incele. "
        "Şirketin ne iş yaptığını, sunduğu temel ürün/hizmetleri, hedef kitlesini "
        "ve varsa iletişim/dijital görünümle ilgili dikkat çeken noktaları özetle."
    )

    # Hangi URL için analizin başladığını terminale yazdırır
    print(f"🎯 Hedef URL: {target_url}\n" + "-" * 50)

    # Sohbet oturumu oluşturur; araç çağrıları (tool calling) bu oturum üzerinden yönetilir
    chat = client.chats.create(
        model="gemini-3.5-flash-lite",  # Kullanılan güncel Gemini modeli
        config=types.GenerateContentConfig(
            # Ajanın rolünü, üslubunu ve uydurma bilgi vermeme kuralını belirleyen sistem talimatı
            system_instruction=(
                "Sen kıdemli bir iş ve pazar araştırma ajanısın. "
                "Web sitelerinden çekilen ham metinleri analiz ederek net, düzenli ve "
                "karar alıcıların işine yarayacak yönetici özetleri hazırlarsın. "
                "Sayfada açıkça yer almayan bilgileri uydurma; eksik bilgileri açıkça belirt."
            ),
            # Ajanın kullanabileceği dış dünya fonksiyonları listesi
            tools=[fetch_website_content],
            # Düşük sıcaklık (0.2), daha tutarlı ve kurallara bağlı çıktılar üretmesini sağlar
            temperature=0.2,
        ),
    )

    # Hedefi modele gönderir; model gerekirse fetch_website_content aracını çağırır,
    # dönen sayfa içeriğini okur ve ardından nihai analiz raporunu üretir
    response = chat.send_message(goal)

    # response.text boş gelirse (None) güvenli bir varsayılan metin kullanır
    report_text = response.text or "Rapor oluşturulamadı."

    # Üretilen raporu ekrana yazdırır
    print(f"\n🤖 Ajan Analiz Raporu:\n{report_text}\n")

    # Raporu, dosya kayıt adımında kullanılabilmesi için geri döndürür
    return report_text


# =====================================================================
# 4. PROGRAM GİRİŞ NOKTASI (DOĞRUDAN ÇALIŞTIRILDIĞINDA DEVREYE GİRER)
# =====================================================================
if __name__ == "__main__":
    # Kullanıcıdan analiz edilecek URL'yi alır ve baştaki/sondaki boşlukları temizler
    ornek_url = input("Analiz edilecek web sitesi URL'sini girin: ").strip()

    # Boş giriş yapılmadıysa ajanı çalıştırır
    if ornek_url:
        rapor = run_research_agent(ornek_url)

        # Kaydetme işleminde son kararı kullanıcıya bırakır (Human-in-the-Loop)
        cevap = input(f"Bu analizi '{NOTES_FILE}' dosyasına kaydedeyim mi? (e/h): ").strip().lower()

        # Kullanıcının "e", "evet", "y" veya "yes" yanıtlarını kabul eder
        if cevap in ("e", "evet", "y", "yes"):
            save_report_to_notes(ornek_url, rapor)
        else:
            print("⏭️ Kaydedilmedi.")