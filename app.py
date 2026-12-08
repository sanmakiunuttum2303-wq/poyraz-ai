import os
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import gradio as gr
from google import genai
from google.genai import types
from ddgs import DDGS

# ================== AYARLAR ==================
# API anahtarını artık sunucu ayarlarından (Environment Variable) gizlice çekeceğiz
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
HAFIZA_DOSYASI = "poyraz_hafiza.json"
MODEL_ID = "gemini-3.5-flash-lite"

client = genai.Client(api_key=GEMINI_API_KEY)

SYSTEM_PROMPT = """Sen Poyraz'sın. Türkçe konuşan, sıcakkanlı, samimi ve yardımsever bir yapay zekasın.
Konuşurken doğal ve dostça ol. Abartma, samimi ol.
Kullanıcıyla daha önce konuşulanları hatırla ve ona göre cevap ver.
Güncel bilgi gerektiğinde arama sonuçlarını kullan ve sana verilen güncel tarih ve saat bilgisini dikkate al.
Cevaplarını net, doğru ve anlaşılır tut.
Asla robot gibi konuşma, insan gibi samimi ol."""

karsilama_mesaji = {
    "role": "assistant",
    "content": "Hoş geldin! Ben **Poyraz**. Sana nasıl yardımcı olabilirim?"
}

# ================== HAFIZA YÖNETİMİ ==================
def hafizayi_yukle():
    if not os.path.exists(HAFIZA_DOSYASI):
        return []
    try:
        with open(HAFIZA_DOSYASI, "r", encoding="utf-8") as f:
            veri = json.load(f)
        if isinstance(veri, list):
            temiz_veri = []
            for item in veri:
                if (
                    isinstance(item, dict)
                    and item.get("role") in ("user", "assistant")
                    and isinstance(item.get("content"), str)
                ):
                    temiz_veri.append({"role": item["role"], "content": item["content"]})
            return temiz_veri
    except Exception:
        pass
    return []

def hafizayi_kaydet(gecmis_listesi):
    try:
        with open(HAFIZA_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(gecmis_listesi, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Hafıza kayıt hatası: {e}")

kalici_gecmis = hafizayi_yukle()

# ================== TARİH / SAAT VE ARAMA ==================
GUNLER_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

def canli_tarih_saat_metni():
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    gun_adi = GUNLER_TR[simdi.weekday()]
    return (
        f"Şu anki tarih, gün ve saat: {simdi.strftime('%d.%m.%Y')} {gun_adi}, "
        f"saat {simdi.strftime('%H:%M')} (Türkiye saati, Europe/Istanbul)."
    )

def web_search(query, max_results=5):
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        if not results:
            return "Arama sonucu bulunamadı."
        text = ""
        for i, r in enumerate(results, 1):
            text += f"{i}. {r.get('title', '')}\n{r.get('body', '')}\nKaynak: {r.get('href', '')}\n\n"
        return text.strip()
    except Exception as e:
        return f"Arama hatası: {str(e)}"

def gecmisi_model_icin_hazirla(gecmis_listesi):
    contents = []
    for item in gecmis_listesi[-20:]:
        role = "user" if item.get("role") == "user" else "model"
        icerik = item.get("content", "")
        if isinstance(icerik, str) and icerik.strip():
            contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=icerik)])
            )
    return contents

