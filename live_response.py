import warnings
warnings.filterwarnings("ignore", category=SyntaxWarning)
import os, sys, time, json, re, base64, threading, requests, pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from google.colab import files
from IPython.display import display, HTML

display(HTML("""
<div style="background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 100%); padding: 20px; border-radius: 12px; border: 1px solid #334155; font-family: 'Segoe UI', sans-serif; color: #f8fafc; margin-bottom: 15px;">
    <div style="display: flex; justify-content: space-between; align-items: center;">
        <div>
            <h2 style="margin: 0; color: #38bdf8; font-size: 22px; font-weight: 700;">🚀 SocialScraper Studio Pro</h2>
            <p style="margin: 4px 0 0 0; color: #94a3b8; font-size: 13px;">Unified Instagram & Facebook Reel Intelligence Scraper</p>
        </div>
        <span style="background: #065f46; color: #34d399; font-size: 11px; font-weight: 600; padding: 4px 10px; border-radius: 20px; border: 1px solid #059669;">● IG & FB Dual Engine Active</span>
    </div>
</div>
"""))

display(HTML(f'<div style="background:#064e3b; color:#34d399; padding:10px 14px; border-radius:8px; font-weight:600; margin-bottom:12px;">✅ License Verified: {License_Key} (Active)</div>'))

SHEET_API = "https://script.google.com/macros/s/AKfycbxP0LhlbEzkftQnu4Si2Kyis1IfXNHW0ooxsPSGI_D5yIUf_sStbMsx1ayrRt_ZidAS/exec"

def update_live_progress(delta_count=0, status_msg="Active", run_total=0):
    def _send():
        try:
            params = {
                "action": "log_usage",
                "key": License_Key.strip(),
                "count": delta_count,
                "status": status_msg,
                "run_total": run_total
            }
            requests.get(SHEET_API, params=params, timeout=10)
        except Exception:
            pass
    threading.Thread(target=_send, daemon=True).start()

# Instagram Credentials Pool
_IG_POOL = "W3siaWQiOiAiYWNjMSIsICJ1c2VyX2lkIjogIjM1NDM3NjE4MzYxIiwgInNlc3Npb25pZCI6ICIzNTQzNzYxODM2MSUzQVpURE4zaVNLUEJpcTZNJTNBMjElM0FBWWdSNE0xanVZX3FLeFVHSmk4QXNlRHlwS1V2U2tOd2tYdFJFVUltRlEiLCAiY3NyZnRva2VuIjogInZSWENVSU1DaEZUaWRYdWV1Z2tYMFpuYjZLaXFCc2RWIn0sIHsiaWQiOiAiYWNjMiIsICJ1c2VyX2lkIjogIjM5MDM5ODExOTM5IiwgInNlc3Npb25pZCI6ICIzOTAzOTgxMTkzOSUzQXl0b21MbnlKbEVBT01MJTNBOCUzQUFZajNTRnJMUnY4bzUwaHh3bTljMWVaSmtPV2FDcXowZWlTV0IxeHFidyIsICJjc3JmdG9rZW4iOiAiYXplclRUZmZUQVROWGo1a0RLUjBadGVjZXJma0M0c0cifSwgeyJpZCI6ICJhY2MzIiwgInVzZXJfaWQiOiAiOTg3MzMwNDgxMyIsICJzZXNzaW9uaWQiOiAiOTg3MzMwNDgxMyUzQTJYVXVQTlNoM0tpQXZIJTNBMjclM0FBWWo2WE1nLVllc0xJMm9kS3R6b0VMU3RuaTJBX1ZuNnpncEU2S2FBNmciLCAiY3NyZnRva2VuIjogIm56OHJjN0FCV0p3SnJTbUhaM2JzMW1IWWh3NnJObWl1In0sIHsiaWQiOiAiYWNjNCIsICJ1c2VyX2lkIjogIjQ4NzM5NjY5MjQ2IiwgInNlc3Npb25pZCI6ICI0ODczOTY2OTI0NiUzQWxWdkxIakRseVhLUExrJTNBMjQlM0FBWWdtUFIwa3hqMnVZczY3MFRDWWNMVk4xdWViUGZ1UHhieU1MS1N0TkEiLCAiY3NyZnRva2VuIjogIjdEWHRKdjVxV3p3NGFkYWh1MFRCc2tmMmRNbDZsRlFlIn0sIHsiaWQiOiAiYWNjNSIsICJ1c2VyX2lkIjogIjIzNDg2MTcxNTc3IiwgInNlc3Npb25pZCI6ICIyMzQ4NjE3MTU3NyUzQTNKekZVY2tiRDFIdkRJJTNBNiUzQUFZaGRRNXZCU1lxYl96Rm4tdFBUSFpfQkREZWwxOXhGcTNmNEtQUFpYdyIsICJjc3JmdG9rZW4iOiAiZ0VWVTdKbU1lVkRFZWd0QzM5NDZpc3h5Y09uWDR5bEcifV0="
ig_accounts = json.loads(base64.b64decode(_IG_POOL).decode("utf-8"))
active_ig = ig_accounts[:3]
backup_ig = ig_accounts[3:]

