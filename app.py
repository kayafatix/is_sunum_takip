import streamlit as st
import pandas as pd
from datetime import datetime, date, timedelta
import gspread
from google.oauth2.service_account import Credentials
import re

# --- Constants ---
ASAMALAR = [
    "İlk İletişim",
    "Video Teklif",
    "Video Kabul",
    "Sunum Videosu",
    "Isınma",
    "Zoom Teklif",
    "Zoom Kabul",
    "Zoom Yapıldı",
    "Takip",
    "Kayıt / Müşteri",
    "Reddetti",
]

PLATFORMLAR = ["WhatsApp", "Telefon", "LinkedIn", "Facebook", "Messenger", "Instagram", "Diğer"]

CONTACT_HEADERS = ["id", "isim", "tarih", "platform", "meslek", "sehir", "telefon", "asama", "kalite", "puan", "created_at"]
NOTLAR_HEADERS = ["id", "contact_id", "not_text", "tarih"]
HATIRLATMA_HEADERS = ["id", "contact_id", "mesaj", "hatirlatma_tarihi", "tamamlandi", "created_at"]


# --- Google Sheets Connection ---
@st.cache_resource
def get_gsheet_client():
    """Authorize the service account client once."""
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scopes)
    return gspread.authorize(creds)


def get_service_account_email():
    return st.secrets["gcp_service_account"]["client_email"]


def open_spreadsheet_by_url(client, url):
    """Open a Google Sheet by URL."""
    return client.open_by_url(url)


def extract_sheet_id(url):
    """Extract spreadsheet ID from a Google Sheets URL."""
    match = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", url)
    return match.group(1) if match else None


def get_or_create_worksheet(spreadsheet, title, headers):
    try:
        ws = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title=title, rows=1000, cols=len(headers))
        ws.append_row(headers, value_input_option="RAW")
    return ws


def sheet_to_df(ws, headers):
    data = ws.get_all_values()
    if len(data) <= 1:
        return pd.DataFrame(columns=headers)
    df = pd.DataFrame(data[1:], columns=data[0])
    for h in headers:
        if h not in df.columns:
            df[h] = ""
    return df[headers]


def next_id(ws):
    data = ws.get_all_values()
    if len(data) <= 1:
        return 1
    ids = []
    for row in data[1:]:
        try:
            ids.append(int(row[0]))
        except (ValueError, IndexError):
            pass
    return max(ids) + 1 if ids else 1


# --- Data Operations ---
def add_contact(ws, isim, tarih, platform, meslek, sehir, telefon, asama, kalite, puan):
    new_id = next_id(ws)
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    kalite_str = str(kalite) if kalite is not None else ""
    puan_str = str(puan) if puan is not None else ""
    ws.append_row(
        [new_id, isim, tarih, platform, meslek, sehir, telefon, asama, kalite_str, puan_str, created_at],
        value_input_option="RAW",
    )
    return new_id


def update_contact(ws, cid, isim, tarih, platform, meslek, sehir, telefon, asama, kalite, puan):
    data = ws.get_all_values()
    for i, row in enumerate(data):
        if i == 0:
            continue
        if str(row[0]) == str(cid):
            row_num = i + 1
            kalite_str = str(kalite) if kalite is not None else ""
            puan_str = str(puan) if puan is not None else ""
            ws.update(f"A{row_num}:K{row_num}",
                      [[str(cid), isim, tarih, platform, meslek, sehir, telefon, asama, kalite_str, puan_str, row[10]]],
                      value_input_option="RAW")
            return


def delete_contact(ws, ws_notlar, ws_hatirlatma, cid):
    data = ws.get_all_values()
    for i, row in enumerate(data):
        if i == 0:
            continue
        if str(row[0]) == str(cid):
            ws.delete_rows(i + 1)
            break
    data_n = ws_notlar.get_all_values()
    rows_to_delete = []
    for i, row in enumerate(data_n):
        if i == 0:
            continue
        if str(row[1]) == str(cid):
            rows_to_delete.append(i + 1)
    for r in sorted(rows_to_delete, reverse=True):
        ws_notlar.delete_rows(r)
    data_h = ws_hatirlatma.get_all_values()
    rows_to_delete = []
    for i, row in enumerate(data_h):
        if i == 0:
            continue
        if str(row[1]) == str(cid):
            rows_to_delete.append(i + 1)
    for r in sorted(rows_to_delete, reverse=True):
        ws_hatirlatma.delete_rows(r)