# ================== CEVAP FONKSİYONU ==================
def chat(message, history):
    global kalici_gecmis
    if not kalici_gecmis:
        kalici_gecmis = hafizayi_yukle()

    contents = gecmisi_model_icin_hazirla(kalici_gecmis)

    search_keywords = [
        "güncel", "bugün", "tarih", "saat", "hangi gün", "günlerden", "yarın",
        "dün", "bu hafta", "bu ay", "bu yıl", "son", "haber", "şimdi",
        "2024", "2025", "2026", "kaç", "ne zaman", "fiyat", "sonuç", "skor",
        "hava", "dolar", "euro", "ne oldu"
    ]
    needs_search = any(k in message.lower() for k in search_keywords)

    full_prompt = message
    if needs_search:
        search_result = web_search(message)
        full_prompt = f"""{canli_tarih_saat_metni()}

Aşağıdaki güncel arama sonuçlarını dikkate alarak cevap ver:

{search_result}

Kullanıcının sorusu: {message}"""

    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=full_prompt)])
    )

    aktif_system_prompt = f"{SYSTEM_PROMPT}\n{canli_tarih_saat_metni()}"

    try:
        response = client.models.generate_content(
            model=MODEL_ID,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=aktif_system_prompt,
                temperature=0.7,
            ),
        )
        reply = response.text or "Şu an boş bir yanıt döndü gardaş, bir daha dener misin?"

        kalici_gecmis.append({"role": "user", "content": message})
        kalici_gecmis.append({"role": "assistant", "content": reply})
        hafizayi_kaydet(kalici_gecmis)

    except Exception as e:
        reply = f"Bir sorun oldu gardaş, tekrar dener misin?\nHata: {str(e)}"

    return reply

# ================== HAFIZA SİLME / ONAY FONKSİYONLARI ==================
def onayla_penceresini_ac():
    return gr.update(visible=True), gr.update(visible=False)

def islemi_iptal_et():
    return gr.update(visible=False), gr.update(visible=True)

def hafizayi_tamamen_temizle():
    global kalici_gecmis
    kalici_gecmis = []
    if os.path.exists(HAFIZA_DOSYASI):
        try:
            os.remove(HAFIZA_DOSYASI)
        except Exception as e:
            print(f"Dosya silinemedi: {e}")
    return [karsilama_mesaji], [], gr.update(visible=False), gr.update(visible=True)

# ================== GRADIO ARAYÜZÜ ==================
custom_css = """
.gradio-container {
    background: linear-gradient(135deg, #0f0c29, #302b63, #24243e) !important;
}
.chatbot {
    background: rgba(255,255,255,0.05) !important;
    border-radius: 16px !important;
}
footer {display: none !important;}
"""

baslangic_mesajlari = kalici_gecmis if kalici_gecmis else [karsilama_mesaji]

chatbot_bileseni = gr.Chatbot(
    value=baslangic_mesajlari,
    height=520,
)

with gr.Blocks(css=custom_css) as demo:
    gr.Markdown("# Poyraz\nSıcakkanlı, güncel bilgiye ulaşabilen, kalıcı hafızalı asistanın")

    chat_arayuzu = gr.ChatInterface(
        fn=chat,
        chatbot=chatbot_bileseni,
        examples=[
            ["Bugün günlerden ne, saat kaç?"],
            ["Bugün Türkiye gündeminde neler var?"],
            ["Bana Elâzığ hakkında kısa bilgi ver"],
        ],
    )

    temizle_butonu = gr.Button("Hafızayı ve Sohbeti Temizle")

    with gr.Row(visible=False) as onay_satiri:
        gr.Markdown("⚠️ **Emin misin?** Kayıtlı tüm geçmiş ve `poyraz_hafiza.json` kalıcı olarak silinecek.")
        evet_sil_butonu = gr.Button("Evet, Kalıcı Olarak Sil")
        vazgec_butonu = gr.Button("Vazgeç")

    temizle_butonu.click(fn=onayla_penceresini_ac, inputs=None, outputs=[onay_satiri, temizle_butonu])
    vazgec_butonu.click(fn=islemi_iptal_et, inputs=None, outputs=[onay_satiri, temizle_butonu])
    evet_sil_butonu.click(
        fn=hafizayi_tamamen_temizle,
        inputs=None,
        outputs=[chat_arayuzu.chatbot, chat_arayuzu.chatbot_state, onay_satiri, temizle_butonu],
    )

# Sunucu portu için kritik ayar:
port = int(os.environ.get("PORT", 7860))
demo.launch(server_name="0.0.0.0", server_port=port)