# Facebook Credentials Pool
_FB_POOL = "W3siaWQiOiAiYWNjb3VudDEiLCAiY29va2llcyI6IFt7Im5hbWUiOiAiZGF0ciIsICJ2YWx1ZSI6ICItVVJ6YW1vUXN2T0hHRmhjWEJuRGppMU0iLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJzYiIsICJ2YWx1ZSI6ICItVVJ6YXJISE1ScUZoUjZtUU40b0drWkkiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJjX3VzZXIiLCAidmFsdWUiOiAiNjE1OTI2ODkyODYzMjUiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJmciIsICJ2YWx1ZSI6ICIxeFRubGhvMnhrRFcwdVVPZC5BV2ROTFpmLS1PenEzdEdXSElqenBiRlpvS3FBMWY0VlVqdi1MaW5IMmg0clZoMF9qV0EuQnFjMFZBLi5BQUEuMC4wLkJxYzBWQS5BV2R3VHVqb213cW4xNWxQcHkzNTJXRXVyWU0iLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJ4cyIsICJ2YWx1ZSI6ICI0MSUzQU53TEJ4Nnl0WEtBaFpnJTNBMiUzQTE3ODU5MzkyNTklM0EtMSUzQS0xJTNBJTNBQWN3S1dmbFBCUXdMV3hKa1l0d2xXSHV6QlktbkZfOEp1WU5sU2ItZGVnIiwgImRvbWFpbiI6ICIuZmFjZWJvb2suY29tIiwgInBhdGgiOiAiLyJ9XX0sIHsiaWQiOiAiYWNjb3VudDIiLCAiY29va2llcyI6IFt7Im5hbWUiOiAiZGF0ciIsICJ2YWx1ZSI6ICJGMUZ6YW43VUxWZFhWYlE5YXlRclFQRHkiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJzYiIsICJ2YWx1ZSI6ICJGMUZ6YXQ5bEZUUmlPbEdoX2VxREFCal8iLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJjX3VzZXIiLCAidmFsdWUiOiAiNjE1OTIyNzQ3OTQyNTYiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJmciIsICJ2YWx1ZSI6ICIxVko4THJBUjJ3dzFxSEsyYS5BV2RIMDdDSlBaUzh1TUwyRXVRa0tkMlVwQnNjNGJmMEFXWGQ2MXdiNTB1TnVLVWVBeDguQnFjMUZFLi5BQUEuMC4wLkJxYzFGRS5BV2NtekVUT3drZkRLTzRBdm0wRTUtVWxRaDAiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJ4cyIsICJ2YWx1ZSI6ICIzMyUzQXlMTUVDNFl5LWd3U1pBJTNBMiUzQTE3ODU5NDIzMzUlM0EtMSUzQS0xJTNBJTNBQWN5SEhYbWx0c1JyUmNpMkpScnp5ekRBcUR1amVVMGwzOXRxUVlqQzR3IiwgImRvbWFpbiI6ICIuZmFjZWJvb2suY29tIiwgInBhdGgiOiAiLyJ9XX0sIHsiaWQiOiAiYWNjb3VudDMiLCAiY29va2llcyI6IFt7Im5hbWUiOiAiZGF0ciIsICJ2YWx1ZSI6ICJqbEZ6YXBBS1hFdGVpSEo3NmhSc2xhdE4iLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJzYiIsICJ2YWx1ZSI6ICJqbEZ6YW5adTRycmhwYTlSeVJNdU1STVUiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJjX3VzZXIiLCAidmFsdWUiOiAiNjE1OTI2MzcxNzg1OTAiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJmciIsICJ2YWx1ZSI6ICIxUjFWYWFqN3V1N2JjN1EzOC5BV2YxcEZ3NjJfaWhoUTUxWENnUjJETG83eV9TaXMzZVVVTUdwLXkycEx1SFJhXzFpX0kuQnFjMUc1Li5BQUEuMC4wLkJxYzFHNS5BV2RHU3RXcXd2MEhKNU1haGpRa01zZkp3VTgiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJ4cyIsICJ2YWx1ZSI6ICIxMiUzQXNtcFFKaFVSRGVBYW9BJTNBMiUzQTE3ODU5NDI0NTAlM0EtMSUzQS0xJTNBJTNBQWN4bWlxeTdvY0syd1k3V2dCWTkzTmFNWWRSdHNuVTRWNVRrd3FZVU5RIiwgImRvbWFpbiI6ICIuZmFjZWJvb2suY29tIiwgInBhdGgiOiAiLyJ9XX0sIHsiaWQiOiAiYWNjb3VudDQiLCAiY29va2llcyI6IFt7Im5hbWUiOiAiZGF0ciIsICJ2YWx1ZSI6ICJEVkp6YXVjRTBITnpucHJaUndTOS1TNU8iLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJzYiIsICJ2YWx1ZSI6ICJEVkp6YXFrazNTQUswQUFwdzJRcGxYYUoiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJjX3VzZXIiLCAidmFsdWUiOiAiNjE1OTAyOTA2NTA2MTkiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJmciIsICJ2YWx1ZSI6ICIxNm9GUGRIaHN0YzBXM2NBUS5BV2Nnd19sbVFXbFhnNDRHWU0tRVRRa1pLbExnVnNIeXlLaHJiLVc4SF9UVk5yWWEybW8uQnFjMUp4Li5BQUEuMC4wLkJxYzFKeC5BV2ZPQW5TUFMtTjh4RkFRdU83TTZVUi1ibjgiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJ4cyIsICJ2YWx1ZSI6ICIzJTNBWXc1TThjX0d6dVJpOEElM0EyJTNBMTc4NTk0MjYzNSUzQS0xJTNBLTElM0ElM0FBY3dBaGpGMzBwYks2ZkhRQUFpZEx6aDlhclJteElSemdxUTJXQ29MTmciLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn1dfV0="
fb_accounts = json.loads(base64.b64decode(_FB_POOL).decode("utf-8"))