def get_contacts(ws):
    df = sheet_to_df(ws, CONTACT_HEADERS)
    for col in ["kalite", "puan", "id"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def add_note(ws, contact_id, text):
    new_id = next_id(ws)
    tarih = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ws.append_row([new_id, str(contact_id), text, tarih], value_input_option="RAW")


def get_notes(ws, contact_id):
    df = sheet_to_df(ws, NOTLAR_HEADERS)
    df = df[df["contact_id"].astype(str) == str(contact_id)]
    return df.sort_values("tarih", ascending=False)


def add_reminder(ws, contact_id, mesaj, tarih):
    new_id = next_id(ws)
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ws.append_row([new_id, str(contact_id), mesaj, str(tarih), "0", created_at], value_input_option="RAW")


def get_reminders(ws, ws_contacts, contact_id=None, only_active=False):
    df = sheet_to_df(ws, HATIRLATMA_HEADERS)
    contacts_df = sheet_to_df(ws_contacts, CONTACT_HEADERS)

    if df.empty:
        df["isim"] = []
        return df

    name_map = dict(zip(contacts_df["id"].astype(str), contacts_df["isim"]))
    df["isim"] = df["contact_id"].astype(str).map(name_map).fillna("")

    if contact_id:
        df = df[df["contact_id"].astype(str) == str(contact_id)]
    if only_active:
        df = df[df["tamamlandi"].astype(str) != "1"]

    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    return df.sort_values("hatirlatma_tarihi", ascending=True)


def complete_reminder(ws, rid):
    data = ws.get_all_values()
    for i, row in enumerate(data):
        if i == 0:
            continue
        if str(row[0]) == str(rid):
            ws.update_cell(i + 1, 5, "1")
            return


def delete_reminder(ws, rid):
    data = ws.get_all_values()
    for i, row in enumerate(data):
        if i == 0:
            continue
        if str(row[0]) == str(rid):
            ws.delete_rows(i + 1)
            return


# --- Page Config ---
st.set_page_config(
    page_title="İş Takip",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- Custom CSS ---
st.markdown("""
<style>
    .block-container {
        padding: 1rem 1rem !important;
        max-width: 100% !important;
    }
    .contact-card {
        background: #f8f9fa;
        border-radius: 10px;
        padding: 15px;
        margin: 8px 0;
        border-left: 4px solid #4CAF50;
        box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }
    .contact-card h4 { margin: 0 0 5px 0; color: #1a1a1a; }
    .contact-card p { margin: 2px 0; font-size: 0.9em; color: #555; }
    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.8em;
        font-weight: 600;
        color: white;
    }
    .badge-ilk { background: #2196F3; }
    .badge-video { background: #FF9800; }
    .badge-zoom { background: #9C27B0; }
    .badge-takip { background: #FF5722; }
    .badge-kayit { background: #4CAF50; }
    .badge-red { background: #f44336; }
    .badge-isinma { background: #00BCD4; }
    .reminder-alert {
        background: #fff3cd;
        border: 1px solid #ffc107;
        border-radius: 8px;
        padding: 10px 15px;
        margin: 5px 0;
    }
    .reminder-overdue {
        background: #f8d7da;
        border: 1px solid #f5c6cb;
    }
    .stTabs [data-baseweb="tab-list"] { gap: 0px; }
    .stTabs [data-baseweb="tab"] { padding: 8px 16px; }
    .stat-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 12px;
        padding: 15px;
        color: white;
        text-align: center;
        margin: 5px 0;
    }
    .stat-card h2 { margin: 0; font-size: 2em; }
    .stat-card p { margin: 5px 0 0 0; font-size: 0.85em; opacity: 0.9; }
    .setup-box {
        background: #e8f5e9;
        border: 2px solid #4CAF50;
        border-radius: 12px;
        padding: 20px;
        margin: 10px 0;
    }
    .setup-box h3 { margin-top: 0; }
    .email-box {
        background: #fff3e0;
        border: 1px solid #FF9800;
        border-radius: 8px;
        padding: 12px;
        font-family: monospace;
        font-size: 0.9em;
        word-break: break-all;
        margin: 8px 0;
    }
</style>
""", unsafe_allow_html=True)


# ============================================================
# STEP 1: Connect to service account
# ============================================================
try:
    client = get_gsheet_client()
    sa_email = get_service_account_email()
except Exception as e:
    st.error(f"Servis hesabı bağlantısı kurulamadı: {e}")
    st.stop()


# ============================================================
# STEP 2: Landing page — user connects their own Google Sheet
# ============================================================
# Check if sheet URL is in query params (bookmarkable link)
params = st.query_params
sheet_url_param = params.get("sheet", "")

if "sheet_url" not in st.session_state:
    st.session_state.sheet_url = sheet_url_param or ""
if "connected" not in st.session_state:
    st.session_state.connected = False

# If we have a URL from query params, try to connect automatically
if sheet_url_param and not st.session_state.connected:
    try:
        spreadsheet = open_spreadsheet_by_url(client, sheet_url_param)
        st.session_state.sheet_url = sheet_url_param
        st.session_state.connected = True
    except Exception:
        st.session_state.connected = False

# Show connection page if not connected
if not st.session_state.connected:
    st.markdown("## 📋 İş Sunum Takip")
    st.markdown("---")

    st.markdown(
        '<div class="setup-box">'
        "<h3>🔗 Google Sheets'ini Bağla</h3>"
        "<p>Bu uygulama verilerini <strong>senin kendi Google Sheets</strong> dosyanda saklar. "
        "Her kullanıcı kendi dosyasını bağlar, veriler sadece sana aittir.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    st.markdown("### 📝 Kurulum (Sadece İlk Seferde)")
    st.markdown(
        "**1.** Google Drive'ında yeni bir **Google Sheets** dosyası oluştur (ismi ne olursa olsun)\n\n"
        "**2.** Dosyayı aşağıdaki e-posta adresiyle **Düzenleyici (Editor)** olarak paylaş:"
    )

    st.markdown(
        f'<div class="email-box">📧 {sa_email}</div>',
        unsafe_allow_html=True,
    )
    st.caption("Bu adresi kopyala → Google Sheets'te Paylaş butonuna tıkla → Yapıştır → Düzenleyici seç → Gönder")

    st.markdown("**3.** Sheets URL'ini aşağıya yapıştır:")

    input_url = st.text_input(
        "Google Sheets URL",
        placeholder="https://docs.google.com/spreadsheets/d/...",
        key="url_input",
    )

    if st.button("🔗 Bağlan", use_container_width=True, type="primary"):
        if not input_url.strip():
            st.error("Lütfen bir URL girin.")
        elif not extract_sheet_id(input_url.strip()):
            st.error("Geçersiz Google Sheets URL'i. URL şöyle olmalı: https://docs.google.com/spreadsheets/d/...")
        else:
            with st.spinner("Bağlanıyor..."):
                try:
                    spreadsheet = open_spreadsheet_by_url(client, input_url.strip())
                    st.session_state.sheet_url = input_url.strip()
                    st.session_state.connected = True
                    # Save URL in query params for bookmarking
                    st.query_params["sheet"] = extract_sheet_id(input_url.strip())
                    st.success(f"✅ '{spreadsheet.title}' dosyasına bağlandı!")
                    st.rerun()
                except gspread.exceptions.SpreadsheetNotFound:
                    st.error("❌ Dosya bulunamadı. Dosyayı yukarıdaki e-posta adresiyle paylaştığından emin ol.")
                except gspread.exceptions.NoValidUrlKeyFound:
                    st.error("❌ Geçersiz URL. Lütfen Google Sheets URL'ini kontrol et.")
                except Exception as e:
                    st.error(f"❌ Bağlantı hatası: {e}")

    st.markdown("---")
    st.markdown(
        "💡 **İpucu:** Bağlandıktan sonra tarayıcı adres çubuğundaki URL'yi kaydet. "
        "Bir daha URL girmen gerekmez — doğrudan o linkten açarsın."
    )
    st.stop()


# ============================================================
# STEP 3: Connected — open the spreadsheet
# ============================================================
# Reconstruct full URL from sheet ID in query params if needed
if sheet_url_param and not st.session_state.sheet_url.startswith("http"):
    st.session_state.sheet_url = f"https://docs.google.com/spreadsheets/d/{sheet_url_param}"

try:
    spreadsheet = open_spreadsheet_by_url(client, st.session_state.sheet_url)
except Exception as e:
    st.error(f"Google Sheets bağlantısı koptu: {e}")
    st.session_state.connected = False
    st.session_state.sheet_url = ""
    if "sheet" in st.query_params:
        del st.query_params["sheet"]
    st.rerun()

ws_contacts = get_or_create_worksheet(spreadsheet, "contacts", CONTACT_HEADERS)
ws_notlar = get_or_create_worksheet(spreadsheet, "notlar", NOTLAR_HEADERS)
ws_hatirlatma = get_or_create_worksheet(spreadsheet, "hatirlatmalar", HATIRLATMA_HEADERS)


# --- Sidebar: connection info ---
with st.sidebar:
    st.markdown(f"**📄 {spreadsheet.title}**")
    st.caption(f"Bağlı Google Sheets dosyan")
    if st.button("🔌 Bağlantıyı Kes"):
        st.session_state.connected = False
        st.session_state.sheet_url = ""
        if "sheet" in st.query_params:
            del st.query_params["sheet"]
        st.rerun()


# --- Check for due reminders ---
today_str = date.today().isoformat()
all_contacts_df = get_contacts(ws_contacts)
all_reminders_df = get_reminders(ws_hatirlatma, ws_contacts, only_active=True)
due_reminders = all_reminders_df[all_reminders_df["hatirlatma_tarihi"] <= today_str] if not all_reminders_df.empty else pd.DataFrame()

if not due_reminders.empty:
    st.toast(f"🔔 {len(due_reminders)} hatırlatman var!", icon="⏰")
    with st.expander(f"⏰ Bugünkü Hatırlatmalar ({len(due_reminders)})", expanded=True):
        for _, r in due_reminders.iterrows():
            overdue = r["hatirlatma_tarihi"] < today_str
            css_class = "reminder-alert reminder-overdue" if overdue else "reminder-alert"
            prefix = "🔴 GECİKMİŞ" if overdue else "🟡 BUGÜN"
            st.markdown(
                f'<div class="{css_class}">'
                f"<strong>{prefix}</strong> — <strong>{r['isim']}</strong>: {r['mesaj']} "
                f"<em>({r['hatirlatma_tarihi']})</em></div>",
                unsafe_allow_html=True,
            )
            col1, col2 = st.columns(2)
            with col1:
                if st.button("✅ Tamamlandı", key=f"done_{r['id']}"):
                    complete_reminder(ws_hatirlatma, int(r["id"]))
                    st.rerun()
            with col2:
                if st.button("🗑️ Sil", key=f"delrem_{r['id']}"):
                    delete_reminder(ws_hatirlatma, int(r["id"]))
                    st.rerun()

# --- Title ---
st.markdown("## 📋 İş Sunum Takip")

# --- Tabs ---
tab1, tab2, tab3, tab4, tab5 = st.tabs(["📊 Özet", "👥 Kişiler", "➕ Ekle", "⏰ Hatırlatmalar", "📥 İçe Aktar"])

# =================== TAB 1: ÖZET ===================
with tab1:
    contacts = all_contacts_df
    if contacts.empty:
        st.info("Henüz kişi eklenmemiş. '➕ Ekle' veya '📥 İçe Aktar' sekmesinden başlayın.")
    else:
        total = len(contacts)
        asama_counts = contacts["asama"].value_counts()

        cols = st.columns(4)
        with cols[0]:
            st.markdown(
                '<div class="stat-card"><h2>{}</h2><p>Toplam Kişi</p></div>'.format(total),
                unsafe_allow_html=True,
            )
        with cols[1]:
            kayit = asama_counts.get("Kayıt / Müşteri", 0)
            st.markdown(
                '<div class="stat-card" style="background:linear-gradient(135deg,#11998e,#38ef7d)"><h2>{}</h2><p>Kayıt / Müşteri</p></div>'.format(kayit),
                unsafe_allow_html=True,
            )
        with cols[2]:
            takip = asama_counts.get("Takip", 0)
            st.markdown(
                '<div class="stat-card" style="background:linear-gradient(135deg,#eb3349,#f45c43)"><h2>{}</h2><p>Takipte</p></div>'.format(takip),
                unsafe_allow_html=True,
            )
        with cols[3]:
            active_rem = len(due_reminders) if not due_reminders.empty else 0
            st.markdown(
                '<div class="stat-card" style="background:linear-gradient(135deg,#f7971e,#ffd200)"><h2>{}</h2><p>Bugün Hatırlatma</p></div>'.format(active_rem),
                unsafe_allow_html=True,
            )

        st.markdown("---")

        st.markdown("#### 🔄 Aşama Dağılımı")
        pipeline_data = []
        for a in ASAMALAR:
            cnt = asama_counts.get(a, 0)
            if cnt > 0:
                pipeline_data.append({"Aşama": a, "Kişi Sayısı": cnt})
        if pipeline_data:
            pipe_df = pd.DataFrame(pipeline_data)
            st.bar_chart(pipe_df.set_index("Aşama"))

        st.markdown("#### 📱 Platform Dağılımı")
        platform_counts = contacts["platform"].value_counts()
        platform_counts = platform_counts[platform_counts.index != ""]
        if not platform_counts.empty:
            st.bar_chart(platform_counts)


# =================== TAB 2: KİŞİLER ===================
with tab2:
    contacts = all_contacts_df
    if contacts.empty:
        st.info("Henüz kişi yok.")
    else:
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            filter_asama = st.multiselect("Aşama Filtrele", ASAMALAR, key="filter_asama")
        with col_f2:
            search_text = st.text_input("🔍 İsim Ara", key="search_text")

        filtered = contacts.copy()
        if filter_asama:
            filtered = filtered[filtered["asama"].isin(filter_asama)]
        if search_text:
            filtered = filtered[filtered["isim"].str.contains(search_text, case=False, na=False)]

        st.markdown(f"**{len(filtered)} kişi gösteriliyor**")

        for _, c in filtered.iterrows():
            asama = c["asama"] or ""
            if "İlk" in asama:
                badge_cls = "badge-ilk"
            elif "Video" in asama:
                badge_cls = "badge-video"
            elif "Zoom" in asama:
                badge_cls = "badge-zoom"
            elif "Takip" in asama:
                badge_cls = "badge-takip"
            elif "Kayıt" in asama or "Müşteri" in asama:
                badge_cls = "badge-kayit"
            elif "Red" in asama:
                badge_cls = "badge-red"
            elif "Isınma" in asama:
                badge_cls = "badge-isinma"
            else:
                badge_cls = "badge-ilk"

            platform_display = c["platform"] or ""
            sehir_display = c["sehir"] or ""
            meslek_display = c["meslek"] or ""
            tarih_display = c["tarih"] or ""
            telefon_display = c["telefon"] or ""
            kalite_display = f"⭐ {int(c['kalite'])}/10" if pd.notna(c["kalite"]) else ""
            puan_display = f"📊 {int(c['puan'])}/10" if pd.notna(c["puan"]) else ""

            info_parts = [x for x in [platform_display, sehir_display, meslek_display] if x]
            info_line = " | ".join(info_parts)
            extra_parts = [x for x in [kalite_display, puan_display] if x]
            extra_line = "  ".join(extra_parts)
            tel_line = f"📞 {telefon_display}" if telefon_display else ""

            st.markdown(
                f'<div class="contact-card">'
                f'<h4>{c["isim"]} <span class="badge {badge_cls}">{asama}</span></h4>'
                f"<p>📅 {tarih_display}  {info_line}</p>"
                f"<p>{extra_line} {tel_line}</p>"
                f"</div>",
                unsafe_allow_html=True,
            )

            with st.expander(f"📝 Detay & İşlemler — {c['isim']}", expanded=False):
                st.markdown("**Düzenle**")
                edit_cols = st.columns(2)
                cid = int(c["id"])
                with edit_cols[0]:
                    new_isim = st.text_input("İsim", value=c["isim"], key=f"edit_isim_{cid}")
                    new_platform = st.selectbox(
                        "Platform",
                        PLATFORMLAR,
                        index=PLATFORMLAR.index(c["platform"]) if c["platform"] in PLATFORMLAR else 0,
                        key=f"edit_plat_{cid}",
                    )
                    new_meslek = st.text_input("Meslek", value=c["meslek"] or "", key=f"edit_mes_{cid}")
                    new_kalite = st.slider("Aday Kalitesi", 0, 10, int(c["kalite"]) if pd.notna(c["kalite"]) else 5, key=f"edit_kal_{cid}")
                with edit_cols[1]:
                    try:
                        default_date = datetime.strptime(c["tarih"], "%Y-%m-%d").date() if c["tarih"] else date.today()
                    except (ValueError, TypeError):
                        default_date = date.today()
                    new_tarih = st.date_input("Tarih", value=default_date, key=f"edit_tar_{cid}")
                    new_sehir = st.text_input("Şehir", value=c["sehir"] or "", key=f"edit_seh_{cid}")
                    new_telefon = st.text_input("Telefon", value=c["telefon"] or "", key=f"edit_tel_{cid}")
                    new_puan = st.slider("Puan", 0, 10, int(c["puan"]) if pd.notna(c["puan"]) else 5, key=f"edit_puan_{cid}")

                new_asama = st.selectbox(
                    "Aşama",
                    ASAMALAR,
                    index=ASAMALAR.index(c["asama"]) if c["asama"] in ASAMALAR else 0,
                    key=f"edit_asama_{cid}",
                )

                btn_cols = st.columns(3)
                with btn_cols[0]:
                    if st.button("💾 Kaydet", key=f"save_{cid}"):
                        update_contact(
                            ws_contacts, cid, new_isim, str(new_tarih),
                            new_platform, new_meslek, new_sehir, new_telefon,
                            new_asama, new_kalite, new_puan,
                        )
                        st.success("Güncellendi!")
                        st.rerun()
                with btn_cols[2]:
                    if st.button("🗑️ Sil", key=f"del_{cid}", type="secondary"):
                        delete_contact(ws_contacts, ws_notlar, ws_hatirlatma, cid)
                        st.warning("Silindi!")
                        st.rerun()

                st.markdown("---")

                st.markdown("**📝 Notlar**")
                notes = get_notes(ws_notlar, cid)
                if not notes.empty:
                    for _, n in notes.iterrows():
                        st.markdown(f"- **{n['tarih']}**: {n['not_text']}")
                else:
                    st.caption("Henüz not yok.")

                new_note = st.text_area("Yeni not ekle", key=f"note_{cid}", height=68)
                if st.button("📌 Not Ekle", key=f"addnote_{cid}"):
                    if new_note.strip():
                        add_note(ws_notlar, cid, new_note.strip())
                        st.success("Not eklendi!")
                        st.rerun()

                st.markdown("---")

                st.markdown("**⏰ Hatırlatma Ekle**")
                rem_cols = st.columns(2)
                with rem_cols[0]:
                    rem_date = st.date_input("Hatırlatma Tarihi", value=date.today() + timedelta(days=1), key=f"rem_date_{cid}")
                with rem_cols[1]:
                    rem_msg = st.text_input("Mesaj", placeholder="Örn: Zoom teklif et", key=f"rem_msg_{cid}")
                if st.button("⏰ Hatırlatma Kur", key=f"addrem_{cid}"):
                    if rem_msg.strip():
                        add_reminder(ws_hatirlatma, cid, rem_msg.strip(), str(rem_date))
                        st.success("Hatırlatma kuruldu!")
                        st.rerun()

                contact_rems = get_reminders(ws_hatirlatma, ws_contacts, contact_id=cid)
                if not contact_rems.empty:
                    st.markdown("**Mevcut Hatırlatmalar:**")
                    for _, r in contact_rems.iterrows():
                        status = "✅" if str(r["tamamlandi"]) == "1" else "⏳"
                        st.markdown(f"- {status} {r['hatirlatma_tarihi']}: {r['mesaj']}")


# =================== TAB 3: EKLE ===================
with tab3:
    st.markdown("#### ➕ Yeni Kişi Ekle")
    with st.form("add_form"):
        fc1, fc2 = st.columns(2)
        with fc1:
            f_isim = st.text_input("İsim Soyisim *")
            f_platform = st.selectbox("Platform", PLATFORMLAR)
            f_meslek = st.text_input("Meslek")
            f_kalite = st.slider("Aday Kalitesi (1-10)", 0, 10, 5)
        with fc2:
            f_tarih = st.date_input("Tarih", value=date.today())
            f_sehir = st.text_input("Şehir")
            f_telefon = st.text_input("Telefon")
            f_puan = st.slider("Puan (1-10)", 0, 10, 5)
        f_asama = st.selectbox("Başlangıç Aşaması", ASAMALAR)

        submitted = st.form_submit_button("✅ Kişi Ekle", use_container_width=True)
        if submitted:
            if f_isim.strip():
                add_contact(ws_contacts, f_isim.strip(), str(f_tarih), f_platform, f_meslek, f_sehir, f_telefon, f_asama, f_kalite, f_puan)
                st.success(f"'{f_isim}' eklendi!")
                st.rerun()
            else:
                st.error("İsim zorunludur!")


# =================== TAB 4: HATIRLATMALAR ===================
with tab4:
    st.markdown("#### ⏰ Tüm Hatırlatmalar")

    show_completed = st.checkbox("Tamamlananları da göster", value=False)
    all_rems = get_reminders(ws_hatirlatma, ws_contacts, only_active=not show_completed)

    if all_rems.empty:
        st.info("Hatırlatma bulunmuyor.")
    else:
        for _, r in all_rems.iterrows():
            overdue = str(r["tamamlandi"]) != "1" and r["hatirlatma_tarihi"] < today_str
            is_today = str(r["tamamlandi"]) != "1" and r["hatirlatma_tarihi"] == today_str
            completed = str(r["tamamlandi"]) == "1"

            if completed:
                icon = "✅"
            elif overdue:
                icon = "🔴"
            elif is_today:
                icon = "🟡"
            else:
                icon = "🔵"

            st.markdown(
                f"**{icon} {r['hatirlatma_tarihi']}** — **{r['isim']}**: {r['mesaj']}"
            )
            if not completed:
                rc1, rc2 = st.columns(2)
                with rc1:
                    if st.button("✅ Tamamla", key=f"comp_{r['id']}"):
                        complete_reminder(ws_hatirlatma, int(r["id"]))
                        st.rerun()
                with rc2:
                    if st.button("🗑️ Sil", key=f"delr_{r['id']}"):
                        delete_reminder(ws_hatirlatma, int(r["id"]))
                        st.rerun()


# =================== TAB 5: İÇE AKTAR ===================
with tab5:
    st.markdown("#### 📥 Excel'den İçe Aktar")
    st.markdown(
        "Excel dosyanız en az **'isim'** sütunu içermelidir. "
        "Opsiyonel sütunlar: `tarih`, `platform`, `meslek`, `sehir`, `telefon`, `asama`, `kalite`, `puan`"
    )

    uploaded = st.file_uploader("Excel dosyası seçin", type=["xlsx", "xls", "csv"])
    if uploaded:
        try:
            if uploaded.name.endswith(".csv"):
                import_df = pd.read_csv(uploaded)
            else:
                import_df = pd.read_excel(uploaded)

            col_map = {}
            for col in import_df.columns:
                col_lower = str(col).lower().strip()
                if "isim" in col_lower or "ad" in col_lower or "name" in col_lower:
                    col_map["isim"] = col
                elif "tarih" in col_lower or "date" in col_lower:
                    col_map["tarih"] = col
                elif "platform" in col_lower:
                    col_map["platform"] = col
                elif "meslek" in col_lower or "job" in col_lower:
                    col_map["meslek"] = col
                elif "şehir" in col_lower or "sehir" in col_lower or "city" in col_lower:
                    col_map["sehir"] = col
                elif "telefon" in col_lower or "tel" in col_lower or "phone" in col_lower:
                    col_map["telefon"] = col
                elif "aşama" in col_lower or "asama" in col_lower or "stage" in col_lower:
                    col_map["asama"] = col
                elif "kalite" in col_lower or "quality" in col_lower:
                    col_map["kalite"] = col
                elif "puan" in col_lower or "score" in col_lower:
                    col_map["puan"] = col

            st.markdown("**Önizleme:**")
            st.dataframe(import_df.head(10), use_container_width=True)
            st.markdown(f"**Algılanan sütunlar:** {col_map}")

            if "isim" not in col_map:
                st.warning("'isim' sütunu algılanamadı. Lütfen sütun adlarını kontrol edin.")
                col_map["isim"] = st.selectbox("İsim sütununu seçin", import_df.columns.tolist())

            if st.button("📥 İçe Aktar", use_container_width=True):
                count = 0
                for _, row in import_df.iterrows():
                    isim = str(row.get(col_map.get("isim", ""), "")).strip()
                    if not isim or isim == "nan":
                        continue
                    tarih_val = row.get(col_map.get("tarih", ""), "")
                    if pd.notna(tarih_val):
                        try:
                            tarih_val = pd.to_datetime(tarih_val).strftime("%Y-%m-%d")
                        except (ValueError, TypeError):
                            tarih_val = ""
                    else:
                        tarih_val = ""

                    platform = str(row.get(col_map.get("platform", ""), "")) if col_map.get("platform") else ""
                    meslek = str(row.get(col_map.get("meslek", ""), "")) if col_map.get("meslek") else ""
                    sehir = str(row.get(col_map.get("sehir", ""), "")) if col_map.get("sehir") else ""
                    telefon = str(row.get(col_map.get("telefon", ""), "")) if col_map.get("telefon") else ""
                    asama = str(row.get(col_map.get("asama", ""), "İlk İletişim")) if col_map.get("asama") else "İlk İletişim"
                    if asama == "nan" or not asama:
                        asama = "İlk İletişim"

                    try:
                        kalite = int(row.get(col_map.get("kalite", ""), 5)) if col_map.get("kalite") and pd.notna(row.get(col_map.get("kalite", ""))) else None
                    except (ValueError, TypeError):
                        kalite = None
                    try:
                        puan = int(row.get(col_map.get("puan", ""), 5)) if col_map.get("puan") and pd.notna(row.get(col_map.get("puan", ""))) else None
                    except (ValueError, TypeError):
                        puan = None

                    platform = "" if platform == "nan" else platform
                    meslek = "" if meslek == "nan" else meslek
                    sehir = "" if sehir == "nan" else sehir
                    telefon = "" if telefon == "nan" else telefon

                    add_contact(ws_contacts, isim, tarih_val, platform, meslek, sehir, telefon, asama, kalite, puan)
                    count += 1

                st.success(f"✅ {count} kişi başarıyla içe aktarıldı!")
                st.rerun()
        except Exception as e:
            st.error(f"Dosya okunamadı: {e}")

# --- Footer ---
st.markdown("---")
st.caption("📋 İş Sunum Takip — Google Sheets & Mobil Uyumlu")
