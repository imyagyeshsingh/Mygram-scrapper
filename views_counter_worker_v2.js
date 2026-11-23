export default {
    async fetch(request, env, ctx) {
        try {
            const url = new URL(request.url);
            const key = url.searchParams.get("key");
            const userAgent = request.headers.get("user-agent") || "";
            const secFetchDest = request.headers.get("sec-fetch-dest") || "";

            // 1. BLOCK DIRECT BROWSER VISITS
            if (secFetchDest === "document" || userAgent.includes("Mozilla")) {
                return new Response(
                    `<!DOCTYPE html><html><body style="background:#0b1329;color:#f87171;display:flex;justify-content:center;align-items:center;height:100vh;font-family:sans-serif;">
          <div style="text-align:center;padding:35px;background:#0f172a;border-radius:14px;border:1px solid #1e293b;">
            <h1>🛡️ 403 Forbidden</h1><p style="color:#94a3b8;">Direct browser access is permanently blocked.</p>
          </div></body></html>`,
                    { status: 403, headers: { "Content-Type": "text/html" } }
                );
            }

            // 2. CHECK LICENSE KEY
            if (!key) {
                return new Response("print('❌ Error: No license key provided.')", { status: 200, headers: { "Content-Type": "text/plain" } });
            }

            // 3. VERIFY LICENSE WITH GOOGLE SHEET API
            const SHEET_API = "https://script.google.com/macros/s/AKfycbxP0LhlbEzkftQnu4Si2Kyis1IfXNHW0ooxsPSGI_D5yIUf_sStbMsx1ayrRt_ZidAS/exec";
            try {
                const sheetRes = await fetch(`${SHEET_API}?key=${encodeURIComponent(key)}`);
                const sheetData = await sheetRes.json();

                if (sheetData.status !== "success") {
                    return new Response(`print('\\n❌ ACCESS DENIED: ${sheetData.message || "Invalid Key"}\\n')`, { status: 200, headers: { "Content-Type": "text/plain" } });
                }
            } catch (sheetErr) { }

            // 4. UNIFIED ENGINE (ZERO SYNTAX WARNINGS)
            const PYTHON_CODE = `import warnings
warnings.filterwarnings("ignore", category=SyntaxWarning)
import os, sys, time, json, re, base64, threading, requests, pandas as pd
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from google.colab import files
from IPython.display import display, HTML

IST_TZ = timezone(timedelta(hours=5, minutes=30))

def format_ts_to_ist(ts):
    try:
        ts_int = int(ts)
        if ts_int <= 0: return "Recent"
        return datetime.fromtimestamp(ts_int, tz=IST_TZ).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "Recent"


Include_Target_Reel = globals().get('Include_Target_Reel', True)
License_Key = globals().get('License_Key', 'PRO_ACTIVE')
ig_scrape_status = {}
fb_scrape_status = {}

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
_IG_POOL = "W3siaWQiOiAiYWNjMSIsICJ1c2VyX2lkIjogIjI3NDQwNDc4NzIxIiwgInNlc3Npb25pZCI6ICIyNzQ0MDQ3ODcyMSUzQTVpTWhGSFZIeHNsWVlZJTNBMTklM0FBWW0xRzItTzhVeWJXS1ExLUhYREo2cjlTZUltLW9CaHVaczBhR2ZZSmciLCAiY3NyZnRva2VuIjogIjJlT0x4R0Y5OW91Q2tpZWZ6dEs5aDdVYUFWa2ZWTktUIn0sIHsiaWQiOiAiYWNjMiIsICJ1c2VyX2lkIjogIjMzMjIyMjc0NDA4IiwgInNlc3Npb25pZCI6ICIzMzIyMjI3NDQwOCUzQWJBTzhwQ0lLUlI1dEF4JTNBMiUzQUFZbUF1MVdHOTZRck51RHdZcmtCZ2s0WTFnb29SZ2w4TUdHOUd5emM4ZyIsICJjc3JmdG9rZW4iOiAiYTVwajFiOWtNTnJBZDltTGZQWDVLWFIzUXFuOHQxUkcifV0="
ig_accounts = json.loads(base64.b64decode(_IG_POOL).decode("utf-8"))
active_ig = ig_accounts[:3]
backup_ig = ig_accounts[3:]

# Facebook Credentials Pool
_FB_POOL = "W3siaWQiOiAiYWNjb3VudDEiLCAiY29va2llcyI6IFt7Im5hbWUiOiAiZGF0ciIsICJ2YWx1ZSI6ICJRTndEYXlKeGFGYU5wZHdsZDRNTUlnbnQiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJzYiIsICJ2YWx1ZSI6ICJRTndEYXk2N0JWc1YzLUhZTUQwNFIyQmYiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJjX3VzZXIiLCAidmFsdWUiOiAiNjE1OTIyNzQ3OTQyNTYiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJmciIsICJ2YWx1ZSI6ICIxeVpvWUp1dE5KT1FBRG5rUi5BV2RFeURtR01yLWNlZ05ITFJuYnBlcnNZS0hXeHZTTERpMExDM2VxY0JOanFvSjJ6WWMuQnJBOXlzLi5BQUEuMC4wLkJyQTl5cy5BV2RMU29ueW80V0taMmdmQTJQeGdTTVctMEkiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJ4cyIsICJ2YWx1ZSI6ICI0MiUzQUpGbDJSMmxxeUE3Y1d3JTNBMiUzQTE3OTU0MTUyMDglM0EtMSUzQS0xJTNBJTNBQWMzSkVhSWVoRWhXZVhtUkkxbFg0RE5FQktqUkNPRWhLVDhNSTM5WUN3IiwgImRvbWFpbiI6ICIuZmFjZWJvb2suY29tIiwgInBhdGgiOiAiLyJ9XX0sIHsiaWQiOiAiYWNjb3VudDIiLCAiY29va2llcyI6IFt7Im5hbWUiOiAiZGF0ciIsICJ2YWx1ZSI6ICJ0ZHdEYTJ2c3FkX3lSai1udUV2djRseF8iLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJzYiIsICJ2YWx1ZSI6ICJ0ZHdEYXpLVUw0TWNNT2dzc050b2lhZE8iLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJjX3VzZXIiLCAidmFsdWUiOiAiNjE1OTI2ODkyODYzMjUiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJmciIsICJ2YWx1ZSI6ICIxWDJwWEhSYnlVb2o3NkY5dC5BV2NmVDZpSWlFTGhEbFEyNlpuQ1dMU2t1WEdxdWNTRXdmNnJQaGxreFI4cFR3bklzZjAuQnJBOXprLi5BQUEuMC4wLkJyQTl6ay5BV2NySkkzcUMzYkllaVIxamNIaDZoRUdmVjgiLCAiZG9tYWluIjogIi5mYWNlYm9vay5jb20iLCAicGF0aCI6ICIvIn0sIHsibmFtZSI6ICJ4cyIsICJ2YWx1ZSI6ICIxMSUzQVNGMkJ2UEhQUlc0RG53JTNBMiUzQTE3OTU0MTUyNTYlM0EtMSUzQS0xJTNBJTNBQWMzSVJqTDB6TVVKWjRVM2YwSW01VVpSeEh4TXdtOElRcVFnbzlLQnZ3IiwgImRvbWFpbiI6ICIuZmFjZWJvb2suY29tIiwgInBhdGgiOiAiLyJ9XX1d"
fb_accounts = json.loads(base64.b64decode(_FB_POOL).decode("utf-8"))

def parse_plays_count(text):
    text = str(text).strip().upper()
    if not text: return 0
    m = re.search(r"([0-9.]+)\s*(.*)", text)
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
    u = str(url).strip().rstrip("/")
    if "profile.php" in u:
        m = re.search(r"id=([0-9]+)", u)
        return f"https://www.facebook.com/profile.php?id={m.group(1)}" if m else u
    m_num = re.search(r"facebook\.com/([0-9]{10,})/?(?:[?#]|$)", u)
    if m_num:
        return f"https://www.facebook.com/profile.php?id={m_num.group(1)}"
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
    u = str(url).strip()
    m = re.search(r'/share/[rv]/([^/?#]+)', u)
    if m: return m.group(1)
    m = re.search(r'[?&]v=([0-9]+)', u)
    if m: return m.group(1)
    m = re.search(r'/reel/([0-9]+)', u)
    if m: return m.group(1)
    m = re.search(r'/videos/(?:[^/?#]+/)*?([0-9]{6,})', u)
    if m: return m.group(1)
    m = re.search(r'/([0-9]{10,})/?(?:[?#]|$)', u)
    if m: return m.group(1)
    return None

def extract_meta_content(html, prop):
    m = re.search(r'property="' + prop + r'"[^>]*?content="([^"]+)"', html)
    if not m:
        m = re.search(r"property='" + prop + r"'[^>]*?content='([^']+)'", html)
    if not m:
        m = re.search(r'content="([^"]+)"[^>]*?property="' + prop + r'"', html)
    return m.group(1) if m else ""

def extract_canonical_href(html):
    m = re.search(r'rel="canonical"[^>]*?href="([^"]+)"', html)
    if not m:
        m = re.search(r"rel='canonical'[^>]*?href='([^']+)'", html)
    if not m:
        m = re.search(r'href="([^"]+)"[^>]*?rel="canonical"', html)
    return m.group(1) if m else ""

def resolve_fb_creator_and_shortcode(target_url, current_url, page_content):
    import html as html_lib
    sc = extract_fb_shortcode(current_url) or extract_fb_shortcode(target_url)
    canonical_url = extract_meta_content(page_content, "og:url") or extract_canonical_href(page_content)
    if not sc and canonical_url:
        sc = extract_fb_shortcode(canonical_url)

    creator_info = None
    for u in [canonical_url, current_url, target_url]:
        if not u: continue
        m_pid = re.search(r'[?&]id=([0-9]+)', u)
        if m_pid:
            creator_info = {'href': f"https://www.facebook.com/profile.php?id={m_pid.group(1)}", 'text': f"user_{m_pid.group(1)}"}
            break
        m_num = re.search(r'facebook\.com/(?:profile\.php\?id=([0-9]+)|([0-9]{10,}))(?:/videos|/reel|$)', u)
        if m_num:
            pid = m_num.group(1) or m_num.group(2)
            creator_info = {'href': f"https://www.facebook.com/profile.php?id={pid}", 'text': f"user_{pid}"}
            break
        m_user = re.search(r'facebook\.com/([A-Za-z0-9._-]+)/(?:videos|reel)', u)
        if m_user:
            uname = m_user.group(1)
            if uname.lower() not in ['reel', 'videos', 'watch', 'share', 'profile.php']:
                creator_info = {'href': f"https://www.facebook.com/{uname}", 'text': uname}
                break

    author_name = ""
    t_str = extract_meta_content(page_content, "og:title")
    if not t_str:
        tm = re.search(r'<title>([^<]+)</title>', page_content)
        if tm: t_str = tm.group(1)
    if t_str and '|' in t_str:
        last = t_str.split('|')[-1].strip()
        if " on Reels" in last:
            last = last.split(" on Reels")[0].strip()
        if " on reels" in last:
            last = last.split(" on reels")[0].strip()
        if last:
            try: author_name = html_lib.unescape(last).strip()
            except Exception: author_name = last
            
    if not author_name or not creator_info:
        for jp in [
            r'"owner":[^}]*?"id":"([0-9]+)"[^}]*?"name":"([^"]+)"',
            r'"owner_as_page":[^}]*?"id":"([0-9]+)"[^}]*?"name":"([^"]+)"',
            r'"video_owner":[^}]*?"id":"([0-9]+)"[^}]*?"name":"([^"]+)"'
        ]:
            jm = re.search(jp, page_content)
            if jm:
                if not creator_info:
                    creator_info = {'href': f"https://www.facebook.com/profile.php?id={jm.group(1)}", 'text': jm.group(2)}
                if not author_name:
                    author_name = jm.group(2)
                break

    if creator_info and author_name:
        creator_info['text'] = author_name
        
    return sc, creator_info

def create_fb_request_session(acc):
    s = requests.Session()
    s.cookies.update({c["name"]: c["value"] for c in acc.get("cookies", []) if "name" in c and "value" in c})
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none"
    })
    s.acc_info = acc
    return s

active_fb_req_sessions = [create_fb_request_session(a) for a in fb_accounts] if fb_accounts else []

def get_single_fb_date(shortcode):
    if not shortcode: return "Recent", 0
    sc_str = str(shortcode).strip()
    url = f"https://www.facebook.com/reel/{sc_str}/"
    req_sessions = active_fb_req_sessions if active_fb_req_sessions else [requests.Session()]
    for s in req_sessions:
        try:
            r = s.get(url, timeout=12)
            if r.status_code == 200 and r.text:
                html = r.text
                for m in re.finditer(re.escape(sc_str), html):
                    pos = m.start()
                    snippet = html[max(0, pos-2500):min(len(html), pos+2500)]
                    c_match = re.search(r'\"creation_time\":\\s*([0-9]{10})', snippet) or re.search(r'\"publish_time\":\\s*([0-9]{10})', snippet)
                    if c_match:
                        ts = int(c_match.group(1))
                        return format_ts_to_ist(ts), ts

                v_pat = rf'\"video\":\{{\"id\":\"{re.escape(sc_str)}\"[^}}]*?\"(?:creation_time|publish_time)\":\\s*([0-9]{{10}})'
                m_v = re.search(v_pat, html)
                if m_v:
                    ts = int(m_v.group(1))
                    return format_ts_to_ist(ts), ts

                v_pat2 = rf'\"(?:creation_time|publish_time)\":\\s*([0-9]{{10}})[^}}]*?\"video\":\{{\"id\":\"{re.escape(sc_str)}\"'
                m_v2 = re.search(v_pat2, html)
                if m_v2:
                    ts = int(m_v2.group(1))
                    return format_ts_to_ist(ts), ts
        except Exception:
            continue
    return "Recent", 0

def create_ig_session(acc):
    s = requests.Session()
    csrf = acc.get("csrftoken") or ""
    if not csrf:
        import secrets
        csrf = secrets.token_hex(16)
        acc["csrftoken"] = csrf

    s.cookies.set("sessionid", acc["sessionid"], domain=".instagram.com", path="/")
    s.cookies.set("csrftoken", csrf, domain=".instagram.com", path="/")
    s.cookies.set("ds_user_id", str(acc.get("user_id", "")), domain=".instagram.com", path="/")

    s.headers.update({
        "Content-Type": "application/x-www-form-urlencoded",
        "X-IG-App-ID": "936619743392459",
        "X-ASBD-ID": "129477",
        "X-CSRFToken": csrf,
        "X-Instagram-AJAX": "1",
        "X-Requested-With": "XMLHttpRequest",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Origin": "https://www.instagram.com",
        "Referer": "https://www.instagram.com/"
    })
    s.acc_info = acc
    return s

active_sessions = [create_ig_session(a) for a in ig_accounts]
session_lock = threading.RLock()

def load_saved_ig_sessions():
    global ig_accounts, active_sessions
    loaded = 0
    if os.path.exists("sessions"):
        for fname in os.listdir("sessions"):
            if fname.endswith(".json"):
                fpath = os.path.join("sessions", fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    cookies = data.get("cookies", [])
                    ck_map = {c["name"]: c["value"] for c in cookies if isinstance(c, dict) and "name" in c and "value" in c}
                    if "sessionid" in ck_map:
                        acc_id = fname[:-5]
                        acc = {
                            "id": acc_id,
                            "user_id": ck_map.get("ds_user_id", ""),
                            "sessionid": ck_map["sessionid"],
                            "csrftoken": ck_map.get("csrftoken", "")
                        }
                        if not any(a.get("id") == acc_id for a in ig_accounts):
                            ig_accounts.insert(0, acc)
                            with session_lock:
                                active_sessions.insert(0, create_ig_session(acc))
                            loaded += 1
                except Exception:
                    pass
    if loaded > 0:
        print(f"📂 Auto-loaded {loaded} saved Instagram session(s) from ./sessions/ directory.")

load_saved_ig_sessions()

def get_current_ig_account():
    with session_lock:
        return active_sessions[0].acc_info if active_sessions else None

def mark_ig_account_failed(acc_id, reason="API error"):
    global active_sessions, ig_accounts
    with session_lock:
        to_drop = [s for s in active_sessions if s.acc_info.get("id") == acc_id]
        if to_drop:
            for s in to_drop:
                if s in active_sessions:
                    active_sessions.remove(s)
        ig_accounts = [a for a in ig_accounts if a.get("id") != acc_id]
    print(f"🗑️ IG account [{acc_id}] flagged ({reason}). Automatically DELETED from pool. ({len(active_sessions)} account(s) left)")
    try:
        fpath = os.path.join("sessions", f"{acc_id}.json")
        if os.path.exists(fpath):
            os.remove(fpath)
            print(f"   🗑️ Removed local session file: {fpath}")
    except Exception:
        pass

def mark_fb_account_failed(acc_id, reason="checkpoint"):
    global fb_accounts
    fb_accounts = [a for a in fb_accounts if a.get("id") != acc_id]
    print(f"🗑️ FB account [{acc_id}] flagged ({reason}). Automatically DELETED from pool. ({len(fb_accounts)} account(s) left)")
    try:
        fpath = os.path.join("facebook_sessions", f"{acc_id}.json")
        if os.path.exists(fpath):
            os.remove(fpath)
            print(f"   🗑️ Removed local FB session file: {fpath}")
    except Exception:
        pass

login_lock = threading.RLock()
global_playwright = None
global_browser = None
global_browser_thread = None

def safe_colab_input(prompt_text=""):
    try:
        raw = input(prompt_text)
    except Exception as e:
        return ""
    if isinstance(raw, dict):
        if "value" in raw:
            return str(raw["value"] or "").strip()
        for k in ["text", "input", "data", "content", "result"]:
            if k in raw and raw[k] is not None:
                return str(raw[k]).strip()
        for v in raw.values():
            if isinstance(v, str):
                return v.strip()
        return ""
    if raw is None:
        return ""
    return str(raw).strip()

def parse_ig_cookie_input(raw_text):
    if isinstance(raw_text, dict):
        if "sessionid" in raw_text:
            raw_text = json.dumps(raw_text)
        elif "value" in raw_text:
            raw_text = str(raw_text.get("value") or "")
        else:
            raw_text = str(raw_text)
    raw_text = str(raw_text or "").strip()
    if not raw_text: return None
    sessionid = ""
    ds_user_id = ""
    csrftoken = ""
    if raw_text.startswith("[") or raw_text.startswith("{"):
        try:
            data = json.loads(raw_text)
            if isinstance(data, list):
                for c in data:
                    if c.get("name") == "sessionid": sessionid = c.get("value", "")
                    elif c.get("name") == "ds_user_id": ds_user_id = c.get("value", "")
                    elif c.get("name") == "csrftoken": csrftoken = c.get("value", "")
            elif isinstance(data, dict):
                sessionid = data.get("sessionid", "")
                ds_user_id = data.get("ds_user_id", data.get("user_id", ""))
                csrftoken = data.get("csrftoken", "")
        except Exception: pass
    if not sessionid:
        m_sess = re.search(r'sessionid=([^;\s]+)', raw_text)
        if m_sess: sessionid = m_sess.group(1).strip('"').strip("'")
        m_uid = re.search(r'ds_user_id=([^;\s]+)', raw_text)
        if m_uid: ds_user_id = m_uid.group(1).strip('"').strip("'")
        m_csrf = re.search(r'csrftoken=([^;\s]+)', raw_text)
        if m_csrf: csrftoken = m_csrf.group(1).strip('"').strip("'")
    if not sessionid and len(raw_text) >= 20 and not raw_text.startswith("http") and " " not in raw_text:
        sessionid = raw_text.strip('"').strip("'")
    if sessionid and not ds_user_id:
        p0 = sessionid.split("%3A")[0].split(":")[0]
        if p0.isdigit(): ds_user_id = p0
    if not csrftoken:
        import secrets
        csrftoken = secrets.token_hex(16)
    return {"sessionid": sessionid, "user_id": ds_user_id, "csrftoken": csrftoken} if sessionid else None

def register_new_ig_account(acc):
    global ig_accounts, active_sessions
    acc_id = acc.get("id") or f"acc_{acc.get('user_id') or int(time.time())}"
    acc["id"] = acc_id
    print(f"\\n✅ Successfully registered Instagram account: [{acc['id']}] (User ID: {acc.get('user_id', 'Unknown')})")
    print("🔑 System will use this account for scraping reels and profiles!")
    try:
        os.makedirs("sessions", exist_ok=True)
        with open(os.path.join("sessions", f"{acc['id']}.json"), "w", encoding="utf-8") as fp:
            json.dump({
                "cookies": [
                    {"name": "sessionid", "value": acc["sessionid"], "domain": ".instagram.com", "path": "/"},
                    {"name": "csrftoken", "value": acc.get("csrftoken", ""), "domain": ".instagram.com", "path": "/"},
                    {"name": "ds_user_id", "value": str(acc.get("user_id", "")), "domain": ".instagram.com", "path": "/"}
                ]
            }, fp)
    except Exception: pass
    with session_lock:
        ig_accounts = [a for a in ig_accounts if a.get("id") != acc["id"]]
        ig_accounts.insert(0, acc)
        active_sessions = [s for s in active_sessions if s.acc_info.get("id") != acc["id"]]
        new_sess = create_ig_session(acc)
        active_sessions.insert(0, new_sess)
    print(f"⚡ Active session pool updated ({len(active_sessions)} account(s) ready).")

def ensure_playwright():
    try:
        from playwright.sync_api import sync_playwright
        return sync_playwright
    except ImportError:
        print("⚙️ Initializing Cloud Browser Engine (Playwright)...")
        os.system("pip install playwright -q && playwright install chromium && playwright install-deps chromium")
        from playwright.sync_api import sync_playwright
        return sync_playwright

def automated_ig_login(username, password, current_browser=None, p_instance=None):
    try:
        import asyncio
        loop = asyncio.get_running_loop()
    except (RuntimeError, AttributeError):
        loop = None

    if loop and loop.is_running():
        res_acc = None
        def _th_worker():
            nonlocal res_acc
            res_acc = automated_ig_login(username, password, current_browser=None, p_instance=None)
        th = threading.Thread(target=_th_worker)
        th.start()
        th.join()
        return res_acc

    print(f"🤖 Logging into Instagram as @{username}...")
    browser = None
    own_browser = False
    own_p = False
    p_ctx = None
    try:
        if not current_browser and not p_instance:
            try:
                sync_p = ensure_playwright()
                p_ctx = sync_p()
                p_instance = p_ctx.start()
                own_p = True
            except Exception as e_p:
                print(f"❌ Could not initialize browser engine: {e_p}")
                return None

        if current_browser:
            context = current_browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
        elif p_instance:
            browser = p_instance.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox", "--disable-setuid-sandbox"]
            )
            own_browser = True
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
        else:
            return None

        page = context.new_page()
        page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3000)

        # Dismiss cookie banners if present
        for btn_sel in [
            'button:has-text("Allow all cookies")',
            'button:has-text("Allow essential and optional cookies")',
            'button:has-text("Only allow essential cookies")',
            'button:has-text("Decline optional cookies")',
            'button:has-text("Accept")',
            'button:has-text("Allow")',
            'button:has-text("स्वीकार करें")'
        ]:
            try:
                b_el = page.locator(btn_sel).first
                if b_el.count() > 0 and b_el.is_visible():
                    b_el.click(timeout=2500)
                    page.wait_for_timeout(1000)
                    break
            except Exception: pass

        # Robust selectors for modern unified meta login (email/pass) and traditional login (username/password)
        u_sel = 'input[name="email"], input[name="username"], input[type="text"], input[autocomplete="username"]'
        p_sel = 'input[name="pass"], input[name="password"], input[type="password"], input[autocomplete="current-password"]'
        sub_sel = 'button[type="submit"], input[type="submit"], button:has-text("Log in"), button:has-text("Log In"), button:has-text("लॉग इन करें"), form [type="submit"]'

        u_field = None
        p_field = None
        try:
            u_field = page.wait_for_selector(u_sel, timeout=25000)
            p_field = page.wait_for_selector(p_sel, timeout=25000)
        except Exception:
            try:
                page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3000)
                u_field = page.wait_for_selector(u_sel, timeout=15000)
                p_field = page.wait_for_selector(p_sel, timeout=15000)
            except Exception: pass

        if not u_field or not p_field:
            print(f"❌ Login input fields not found on page ({page.url}).")
            context.close()
            return None

        # Remove any blocking dialogs or overlays
        try:
            page.evaluate("""() => {
                const overlays = document.querySelectorAll('div[role="dialog"], div[class*="backdrop"], div[class*="overlay"], div[aria-modal="true"]');
                for (const o of overlays) {
                    const btns = o.querySelectorAll('button, div[role="button"]');
                    let dismissed = false;
                    for (const b of btns) {
                        const t = (b.innerText || b.value || '').toLowerCase();
                        if (t.includes('allow') || t.includes('accept') || t.includes('decline') || t.includes('close') || t.includes('not now')) {
                            b.click();
                            dismissed = true;
                            break;
                        }
                    }
                    if (!dismissed) o.remove();
                }
            }""")
        except Exception: pass

        try:
            u_field.fill(username, force=True)
        except Exception:
            try: page.evaluate(f"el => {{ el.value = {json.dumps(username)}; el.dispatchEvent(new Event('input', {{bubbles: true}})); }}", u_field)
            except Exception: pass

        page.wait_for_timeout(500)

        try:
            p_field.fill(password, force=True)
        except Exception:
            try: page.evaluate(f"el => {{ el.value = {json.dumps(password)}; el.dispatchEvent(new Event('input', {{bubbles: true}})); }}", p_field)
            except Exception: pass

        page.wait_for_timeout(800)

        # Submit via Enter key or submit button with force
        try:
            p_field.press("Enter")
        except Exception: pass

        try:
            sub_btn = page.locator(sub_sel).first
            if sub_btn.count() > 0:
                sub_btn.click(force=True, timeout=3000)
        except Exception: pass

        # Wait up to 10s for page transition away from login form or to codeentry/checkpoint
        for _ in range(10):
            page.wait_for_timeout(1000)
            u_check = page.url.lower()
            if any(k in u_check for k in ["codeentry", "auth_platform", "two_factor", "checkpoint", "challenge", "two_step_verification"]):
                break
            if "/accounts/login" not in u_check:
                break
            try:
                err_box = page.locator('div[role="alert"], p[role="alert"], div[id*="error"]').first
                if err_box.count() > 0 and err_box.is_visible():
                    break
            except Exception: pass

        # Check for incorrect login credentials
        body_text_init = page.evaluate("() => document.body ? document.body.innerText : ''").lower()
        if "login information you entered is incorrect" in body_text_init or "password was incorrect" in body_text_init:
            print("⚠️ Instagram: The login information you entered is incorrect. Please double check username and password.")
            context.close()
            return None

        # Check if there is a trigger button to request sending code (SMS/Email/WhatsApp)
        for send_sel in [
            'button:has-text("Send Security Code")',
            'button:has-text("Send confirmation")',
            'button:has-text("Send SMS")',
            'button:has-text("Send code")',
            'button:has-text("Get Code")',
            'button:has-text("Continue")',
            'button:has-text("Next")',
            'button:has-text("कोड भेजें")',
            'button:has-text("आगे बढ़ें")'
        ]:
            try:
                s_btn = page.locator(send_sel).first
                if s_btn.count() > 0 and s_btn.is_visible():
                    has_input = page.locator('input[name="code"], input[name="verificationCode"], input[autocomplete="one-time-code"], input[inputmode="numeric"]').count() > 0
                    btn_text = (s_btn.inner_text() or "").lower()
                    if not has_input or "send" in btn_text or "कोड" in btn_text:
                        print(f"📲 Triggering verification code delivery ({btn_text})...")
                        s_btn.click(timeout=3000)
                        page.wait_for_timeout(3500)
                        break
            except Exception: pass

        def check_is_code_entry_page():
            u = page.url.lower()
            if any(k in u for k in ["codeentry", "auth_platform", "two_factor", "checkpoint", "challenge", "two_step_verification"]):
                return True
            try:
                b_text = (page.evaluate("() => document.body ? document.body.innerText : ''") or "").lower()
                if any(phrase in b_text for phrase in [
                    "enter the 6-digit", "enter your 6-digit", "six-digit code", "6-digit code",
                    "security code", "confirmation code", "verification code", "check your whatsapp",
                    "check your sms", "check your text messages", "check your email", "सुरक्षा कोड", "कोड दर्ज करें"
                ]):
                    return True
            except Exception: pass
            return False

        code_input_selectors = [
            'input[name="code"]',
            'input[name="verificationCode"]',
            'input[name="verification_code"]',
            'input[name="security_code"]',
            'input[name="securityCode"]',
            'input[name="approvals_code"]',
            'input[name="confirmation_code"]',
            'input[name="sms_code"]',
            'input[autocomplete="one-time-code"]',
            'input[inputmode="numeric"]',
            'input[pattern="[0-9]*"]',
            'input[type="tel"]',
            'input[type="number"]',
            'input[placeholder*="code" i]',
            'input[placeholder*="Code" i]',
            'input[placeholder*="######"]',
            'input[aria-label*="code" i]',
            'input[aria-label*="Code" i]',
            'form input[type="text"]',
            'input[type="text"]'
        ]

        def find_code_input():
            for sel in code_input_selectors:
                try:
                    cands = page.locator(sel)
                    for i in range(min(cands.count(), 3)):
                        el = cands.nth(i)
                        if el.is_visible() and el.is_enabled():
                            n = (el.get_attribute("name") or "").lower()
                            t = (el.get_attribute("type") or "").lower()
                            if n not in ["username", "email", "pass", "password"] and t != "hidden":
                                return el
                except Exception: pass
            return None

        # Handle Code Entry Verification
        if check_is_code_entry_page():
            print("\\n" + "="*70)
            print("🔐 INSTAGRAM CODE VERIFICATION REQUIRED")
            print("📲 Instagram has sent a security verification code (via SMS, WhatsApp, or App).")
            print("👉 Check your phone, WhatsApp, or Email and enter the code below:")
            print("="*70)

            for otp_attempt in range(3):
                target_field = find_code_input()
                if not target_field:
                    page.wait_for_timeout(2000)
                    target_field = find_code_input()

                prompt_msg = "\\n👉 Enter the 6-digit verification code (or 'skip' to cancel): " if otp_attempt == 0 else \
                             "\\n👉 Please re-enter the verification code (or 'skip' to cancel): "
                otp = safe_colab_input(prompt_msg).strip()

                if not otp or otp.lower() in ["skip", "q", "quit", "n", "no"]:
                    print("⚠️ Verification code entry skipped by user.")
                    break

                try:
                    if target_field:
                        target_field.click(force=True)
                        target_field.fill("")
                        target_field.fill(otp, force=True)
                    else:
                        page.keyboard.type(otp)
                except Exception:
                    try: page.keyboard.type(otp)
                    except Exception: pass

                page.wait_for_timeout(500)

                try:
                    if target_field: target_field.press("Enter")
                    else: page.keyboard.press("Enter")
                except Exception: pass

                for btn_sel in [
                    'button[type="submit"]',
                    'button:has-text("Continue")',
                    'button:has-text("Submit")',
                    'button:has-text("Confirm")',
                    'button:has-text("Next")',
                    'div[role="button"]:has-text("Continue")',
                    'div[role="button"]:has-text("Confirm")',
                    'div[role="button"]:has-text("Submit")',
                    'button:has-text("आगे बढ़ें")',
                    'button:has-text("पुष्टि करें")'
                ]:
                    try:
                        b = page.locator(btn_sel).first
                        if b.count() > 0 and b.is_visible():
                            b.click(timeout=2500, force=True)
                            break
                    except Exception: pass

                print("⏳ Verifying code with Instagram...")
                page.wait_for_timeout(7000)

                # Dismiss 'Save your login info', 'Trust this device', or 'Not now' prompts
                for post_sel in [
                    'button:has-text("Trust this device")',
                    'button:has-text("Trust")',
                    'button:has-text("Save info")',
                    'button:has-text("Not now")',
                    'button:has-text("Later")',
                    'button:has-text("Dismiss")',
                    'div[role="button"]:has-text("Not now")',
                    'div[role="button"]:has-text("Save info")',
                    'button:has-text("बाद में")'
                ]:
                    try:
                        p_btn = page.locator(post_sel).first
                        if p_btn.count() > 0 and p_btn.is_visible():
                            p_btn.click(timeout=2000)
                            page.wait_for_timeout(1500)
                    except Exception: pass

                # Check if sessionid captured
                cookies_now = context.cookies()
                ck_now = {c["name"]: c["value"] for c in cookies_now if "name" in c and "value" in c}
                if "sessionid" in ck_now:
                    print("🎉 Verification code accepted! Logged in successfully.")
                    break

                if check_is_code_entry_page():
                    print("⚠️ That code wasn't accepted or may have expired.")
                else:
                    break

        # Dismiss any remaining 'Save info' or 'Not now' prompts
        try:
            page.evaluate("""() => {
                const btns = Array.from(document.querySelectorAll('button, div[role="button"]'));
                for (const b of btns) {
                    const t = (b.innerText || '').toLowerCase();
                    if (t.includes('not now') || t.includes('save info') || t.includes('dismiss') || t.includes('बाद में')) {
                        b.click();
                    }
                }
            }""")
            page.wait_for_timeout(1500)
        except Exception: pass

        cookies = context.cookies()
        ck_map = {c["name"]: c["value"] for c in cookies if "name" in c and "value" in c}
        if "sessionid" in ck_map:
            print(f"🎉 Successfully logged in as @{username}!")
            csrf_val = ck_map.get("csrftoken") or ""
            if not csrf_val:
                import secrets
                csrf_val = secrets.token_hex(16)
            acc = {
                "id": f"acc_{username}",
                "user_id": ck_map.get("ds_user_id", ""),
                "sessionid": ck_map["sessionid"],
                "csrftoken": csrf_val
            }
            context.close()
            return acc
        else:
            print(f"❌ Could not capture session. Current URL: {page.url}")
            context.close()
            return None
    except Exception as e:
        print(f"❌ Automated login error: {e}")
        return None
    finally:
        try:
            if own_browser and browser: browser.close()
        except Exception: pass
        try:
            if own_p and p_instance: p_instance.stop()
        except Exception: pass

def prompt_user_ig_login(p_instance=None, current_browser=None):
    try:
        display(HTML("""
        <div style="background: #450a0a; border: 2px solid #ef4444; color: #fecaca; padding: 16px; border-radius: 10px; margin: 12px 0; font-family: sans-serif;">
            <h3 style="margin: 0 0 8px 0; color: #fca5a5;">🚨 Instagram Account Flagged & Deleted</h3>
            <p style="margin: 0; font-size: 14px;">All active accounts were flagged and deleted. Please log in with your account below to continue scraping without losing progress.</p>
        </div>
        """))
    except Exception: pass

    print("\\n" + "="*70)
    print("🚨 INSTAGRAM ACCOUNT FLAGGED & DELETED!")
    print("👉 Scraping is PAUSED. Please enter your Instagram login to continue:")
    print("   • Method 1: Enter Username -> [ENTER ↵] -> enter Password -> [ENTER ↵]")
    print("   • Method 2: Or directly paste your sessionid cookie into Step 1")
    print("="*70)

    uname = safe_colab_input("\\n👉 Step 1/2 - Instagram Username (or paste sessionid, then press ENTER ↵): ")
    if not uname or uname.lower() in ["skip", "n", "no", "q", "quit"]:
        print("⚠️ Skipped login. No active accounts available.")
        return None

    # If someone directly pastes sessionid into username field
    direct_acc = parse_ig_cookie_input(uname)
    if direct_acc and len(uname) > 15:
        acc_id = f"acc_{direct_acc['user_id'] or int(time.time())}"
        direct_acc["id"] = acc_id
        register_new_ig_account(direct_acc)
        return direct_acc

    pwd = safe_colab_input("👉 Step 2/2 - Instagram Password (then press ENTER ↵): ")

    if not pwd:
        print("⚠️ No password provided. Skipping login.")
        return None

    curr_b = current_browser or (global_browser if threading.current_thread() == global_browser_thread else None)
    curr_p = p_instance or (global_playwright if threading.current_thread() == global_browser_thread else None)

    acc = None
    if curr_b:
        try:
            acc = automated_ig_login(uname, pwd, current_browser=curr_b)
        except Exception as e_b:
            print(f"⚠️ Active browser login notice: {e_b}. Retrying in isolated login thread...")
            acc = None
            if curr_p:
                try:
                    acc = automated_ig_login(uname, pwd, p_instance=curr_p)
                except Exception:
                    acc = None
    elif curr_p:
        try:
            acc = automated_ig_login(uname, pwd, p_instance=curr_p)
        except Exception as e_p:
            print(f"⚠️ Browser engine login notice: {e_p}")
            acc = None
    else:
        def _thread_login():
            nonlocal acc
            try:
                acc = automated_ig_login(uname, pwd)
            except Exception as e_th:
                print(f"❌ Login error in isolated thread: {e_th}")

        t_login = threading.Thread(target=_thread_login)
        t_login.start()
        t_login.join()

    if acc:
        register_new_ig_account(acc)
        return acc

    print("❌ Login failed. Please check credentials or retry.")
    return None

def setup_user_ig_accounts():
    global ig_accounts, active_sessions
    try:
        display(HTML("""
        <div style="background: linear-gradient(135deg, #1e1b4b 0%, #31104b 100%); border: 2px solid #8b5cf6; color: #f5f3ff; padding: 18px; border-radius: 12px; margin: 15px 0; font-family: 'Segoe UI', sans-serif;">
            <div style="display: flex; align-items: center; justify-content: space-between;">
                <h3 style="margin: 0; color: #c4b5fd; font-size: 18px;">📸 Instagram Account Login & Setup</h3>
                <span style="background: #4c1d95; color: #ddd6fe; font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 12px; border: 1px solid #7c3aed;">Active Accounts Required</span>
            </div>
            <p style="margin: 8px 0 0 0; font-size: 13.5px; color: #e2e8f0; line-height: 1.5;">
                Scraping Instagram requires active, unflagged accounts. You can log in your account(s) using Username & Password (with 2FA support), paste your <code>sessionid</code> cookie, or continue with the default account pool.
            </p>
        </div>
        """))
    except Exception: pass

    while True:
        with session_lock:
            cur_count = len(active_sessions)
            acc_names = [a.get("id", "acc") for a in ig_accounts]

        print("\\n" + "="*70)
        print("📸 INSTAGRAM ACCOUNT CONFIGURATION")
        print(f"⚡ Current Account Pool: {cur_count} active account(s) {acc_names[:5]}")
        print("="*70)
        print("👉 Choose an option:")
        print("   [1] Log in with Instagram Username & Password (with 2FA support)")
        print("   [2] Paste Instagram sessionid / Cookie directly (Instant & Recommended)")
        print("   [3] Continue with current account pool (Default - Press ENTER ↵)")
        print("="*70)

        choice = safe_colab_input("👉 Enter choice [1/2/3] (or paste sessionid directly, then ENTER ↵): ").strip()

        # Handle direct paste of sessionid or cookie JSON into choice prompt
        direct_acc = parse_ig_cookie_input(choice)
        if direct_acc and len(choice) > 15:
            acc_id = f"acc_{direct_acc['user_id'] or int(time.time())}"
            direct_acc["id"] = acc_id
            register_new_ig_account(direct_acc)
        elif choice == "1":
            print("\\n🔐 Automated Instagram Login (Headless Browser)")
            uname = safe_colab_input("👉 Enter Instagram Username: ").strip()
            if not uname:
                print("⚠️ Username cannot be empty. Returning to menu.")
                continue
            pwd = safe_colab_input("👉 Enter Instagram Password: ").strip()
            if not pwd:
                print("⚠️ Password cannot be empty. Returning to menu.")
                continue

            print(f"⏳ Logging in as @{uname}...")
            acc = automated_ig_login(uname, pwd)
            if acc:
                register_new_ig_account(acc)
            else:
                print("❌ Login failed. You can retry with Option 1 or paste your sessionid with Option 2.")
        elif choice == "2":
            print("\\n🔑 Cookie Login (Paste sessionid or exported cookies)")
            print("   Tip: Open Instagram in your browser -> Inspect -> Application -> Cookies -> Copy 'sessionid'")
            raw_ck = safe_colab_input("👉 Paste sessionid or cookie string/JSON: ").strip()
            if not raw_ck:
                print("⚠️ No cookie provided.")
                continue
            acc = parse_ig_cookie_input(raw_ck)
            if acc:
                uid_str = acc.get("user_id") or str(int(time.time()))
                acc["id"] = f"acc_{uid_str}"
                register_new_ig_account(acc)
            else:
                print("❌ Could not parse valid sessionid from input. Please try again.")
        elif choice in ["3", "", "skip", "continue", "next", "c", "q", "quit"]:
            if cur_count == 0:
                print("⚠️ Warning: No active Instagram accounts in pool. Scraping may fail if not logged in.")
                confirm = safe_colab_input("👉 Are you sure you want to proceed without adding an account? [y/N]: ").strip().lower()
                if confirm not in ["y", "yes"]:
                    continue
            print(f"🚀 Proceeding to scraping with {cur_count} active account(s).\\n")
            break
        else:
            print("⚠️ Invalid choice. Please select 1, 2, or 3.")
            continue

        more = safe_colab_input("\\n➕ Would you like to add another Instagram account? [y/N]: ").strip().lower()
        if more not in ["y", "yes"]:
            print(f"🚀 Done! Ready to scrape with {len(active_sessions)} active Instagram account(s).\\n")
            break

def prompt_user_fb_login(p_instance=None, current_browser=None):
    print("\\n" + "="*70)
    print("🚨 ALL FACEBOOK ACCOUNTS ARE BLOCKED / FLAGGED AND DELETED!")
    print("👉 You can provide a Facebook session to continue scraping:")
    print("   [1] Paste c_user & xs cookies (or full cookie string)")
    print("   [2] Open Chrome Browser Window (Manual Facebook login on screen)")
    print("   [n] No / Skip (Stop scraping Facebook)")
    print("="*70)
    choice = safe_colab_input("\\n👉 Choose option [1/2/n] or paste cookie string directly: ")
    if choice.lower() in ["n", "no", "skip", "q", "quit"]:
        return None
    if choice == "1" or len(choice) > 10:
        raw = choice if len(choice) > 10 else safe_colab_input("👉 Paste Facebook cookies: ")
        m_cuser = re.search(r'c_user=([^;\s]+)', raw)
        m_xs = re.search(r'xs=([^;\s]+)', raw)
        m_fr = re.search(r'fr=([^;\s]+)', raw)
        m_datr = re.search(r'datr=([^;\s]+)', raw)
        c_user = m_cuser.group(1) if m_cuser else ""
        xs = m_xs.group(1) if m_xs else ""
        if not c_user and raw.isdigit(): c_user = raw
        if c_user and xs:
            fb_ck = [
                {"name": "c_user", "value": c_user, "domain": ".facebook.com", "path": "/"},
                {"name": "xs", "value": xs, "domain": ".facebook.com", "path": "/"}
            ]
            if m_fr: fb_ck.append({"name": "fr", "value": m_fr.group(1), "domain": ".facebook.com", "path": "/"})
            if m_datr: fb_ck.append({"name": "datr", "value": m_datr.group(1), "domain": ".facebook.com", "path": "/"})
            new_acc = {"id": f"account_{c_user}", "cookies": fb_ck}
            fb_accounts.append(new_acc)
            print(f"✅ Registered Facebook account for c_user: {c_user}")
            return new_acc
    elif choice == "2":
        if p_instance:
            try:
                b = p_instance.chromium.launch(headless=False)
                c = b.new_context(viewport={"width": 1280, "height": 800}, user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0")
                pg = c.new_page()
                pg.goto("https://www.facebook.com/")
                print("👉 Log in on screen. Auto-detecting login...")
                st = time.time()
                while time.time() - st < 300:
                    time.sleep(2)
                    if pg.is_closed(): break
                    cks = c.cookies()
                    names = {x["name"] for x in cks}
                    if "c_user" in names and "xs" in names:
                        c_user_val = next(x["value"] for x in cks if x["name"] == "c_user")
                        fb_ck = [x for x in cks if x["name"] in ["datr", "sb", "c_user", "fr", "xs"]]
                        new_acc = {"id": f"account_{c_user_val}", "cookies": fb_ck}
                        fb_accounts.append(new_acc)
                        print(f"✅ Logged in as FB ID: {c_user_val}")
                        b.close()
                        return new_acc
                try: b.close()
                except Exception: pass
            except Exception as e:
                print(f"⚠️ Cannot open browser: {e}")
    return None

def get_single_reel_stat(shortcode):
    max_attempts = max(len(ig_accounts) * 2 + 2, 6)
    payload = {
        "variables": json.dumps({
            "shortcode": shortcode,
            "fetch_tagged_user_count": None,
            "hoisted_comment_id": None,
            "hoisted_reply_id": None
        }),
        "doc_id": "10015901848480474"
    }
    for attempt in range(max_attempts):
        with session_lock:
            has_sess = len(active_sessions) > 0
        if not has_sess:
            with login_lock:
                with session_lock:
                    still_empty = (len(active_sessions) == 0)
                if still_empty:
                    print(f"\\n🚨 All Instagram sessions were flagged/deleted during reel stat lookup.")
                    new_acc = prompt_user_ig_login()
                    if not new_acc:
                        return None
        with session_lock:
            if not active_sessions: return None
            session = active_sessions[0]
            active_sessions.append(active_sessions.pop(0))
        try:
            r = session.post("https://www.instagram.com/graphql/query", data=payload, timeout=12)
            is_checkpoint = (
                r.status_code in [401, 403] or
                "checkpoint_required" in r.text or
                "login_required" in r.text or
                "user_has_logged_out" in r.text
            )
            if is_checkpoint:
                mark_ig_account_failed(session.acc_info.get("id"), reason=f"HTTP {r.status_code} / checkpoint")
                continue

            if r.status_code != 200:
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
                    "Date": format_ts_to_ist(ts),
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

sync_playwright = ensure_playwright()

print("📁 Please upload your Excel (.xlsx) file containing Instagram or Facebook reel links:")
uploaded = files.upload()

if uploaded:
    fname = list(uploaded.keys())[0]
    df = pd.read_excel(fname, header=None) if fname.endswith(('.xlsx', '.xls')) else pd.read_csv(fname, header=None)
    all_raw_urls = list(dict.fromkeys([cell.strip() for _, r in df.iterrows() for cell in r if isinstance(cell, str) and ("instagram.com" in cell or "facebook.com" in cell or "fb.watch" in cell)]))
    
    ig_urls = [u for u in all_raw_urls if "instagram.com" in u.lower()]
    fb_urls = [u for u in all_raw_urls if any(k in u.lower() for k in ["facebook.com", "fb.watch", "fb.com"])]
    
    print(f"\\n🔍 Platform Detection: {len(ig_urls)} Instagram URL(s) | {len(fb_urls)} Facebook URL(s)\\n")
    all_combined_results = []

    if ig_urls:
        setup_user_ig_accounts()

    def unified_browser_worker():
        global global_playwright, global_browser, global_browser_thread
        with sync_playwright() as p:
            global_playwright = p
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox", "--disable-setuid-sandbox"]
            )
            global_browser = browser
            global_browser_thread = threading.current_thread()
            
            # --- 1. INSTAGRAM PIPELINE ---
            if ig_urls:
                print(f"📸 Starting Instagram Turbo Scrape for {len(ig_urls)} pages...")
                current_browser_acc = None
                ig_context = None
                ig_page = None

                def setup_ig_browser(acc_info):
                    nonlocal ig_context, ig_page, current_browser_acc
                    try:
                        if ig_page: ig_page.close()
                        if ig_context: ig_context.close()
                    except Exception: pass

                    ig_context = browser.new_context(
                        viewport={"width": 1280, "height": 720},
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"
                    )
                    if acc_info:
                        ig_context.add_cookies([
                            {"name": "sessionid", "value": acc_info["sessionid"], "domain": ".instagram.com", "path": "/"},
                            {"name": "csrftoken", "value": acc_info["csrftoken"], "domain": ".instagram.com", "path": "/"},
                            {"name": "ds_user_id", "value": str(acc_info["user_id"]), "domain": ".instagram.com", "path": "/"}
                        ])
                        current_browser_acc = acc_info
                        print(f"🔑 Browser context loaded with IG account: [{acc_info.get('id')}]")
                    else:
                        current_browser_acc = None
                        print("⚠️ Browser running without IG session cookies.")
                    ig_page = ig_context.new_page()

                def is_ig_blocked(page):
                    u = page.url.lower()
                    if any(k in u for k in ["/accounts/login", "auth_platform", "codeentry", "challenge", "checkpoint"]):
                        return True
                    try:
                        title_body = (page.evaluate("() => (document.title || '') + ' ' + (document.body ? document.body.innerText.substring(0, 400) : '')") or "").lower()
                        if "checkpoint" in title_body or "recaptcha" in title_body or "confirm it's you" in title_body:
                            return True
                    except Exception: pass
                    return False

                def switch_to_next_ig_account(reason="checkpoint"):
                    nonlocal current_browser_acc
                    bad_id = current_browser_acc.get("id") if current_browser_acc else "current"
                    print(f"🚨 Browser encountered {reason} on IG account [{bad_id}]. Automatically DELETING...")
                    mark_ig_account_failed(bad_id, reason=reason)
                    next_acc = get_current_ig_account()
                    if not next_acc:
                        print(f"⚠️ No backup Instagram accounts in pool. Requesting user login...")
                        next_acc = prompt_user_ig_login(p_instance=p, current_browser=browser)
                    if next_acc:
                        print(f"🔄 Activating Instagram account in browser: [{next_acc.get('id')}]")
                        setup_ig_browser(next_acc)
                        return True
                    else:
                        print("❌ No Instagram account available.")
                        setup_ig_browser(None)
                        return False

                # Initial browser setup with first available healthy account
                setup_ig_browser(get_current_ig_account())
                ordered_sc_list = []
                ig_target_ts = {}
                
                for idx, target_url in enumerate(ig_urls, 1):
                    target_sc = extract_shortcode(target_url)
                    if not target_sc: continue
                    
                    # Ensure browser is synced with active account
                    cur_active = get_current_ig_account()
                    if cur_active and current_browser_acc and cur_active.get("id") != current_browser_acc.get("id"):
                        setup_ig_browser(cur_active)
                        
                    info = get_single_reel_stat(target_sc)
                    if not info and ig_page:
                        try:
                            b_res = ig_page.evaluate("""
                                async (sc) => {
                                    try {
                                        const csrf = document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || "";
                                        const res = await fetch("https://www.instagram.com/graphql/query", {
                                            method: "POST",
                                            headers: {
                                                "Content-Type": "application/x-www-form-urlencoded",
                                                "X-CSRFToken": csrf,
                                                "X-Instagram-AJAX": "1",
                                                "X-Requested-With": "XMLHttpRequest",
                                                "X-IG-App-ID": "936619743392459",
                                                "X-ASBD-ID": "129477"
                                            },
                                            body: new URLSearchParams({
                                                variables: JSON.stringify({
                                                    shortcode: sc,
                                                    fetch_tagged_user_count: null,
                                                    hoisted_comment_id: null,
                                                    hoisted_reply_id: null
                                                }),
                                                doc_id: "10015901848480474"
                                            }).toString()
                                        });
                                        if (!res.ok) return null;
                                        const json = await res.json();
                                        const m = json?.data?.xdt_shortcode_media;
                                        if (!m) return null;
                                        return {
                                            author: m.owner?.username || "",
                                            timestamp: m.taken_at_timestamp || 0,
                                            plays: m.video_play_count || 0,
                                            views: m.video_view_count || 0,
                                            likes: m.edge_media_preview_like?.count || 0,
                                            comments: m.edge_media_to_parent_comment?.count || 0
                                        };
                                    } catch(e) { return null; }
                                }
                            """, target_sc)
                            if b_res and b_res.get("author"):
                                ts = b_res.get("timestamp", 0)
                                plays = b_res.get("plays", 0)
                                views = b_res.get("views", 0)
                                info = {
                                    "Author": b_res["author"],
                                    "Reel Link": f"https://www.instagram.com/reels/{target_sc}/",
                                    "Plays": plays,
                                    "Date": format_ts_to_ist(ts),
                                    "Views": views,
                                    "Hook %": f"{(views/plays*100):.2f}%" if plays > 0 else "0.00%",
                                    "Likes": b_res.get("likes", 0),
                                    "Comments": b_res.get("comments", 0),
                                    "Platform": "Instagram",
                                    "Shortcode": target_sc,
                                    "_timestamp": ts
                                }
                        except Exception: pass

                    if not info and ig_page:
                        try:
                            ig_page.goto(f"https://www.instagram.com/reel/{target_sc}/", wait_until="domcontentloaded", timeout=30000)
                            ig_page.wait_for_timeout(2500)
                            dom_author = ig_page.evaluate("""() => {
                                const a = document.querySelector('header a, span > a[role="link"]');
                                return a ? (a.innerText || '').trim().replace(/^@/, '') : '';
                            }""")
                            if dom_author and not is_ig_blocked(ig_page):
                                info = {
                                    "Author": dom_author,
                                    "Reel Link": f"https://www.instagram.com/reels/{target_sc}/",
                                    "Plays": 0,
                                    "Date": "Recent",
                                    "Views": 0,
                                    "Hook %": "0.00%",
                                    "Likes": 0,
                                    "Comments": 0,
                                    "Platform": "Instagram",
                                    "Shortcode": target_sc,
                                    "_timestamp": 0
                                }
                        except Exception: pass

                    if not info:
                        print(f"[{idx}/{len(ig_urls)}] ❌ Could not resolve target reel {target_sc}. Skipping and moving to next...")
                        ig_scrape_status[f"reel_{target_sc}"] = f"Reel lookup failed ({target_sc})"
                        continue
                        
                    username = info["Author"]
                    ig_target_ts[username] = info.get("_timestamp", 0)
                    print(f"[{idx}/{len(ig_urls)}] Scanning IG @{username} down to target reel: {target_sc} (Date: {info['Date']})...")
                    target_profile_url = f"https://www.instagram.com/{username}/reels/"
                    
                    # Navigate with auto-switch retry
                    nav_ok = False
                    for _ in range(len(ig_accounts) + 2):
                        try:
                            ig_page.goto(target_profile_url, wait_until="domcontentloaded", timeout=45000)
                            ig_page.wait_for_timeout(2500)
                            if is_ig_blocked(ig_page):
                                if not switch_to_next_ig_account(reason="profile checkpoint"):
                                    break
                                continue
                            if f"/{username.lower()}/" not in ig_page.url.lower():
                                ig_page.goto(target_profile_url, wait_until="domcontentloaded", timeout=45000)
                                ig_page.wait_for_timeout(2500)
                                if is_ig_blocked(ig_page):
                                    if not switch_to_next_ig_account(reason="profile checkpoint"):
                                        break
                                    continue
                            nav_ok = True
                            break
                        except Exception as e:
                            print(f"   ⚠️ Navigation error: {e}")
                            break
                            
                    try:
                        ig_page.evaluate("""() => {
                            const btns = Array.from(document.querySelectorAll('button, div[role="button"]'));
                            for (const b of btns) {
                                const t = (b.innerText || '').toLowerCase();
                                if (t.includes('not now') || t.includes('dismiss') || t.includes('close') || t.includes('बाद में')) {
                                    b.click();
                                }
                            }
                        }""")
                    except Exception: pass
                    
                    collected = []
                    found = False
                    scrolls = 0
                    while not found and scrolls < 200:
                        if is_ig_blocked(ig_page):
                            print("🚨 Session interrupted by checkpoint during scroll.")
                            if switch_to_next_ig_account(reason="scroll checkpoint"):
                                print(f"🔄 Resuming scroll for @{username} with active account [{current_browser_acc.get('id')}]...")
                                try:
                                    ig_page.goto(target_profile_url, wait_until="domcontentloaded", timeout=45000)
                                    ig_page.wait_for_timeout(2500)
                                except Exception as e:
                                    print(f"⚠️ Profile reload error: {e}")
                                continue
                            else:
                                break
                        batch = ig_page.evaluate("""() => Array.from(document.querySelectorAll("a")).filter(a => (a.href.includes("/reel/") || a.href.includes("/p/")) && !a.href.includes("/audio/")).map(a => a.href.split("/").filter(Boolean).pop())""")
                        for sc in batch:
                            if sc and sc not in collected:
                                collected.append(sc)
                                if sc == target_sc: found = True; break
                        if found: break
                        ig_page.mouse.wheel(0, 2500)
                        ig_page.wait_for_timeout(800)
                        scrolls += 1
                    if target_sc in collected:
                        t_idx = collected.index(target_sc)
                        final_scs = collected[:t_idx + 1] if Include_Target_Reel else collected[:t_idx]
                        print(f"   🎯 Successfully reached target reel: {target_sc} (Position: {t_idx + 1}). Scraped {len(final_scs)} reels.")
                        ordered_sc_list.extend(final_scs)
                        ig_scrape_status[username] = "Success"
                    else:
                        print(f"\\n   ❌ Target reel [{target_sc}] was NOT reached for @{username} (could not get target link)!")
                        print(f"   ⚠️ Discarding {len(collected)} scanned reels — 0 reels will be output for this account because target reel was not reached.\\n")
                        final_scs = []
                        ig_scrape_status[username] = f"Target Reel Not Found ({target_sc})"
                try: ig_context.close()
                except Exception: pass
                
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
                print(f"\\n📘 Starting Facebook Turbo Scrape for {len(fb_urls)} pages...")
                fb_acc_idx = 0
                fb_context = None
                fb_page = None

                def setup_fb_browser(idx_acc):
                    nonlocal fb_context, fb_page
                    try:
                        if fb_page: fb_page.close()
                        if fb_context: fb_context.close()
                    except Exception: pass
                    fb_context = browser.new_context(
                        viewport={"width": 1280, "height": 800},
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0"
                    )
                    if fb_accounts and idx_acc < len(fb_accounts):
                        fb_context.add_cookies(fb_accounts[idx_acc]["cookies"])
                        print(f"🔑 Loaded Facebook account #{idx_acc + 1}")
                    fb_page = fb_context.new_page()

                def is_fb_blocked(page):
                    u = page.url.lower()
                    return any(k in u for k in ["/login", "checkpoint", "recover", "/two_step_verification"])

                def switch_fb_account(reason="checkpoint"):
                    nonlocal fb_acc_idx
                    if fb_accounts and fb_acc_idx < len(fb_accounts):
                        bad_acc = fb_accounts[fb_acc_idx]
                        bad_id = bad_acc.get("id", f"account{fb_acc_idx + 1}")
                        mark_fb_account_failed(bad_id, reason=reason)
                    else:
                        fb_acc_idx += 1

                    if fb_accounts:
                        if fb_acc_idx >= len(fb_accounts):
                            fb_acc_idx = 0
                        print(f"🔄 Switching to next Facebook account [{fb_accounts[fb_acc_idx].get('id')}]...")
                        setup_fb_browser(fb_acc_idx)
                        return True
                    print("⚠️ All Facebook accounts exhausted. Requesting user login...")
                    new_fb = prompt_user_fb_login(p_instance=p, current_browser=browser)
                    if new_fb:
                        fb_accounts.append(new_fb)
                        fb_acc_idx = len(fb_accounts) - 1
                        setup_fb_browser(fb_acc_idx)
                        return True
                    print("❌ No Facebook account available.")
                    return False

                setup_fb_browser(fb_acc_idx)
                try:
                    fb_page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=30000)
                    fb_page.wait_for_timeout(2500)
                    if is_fb_blocked(fb_page):
                        switch_fb_account()
                except Exception: pass
                
                for idx, target_url in enumerate(fb_urls, 1):
                    print(f"[FB {idx}/{len(fb_urls)}] Resolving: {target_url}...")
                    fb_page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
                    fb_page.wait_for_timeout(3000)
                    if is_fb_blocked(fb_page):
                        if switch_fb_account():
                            fb_page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
                            fb_page.wait_for_timeout(3000)
                    
                    page_html = fb_page.content()
                    target_sc, creator_info = resolve_fb_creator_and_shortcode(target_url, fb_page.url, page_html)
                    target_aliases = set([str(target_sc)]) if target_sc else set()
                    if page_html:
                        v_matches = re.findall(r'\"video\":\{\"id\":\"(\d+)\"', page_html) + re.findall(r'\"video_id\":\"(\d+)\"', page_html)
                        p_matches = re.findall(r'\"post_id\":\"(\d+)\"', page_html)
                        for m_id in v_matches + p_matches:
                            target_aliases.add(str(m_id))
                    
                    if not creator_info:
                        creator_info = fb_page.evaluate("""() => {
                            const buttons = Array.from(document.querySelectorAll('div[role="button"], span[role="button"], button'));
                            for (const btn of buttons) {
                                const t = btn.innerText || "";
                                if (t.includes("Follow") || t.includes("Following") || t.includes("फ़ॉलो")) {
                                    const p = btn.closest('div, section');
                                    if (p) {
                                        const l = p.querySelector('a[role="link"], a');
                                        if (l && l.href && l.href.indexOf('/reel/') === -1 && l.href.indexOf('/watch/') === -1) {
                                            return { href: l.href, text: l.innerText || "" };
                                        }
                                    }
                                }
                            }
                            const l2 = document.querySelector('a[aria-label*="owner profile"], a[aria-label*="creator profile"]');
                            if (l2 && l2.href) return { href: l2.href, text: l2.innerText || "" };
                            return null;
                        }""")
                        
                    if not creator_info:
                        print(f"   ⚠️ Could not identify creator for Facebook Reel, skipping...")
                        continue
                        
                    author_name = creator_info.get("text", "facebook_creator").strip()
                    reels_url = get_fb_reels_url(creator_info.get("href", ""))
                    print(f"   🎯 Author: @{author_name} | Stop Reel ID: {target_sc}")
                    print(f"   Navigating to Reels tab: {reels_url}...")
                    
                    fb_page.goto(reels_url, wait_until="domcontentloaded", timeout=45000)
                    fb_page.wait_for_timeout(3000)
                    if is_fb_blocked(fb_page):
                        if switch_fb_account():
                            fb_page.goto(reels_url, wait_until="domcontentloaded", timeout=45000)
                            fb_page.wait_for_timeout(3000)
                    
                    fb_collected = []
                    found = False
                    scrolls = 0
                    no_new_count = 0
                    max_scrolls = 600
                    max_no_new = 40
                    while not found and scrolls < max_scrolls:
                        batch = fb_page.evaluate("""() => {
                            try {
                                const closeBtn = document.querySelector('div[aria-label="Close"], div[aria-label="बंद करें"], div[aria-label="Dismiss"], div[role="button"][aria-label*="Close"]');
                                if (closeBtn) closeBtn.click();
                            } catch(e) {}

                            const anchors = Array.from(document.querySelectorAll('a'));
                            const items = [];
                            const seen = new Set();
                            
                            function isNumericStart(str) {
                                if (!str) return false;
                                str = str.trim();
                                if (str.length === 0 || str.length > 40) return false;
                                const code = str.charCodeAt(0);
                                return code >= 48 && code <= 57;
                            }

                            for (const a of anchors) {
                                if (!a.href) continue;
                                let sc = null;
                                if (a.href.indexOf('/reel/') !== -1) {
                                    try { sc = a.href.split('/reel/')[1].split('/')[0].split('?')[0]; } catch(e) {}
                                } else if (a.href.indexOf('/watch/?v=') !== -1) {
                                    try { sc = a.href.split('/watch/?v=')[1].split('&')[0].split('/')[0]; } catch(e) {}
                                } else if (a.href.indexOf('v=') !== -1 && (a.href.indexOf('facebook.com') !== -1 || a.href.indexOf('/') === 0)) {
                                    try { sc = a.href.split('v=')[1].split('&')[0].split('/')[0]; } catch(e) {}
                                } else if (a.href.indexOf('/videos/') !== -1) {
                                    try {
                                        const segs = a.href.split('/videos/')[1].split('?')[0].split('/');
                                        for (let k = segs.length - 1; k >= 0; k--) {
                                            if (isNumericStart(segs[k]) && segs[k].length >= 8) {
                                                sc = segs[k];
                                                break;
                                            }
                                        }
                                    } catch(e) {}
                                }
                                
                                if (!sc || seen.has(sc)) continue;
                                seen.add(sc);
                                
                                let playsText = "0";
                                const selfText = (a.innerText || "").trim();
                                if (isNumericStart(selfText)) {
                                    playsText = selfText;
                                } else {
                                    let p = a.parentElement;
                                    for (let i = 0; i < 6; i++) {
                                        if (!p) break;
                                        const t = (p.innerText || "").trim();
                                        if (t.length > 0 && t.length < 250) {
                                            const lines = t.split(String.fromCharCode(10));
                                            for (let j = 0; j < lines.length; j++) {
                                                const line = lines[j].trim();
                                                if (isNumericStart(line)) {
                                                    playsText = line;
                                                    break;
                                                }
                                            }
                                        }
                                        if (playsText !== "0") break;
                                        p = p.parentElement;
                                    }
                                }
                                let isPinned = false;
                                let pinParent = a;
                                for (let pDepth = 0; pDepth < 8; pDepth++) {
                                    if (!pinParent || pinParent === document.body) break;
                                    const pinEl = pinParent.querySelector && pinParent.querySelector('[aria-label*="pin" i], [title*="pin" i]');
                                    if (pinEl) {
                                        const lbl = (pinEl.getAttribute('aria-label') || pinEl.getAttribute('title') || '').toLowerCase();
                                        if (/\b(pin|pinned|pinned reel|pinned post)\b/i.test(lbl) || lbl === 'pin' || lbl === 'pinned') {
                                            isPinned = true;
                                            break;
                                        }
                                    }
                                    const pTxt = (pinParent.innerText || "").trim();
                                    if (/\b(pinned|pinned reel|pinned post)\b/i.test(pTxt) && pTxt.length < 30) {
                                        isPinned = true;
                                        break;
                                    }
                                    const svgs = pinParent.querySelectorAll && pinParent.querySelectorAll('svg');
                                    if (svgs) {
                                        for (let sIdx = 0; sIdx < svgs.length; sIdx++) {
                                            const s = svgs[sIdx];
                                            const sLbl = (s.getAttribute('aria-label') || s.getAttribute('title') || '').toLowerCase();
                                            if (sLbl.includes('pin')) {
                                                isPinned = true;
                                                break;
                                            }
                                        }
                                    }
                                    if (isPinned) break;
                                    pinParent = pinParent.parentElement;
                                }

                                items.push({
                                    shortcode: sc,
                                    url: 'https://www.facebook.com/reel/' + sc + '/',
                                    playsText: playsText,
                                    isPinned: isPinned
                                });
                            }
                            return items;
                        }""")
                        
                        new_in_batch = 0
                        for item in batch:
                            sc = item.get("shortcode")
                            if sc and not any(x["shortcode"] == sc for x in fb_collected):
                                fb_collected.append(item)
                                new_in_batch += 1
                                if (target_sc and sc == target_sc) or (sc in target_aliases):
                                    found = True
                                    break
                        if found: break
                        if new_in_batch == 0:
                            no_new_count += 1
                            if no_new_count >= max_no_new:
                                print(f"   Reached end of feed or maximum stall limit ({no_new_count} attempts with no new reels).")
                                break
                        else:
                            no_new_count = 0

                        # Multi-modal scroll action to ensure Facebook triggers next reel chunk
                        try:
                            fb_page.mouse.move(600, 500)
                        except Exception: pass

                        if no_new_count >= 2:
                            # Nudge: scroll up slightly then down hard to re-trigger intersection observer
                            try:
                                fb_page.mouse.wheel(0, -600)
                                fb_page.wait_for_timeout(300)
                                fb_page.mouse.wheel(0, 2000)
                                fb_page.keyboard.press("PageDown")
                                fb_page.keyboard.press("End")
                            except Exception: pass
                            fb_page.evaluate("""() => {
                                window.scrollBy(0, -400);
                                setTimeout(() => window.scrollBy(0, 1600), 100);
                            }""")
                            fb_page.wait_for_timeout(1800)
                        else:
                            try:
                                fb_page.mouse.wheel(0, 1500)
                                fb_page.keyboard.press("PageDown")
                            except Exception: pass
                            fb_page.evaluate("""() => {
                                window.scrollBy(0, 1200);
                            }""")
                            fb_page.wait_for_timeout(1500)

                        scrolls += 1
                        if scrolls % 5 == 0:
                            print(f"   ...scanned {len(fb_collected)} reels (scroll {scrolls}/{max_scrolls})...")
                        
                    target_match_indices = [i for i, x in enumerate(fb_collected) if (target_sc and x["shortcode"] == target_sc) or (x["shortcode"] in target_aliases)]
                    if target_match_indices:
                        t_idx = target_match_indices[0]
                        # Include target reel as requested by user (:t_idx + 1)
                        final_fb = [x for x in fb_collected[:t_idx + 1] if not x.get("isPinned", False)]
                        matched_sc = fb_collected[t_idx]["shortcode"]
                        print(f"   🎯 Reached target reel {matched_sc} at position {t_idx + 1}! Scraped {len(final_fb)} reels including target reel (pinned excluded).")
                        fb_scrape_status[author_name] = "Success"
                    else:
                        if fb_collected:
                            print(f"\\n   ⚠️ Target FB reel [{target_sc}] was not reached after {scrolls} scrolls for @{author_name}.")
                            print(f"   Retaining all {len(fb_collected)} scanned reels (unpinned) instead of discarding.\\n")
                            final_fb = [x for x in fb_collected if not x.get("isPinned", False)]
                            fb_scrape_status[author_name] = f"Completed ({len(final_fb)} reels, target not reached)"
                        else:
                            print(f"\\n   ❌ Target FB reel [{target_sc}] was NOT reached for @{author_name} (could not get target link)!\\n")
                            final_fb = []
                            fb_scrape_status[author_name] = f"Target Reel Not Found ({target_sc})"

                    for item in final_fb:
                        p_count = parse_plays_count(item.get("playsText", "0"))
                        sc = item.get("shortcode", "")
                        d_str, ts_val = fb_dates.get(sc, ("Recent", 0))
                        all_combined_results.append({
                            "Author": author_name,
                            "Reel Link": item.get("url", ""),
                            "Plays": p_count,
                            "Date": d_str,
                            "Views": p_count,
                            "Hook %": "N/A",
                            "Likes": 0,
                            "Comments": 0,
                            "Platform": "Facebook",
                            "Shortcode": sc,
                            "_timestamp": ts_val
                        })
                    update_live_progress(len(all_combined_results), f"📘 Scraped @{author_name} (+{len(final_fb)} FB reels)", len(all_combined_results))
                fb_context.close()
            browser.close()
            global_browser = None
            global_playwright = None
            global_browser_thread = None

    t = threading.Thread(target=unified_browser_worker)
    t.start()
    t.join()
    
    out_file = f"social_reels_{int(time.time())}.xlsx"
    df_reels = pd.DataFrame(all_combined_results)
    if "_timestamp" in df_reels.columns:
        df_reels = df_reels.drop(columns=["_timestamp"])
        
    if not df_reels.empty:
        summary_rows = []
        if not df_reels.empty:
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
                    "Top Viral Reel": top_link,
                    "Status": "Success"
                })

        for u, st in ig_scrape_status.items():
            if st != "Success" and not any(r.get("Account") == f"@{u}" and r.get("Platform") == "Instagram" for r in summary_rows):
                summary_rows.append({
                    "Account": f"@{u}" if not u.startswith("reel_") else u,
                    "Platform": "Instagram",
                    "Total Reels Scraped": 0,
                    "Total Plays": 0,
                    "Average Plays": 0,
                    "Top Viral Reel": "N/A",
                    "Status": st
                })
        for u, st in fb_scrape_status.items():
            if st != "Success" and not any(r.get("Account") == f"@{u}" and r.get("Platform") == "Facebook" for r in summary_rows):
                summary_rows.append({
                    "Account": f"@{u}",
                    "Platform": "Facebook",
                    "Total Reels Scraped": 0,
                    "Total Plays": 0,
                    "Average Plays": 0,
                    "Top Viral Reel": "N/A",
                    "Status": st
                })

        df_summary = pd.DataFrame(summary_rows) if summary_rows else pd.DataFrame()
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
`;

            return new Response(PYTHON_CODE, { status: 200, headers: { "Content-Type": "text/plain; charset=utf-8" } });
        } catch (fatalErr) {
            return new Response(`print("⚠️ Cloudflare engine temporary exception: ${fatalErr.message}. Please tap Play again in 5 seconds.")`, { status: 200, headers: { "Content-Type": "text/plain" } });
        }
    }
};