def parse_plays_count(text):
    text = str(text).strip().upper()
    if not text: return 0
    m = re.search(r"([0-9.]+)s*(.*)", text)
    if not m: return 0
    val = float(m.group(1))
    suffix = m.group(2).strip()
    if 'K' in suffix or 'हज़ार' in suffix or 'हजार' in suffix: return int(val * 1000)
    elif 'M' in suffix or 'मिलियन' in suffix: return int(val * 1000000)
    elif 'B' in suffix or 'बिलियन' in suffix: return int(val * 1000000000)
    elif 'लाख' in suffix: return int(val * 100000)
    elif 'करोड़' in suffix or 'करोड' in suffix: return int(val * 10000000)
    return int(val)

def clean_fb_url(url):
    u = url.strip().rstrip("/")
    if "profile.php" in u:
        m = re.search(r"id=([0-9]+)", u)
        return f"https://www.facebook.com/profile.php?id={m.group(1)}" if m else u
    return u.split("?")[0].rstrip("/")

def get_fb_reels_url(profile_url):
    c = clean_fb_url(profile_url)
    if "profile.php" in c:
        return f"{c}&sk=reels_tab" if "?" in c else f"{c}?sk=reels_tab"
    return f"{c}/reels/"

def extract_shortcode(url):
    m = re.search(r'/(?:reels?|p)/([A-Za-z0-9_-]+)', str(url))
    return m.group(1) if m else None

def extract_fb_shortcode(url):
    u = str(url)
    if "/reel/" in u:
        try: return u.split("/reel/")[1].split("/")[0].split("?")[0]
        except Exception: pass
    if "v=" in u:
        try: return u.split("v=")[1].split("&")[0].split("/")[0]
        except Exception: pass
    m = re.search(r'/share/[rv]/([^/?#]+)', u)
    if m: return m.group(1)
    return None

def create_ig_session(acc):
    s = requests.Session()
    s.cookies.update({"sessionid": acc["sessionid"], "csrftoken": acc["csrftoken"], "ds_user_id": acc["user_id"]})
    s.headers.update({
        "Content-Type": "application/x-www-form-urlencoded",
        "X-IG-App-ID": "936619743392459", "X-ASBD-ID": "129477",
        "X-CSRFToken": acc["csrftoken"], "X-Instagram-AJAX": "1",
        "X-Requested-With": "XMLHttpRequest", "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"
    })
    s.acc_info = acc
    return s

active_sessions = [create_ig_session(a) for a in active_ig]
session_lock = threading.Lock()

def get_single_reel_stat(shortcode):
    max_attempts = len(active_sessions) + len(backup_ig) + 2
    for attempt in range(max_attempts):
        with session_lock:
            if not active_sessions: return None
            session = active_sessions[0]
            active_sessions.append(active_sessions.pop(0))
        try:
            r = session.post("https://www.instagram.com/graphql/query", data={"variables": json.dumps({"shortcode": shortcode}), "doc_id": "10015901848480474"}, timeout=10)
            if r.status_code != 200 or "checkpoint_required" in r.text or "login_required" in r.text:
                with session_lock:
                    if session in active_sessions: active_sessions.remove(session)
                    if backup_ig: active_sessions.append(create_ig_session(backup_ig.pop(0)))
                continue
            m = r.json().get("data", {}).get("xdt_shortcode_media")
            if m:
                views = m.get("video_view_count", 0)
                plays = m.get("video_play_count", 0)
                ts = m.get("taken_at_timestamp", 0)
                return {
                    "Author": m.get("owner", {}).get("username", ""),
                    "Reel Link": f"https://www.instagram.com/reels/{m.get('shortcode')}/",
                    "Plays": plays,
                    "Date": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts)),
                    "Views": views,
                    "Hook %": f"{(views/plays*100):.2f}%" if plays > 0 else "0.00%",
                    "Likes": m.get("edge_media_preview_like", {}).get("count", 0),
                    "Comments": m.get("edge_media_to_parent_comment", {}).get("count", 0),
                    "Platform": "Instagram",
                    "Shortcode": m.get("shortcode"),
                    "_timestamp": ts
                }
        except Exception: continue
    return None

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("⚙️ Initializing Cloud Browser Engine...")
    os.system("pip install playwright -q && playwright install chromium && playwright install-deps chromium")
    from playwright.sync_api import sync_playwright

print("📁 Please upload your Excel (.xlsx) file containing Instagram or Facebook reel links:")
uploaded = files.upload()

if uploaded:
    fname = list(uploaded.keys())[0]
    df = pd.read_excel(fname, header=None) if fname.endswith(('.xlsx', '.xls')) else pd.read_csv(fname, header=None)
    all_raw_urls = list(dict.fromkeys([cell.strip() for _, r in df.iterrows() for cell in r if isinstance(cell, str) and ("instagram.com" in cell or "facebook.com" in cell or "fb.watch" in cell)]))
    
    ig_urls = [u for u in all_raw_urls if "instagram.com" in u.lower()]
    fb_urls = [u for u in all_raw_urls if any(k in u.lower() for k in ["facebook.com", "fb.watch", "fb.com"])]
    
    print(f"\n🔍 Platform Detection: {len(ig_urls)} Instagram URL(s) | {len(fb_urls)} Facebook URL(s)\n")
    all_combined_results = []

    def unified_browser_worker():
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            
            # --- 1. INSTAGRAM PIPELINE ---
            if ig_urls:
                print(f"📸 Starting Instagram Turbo Scrape for {len(ig_urls)} pages...")
                ig_context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0")
                primary = active_sessions[0].acc_info if active_sessions else None
                if primary:
                    ig_context.add_cookies([
                        {"name": "sessionid", "value": primary["sessionid"], "domain": ".instagram.com", "path": "/"},
                        {"name": "csrftoken", "value": primary["csrftoken"], "domain": ".instagram.com", "path": "/"},
                        {"name": "ds_user_id", "value": primary["user_id"], "domain": ".instagram.com", "path": "/"}
                    ])
                ig_page = ig_context.new_page()
                ordered_sc_list = []
                ig_target_ts = {}
                
                for idx, target_url in enumerate(ig_urls, 1):
                    target_sc = extract_shortcode(target_url)
                    if not target_sc: continue
                    info = get_single_reel_stat(target_sc)
                    if not info:
                        print(f"[{idx}/{len(ig_urls)}] ⚠️ Could not locate reel {target_sc}, skipping...")
                        continue
                    username = info["Author"]
                    ig_target_ts[username] = info.get("_timestamp", 0)
                    print(f"[{idx}/{len(ig_urls)}] Scanning IG @{username} down to target reel: {target_sc} (Date: {info['Date']})...")
                    update_live_progress(0, f"📸 Scanning IG @{username}...", len(all_combined_results))
                    ig_page.goto(f"https://www.instagram.com/{username}/reels/", wait_until="domcontentloaded", timeout=60000)
                    ig_page.wait_for_timeout(2000)
                    collected = []
                    found = False
                    scrolls = 0
                    while not found and scrolls < 200:
                        batch = ig_page.evaluate("""() => Array.from(document.querySelectorAll("a")).filter(a => (a.href.includes("/reel/") || a.href.includes("/p/")) && !a.href.includes("/audio/")).map(a => a.href.split("/").filter(Boolean).pop())""")
                        for sc in batch:
                            if sc and sc not in collected:
                                collected.append(sc)
                                if sc == target_sc: found = True; break
                        if found: break
                        ig_page.mouse.wheel(0, 2500)
                        ig_page.wait_for_timeout(800)
                        scrolls += 1
                    final_scs = collected[:collected.index(target_sc) + 1] if (target_sc in collected and Include_Target_Reel) else (collected[:collected.index(target_sc)] if target_sc in collected else collected)
                    print(f"   ⚡ Scanned {len(final_scs)} IG reels for @{username}.")
                    ordered_sc_list.extend(final_scs)
                ig_context.close()
                
                unique_scs = list(dict.fromkeys(ordered_sc_list))
                data_map = {}
                with ThreadPoolExecutor(max_workers=9) as executor:
                    fut_map = {executor.submit(get_single_reel_stat, sc): sc for sc in unique_scs}
                    for f in as_completed(fut_map):
                        res = f.result()
                        if res: data_map[res["Shortcode"]] = res
                        
                for sc in unique_scs:
                    if sc in data_map:
                        item = data_map[sc]
                        t_ts = ig_target_ts.get(item.get("Author", ""), 0)
                        r_ts = item.get("_timestamp", 0)
                        if t_ts > 0 and r_ts < t_ts: continue
                        all_combined_results.append(item)

                update_live_progress(len(all_combined_results), f"📸 Scraped {len(all_combined_results)} IG reels", len(all_combined_results))

            # --- 2. FACEBOOK PIPELINE ---
            if fb_urls:
                print(f"\n📘 Starting Facebook Turbo Scrape for {len(fb_urls)} pages...")
                fb_context = browser.new_context(
                    viewport={"width": 1280, "height": 800},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0"
                )
                if fb_accounts:
                    fb_context.add_cookies(fb_accounts[0]["cookies"])
                fb_page = fb_context.new_page()
                
                for idx, target_url in enumerate(fb_urls, 1):
                    target_sc = extract_fb_shortcode(target_url)
                    print(f"[FB {idx}/{len(fb_urls)}] Resolving: {target_url}...")
                    fb_page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
                    fb_page.wait_for_timeout(3000)
                    
                    if "/reel/" in fb_page.url:
                        try: target_sc = fb_page.url.split("/reel/")[1].split("/")[0].split("?")[0]
                        except Exception: pass
                    
                    creator_info = fb_page.evaluate("""() => {
                        const buttons = Array.from(document.querySelectorAll('div[role="button"], span[role="button"], button'));
                        for (const btn of buttons) {
                            const t = btn.innerText || "";
                            if (t.includes("Follow") || t.includes("Following") || t.includes("फ़ॉलो")) {
                                const p = btn.closest('div, section');
                                if (p) {
                                    const l = p.querySelector('a[role="link"]');
                                    if (l && l.href) return { href: l.href, text: l.innerText || "" };
                                }
                            }
                        }
                        const l2 = document.querySelector('a[aria-label*="owner profile"], a[aria-label*="creator profile"]');
                        if (l2 && l2.href) return { href: l2.href, text: l2.innerText || "" };
                        return null;
                    }""")
                    
                    if not creator_info:
                        try:
                            om = re.search(r'"owner"s*:s*{[^{}]*?"id"s*:s*"([0-9]+)"[^{}]*?"name"s*:s*"([^"]+)"', fb_page.content())
                            if om: creator_info = {"href": f"https://www.facebook.com/profile.php?id={om.group(1)}", "text": om.group(2)}
                        except Exception: pass
                        
                    if not creator_info:
                        print(f"   ⚠️ Could not identify creator for Facebook Reel, skipping...")
                        continue
                        
                    author_name = creator_info.get("text", "facebook_creator").strip()
                    reels_url = get_fb_reels_url(creator_info.get("href", ""))
                    print(f"   🎯 Author: @{author_name} | Stop Reel ID: {target_sc}")
                    print(f"   Navigating to Reels tab: {reels_url}...")
                    
                    fb_page.goto(reels_url, wait_until="domcontentloaded", timeout=45000)
                    fb_page.wait_for_timeout(3000)
                    
                    fb_collected = []
                    found = False
                    scrolls = 0
                    while not found and scrolls < 150:
                        batch = fb_page.evaluate("""() => {
                            const anchors = Array.from(document.querySelectorAll('a'));
                            const items = [];
                            const seen = new Set();
                            for (const a of anchors) {
                                if (!a.href) continue;
                                let sc = null;
                                if (a.href.includes('/reel/')) {
                                    try { sc = a.href.split('/reel/')[1].split('/')[0].split('?')[0]; } catch(e) {}
                                } else if (a.href.includes('v=')) {
                                    try { sc = a.href.split('v=')[1].split('&')[0].split('/')[0]; } catch(e) {}
                                }
                                if (!sc || seen.has(sc)) continue;
                                seen.add(sc);
                                let playsText = "0";
                                const selfText = (a.innerText || "").trim();
                                if (selfText.match(/^[0-9]+(\.[0-9]+)?\s*[\p{L}\p{M}\s]{0,12}$/ui)) {
                                    playsText = selfText;
                                } else {
                                    let p = a.parentElement;
                                    for (let i = 0; i < 6; i++) {
                                        if (!p) break;
                                        const t = p.innerText || "";
                                        if (t.length > 0 && t.length < 250) {
                                            for (const line of t.split('\n').map(l => l.trim())) {
                                                if (line.match(/^[0-9]+(\.[0-9]+)?\s*[\p{L}\p{M}\s]{0,12}$/ui)) {
                                                    playsText = line;
                                                    break;
                                                }
                                            }
                                        }
                                        if (playsText !== "0") break;
                                        p = p.parentElement;
                                    }
                                }
                                items.push({ shortcode: sc, url: 'https://www.facebook.com/reel/' + sc + '/', playsText: playsText });
                            }
                            return items;
                        }""")
                        
                        for item in batch:
                            sc = item.get("shortcode")
                            if sc and not any(x["shortcode"] == sc for x in fb_collected):
                                fb_collected.append(item)
                                if sc == target_sc:
                                    found = True
                                    break
                        if found: break
                        fb_page.mouse.wheel(0, 2500)
                        fb_page.wait_for_timeout(900)
                        scrolls += 1
                        
                    if any(x["shortcode"] == target_sc for x in fb_collected):
                        t_idx = [i for i, x in enumerate(fb_collected) if x["shortcode"] == target_sc][0]
                        final_fb = fb_collected[:t_idx + 1] if Include_Target_Reel else fb_collected[:t_idx]
                    else:
                        final_fb = fb_collected
                        
                    print(f"   ⚡ Scraped {len(final_fb)} FB reels for @{author_name}.")
                    for item in final_fb:
                        p_count = parse_plays_count(item.get("playsText", "0"))
                        all_combined_results.append({
                            "Author": author_name,
                            "Reel Link": item.get("url", ""),
                            "Plays": p_count,
                            "Date": "Recent",
                            "Views": p_count,
                            "Hook %": "N/A",
                            "Likes": 0,
                            "Comments": 0,
                            "Platform": "Facebook",
                            "Shortcode": item.get("shortcode", "")
                        })
                fb_context.close()
            browser.close()

    t = threading.Thread(target=unified_browser_worker)
    t.start()
    t.join()
    
    out_file = f"social_reels_{int(time.time())}.xlsx"
    df_reels = pd.DataFrame(all_combined_results)
    if "_timestamp" in df_reels.columns:
        df_reels = df_reels.drop(columns=["_timestamp"])
        
    if not df_reels.empty:
        summary_rows = []
        for (author, plat), grp in df_reels.groupby(["Author", "Platform"], sort=False):
            t_reels = len(grp)
            t_plays = grp["Plays"].sum()
            avg_p = int(grp["Plays"].mean()) if t_reels > 0 else 0
            top_link = grp.loc[grp["Plays"].idxmax()]["Reel Link"] if t_reels > 0 else "N/A"
            summary_rows.append({
                "Account": f"@{author}",
                "Platform": plat,
                "Total Reels Scraped": t_reels,
                "Total Plays": t_plays,
                "Average Plays": avg_p,
                "Top Viral Reel": top_link
            })
        df_summary = pd.DataFrame(summary_rows)
    else:
        df_summary = pd.DataFrame()
        
    try:
        with pd.ExcelWriter(out_file, engine="openpyxl") as writer:
            df_reels.to_excel(writer, sheet_name="All Reels", index=False)
            if not df_summary.empty:
                df_summary.to_excel(writer, sheet_name="Account Summary", index=False)
    except Exception:
        os.system("pip install openpyxl -q")
        with pd.ExcelWriter(out_file, engine="openpyxl") as writer:
            df_reels.to_excel(writer, sheet_name="All Reels", index=False)
            if not df_summary.empty:
                df_summary.to_excel(writer, sheet_name="Account Summary", index=False)

    update_live_progress(0, f"✅ Completed ({len(all_combined_results)} reels downloaded)", len(all_combined_results))

    with open(out_file, "rb") as f:
        b64_excel = base64.b64encode(f.read()).decode("utf-8")
        
    display(HTML(f"""
    <div style="background:#052e16; border:1px solid #10b981; color:#34d399; padding:20px; border-radius:12px; margin-top:15px; font-family:sans-serif;">
        <h3 style="margin:0 0 6px 0; color:#34d399;">🎉 Scraping Completed Successfully!</h3>
        <p style="margin:0 0 15px 0; font-size:14px; color:#d1fae5;">Extracted <b>{len(all_combined_results)} reels</b> across <b>{len(all_raw_urls)} pages</b>.</p>
        <a id="instant_dl" href="data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,{b64_excel}" download="{out_file}" 
           style="display:inline-block; padding:12px 24px; background:#10b981; color:#ffffff; font-weight:700; border-radius:8px; text-decoration:none; box-shadow:0 4px 6px rgba(0,0,0,0.2);">
           📥 Tap Here to Download Excel ({out_file})
        </a>
    </div>
    <script>
        setTimeout(() => {{
            const link = document.getElementById('instant_dl');
            if (link) link.click();
        }}, 300);
    </script>
    """))
