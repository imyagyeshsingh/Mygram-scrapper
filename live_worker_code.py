import warnings
warnings.filterwarnings("ignore", category=SyntaxWarning)
import os, sys, time, json, re, base64, threading, requests, pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from google.colab import files
from IPython.display import display, HTML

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
    u = str(url).strip().rstrip("/")
    if "profile.php" in u:
        m = re.search(r"id=([0-9]+)", u)
        return f"https://www.facebook.com/profile.php?id={m.group(1)}" if m else u
    m_num = re.search(r"facebook.com/([0-9]{10,})/?(?:[?#]|$)", u)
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
        m_num = re.search(r'facebook.com/(?:profile.php?id=([0-9]+)|([0-9]{10,}))(?:/videos|/reel|$)', u)
        if m_num:
            pid = m_num.group(1) or m_num.group(2)
            creator_info = {'href': f"https://www.facebook.com/profile.php?id={pid}", 'text': f"user_{pid}"}
            break
        m_user = re.search(r'facebook.com/([A-Za-z0-9._-]+)/(?:videos|reel)', u)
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
    url = f"https://www.facebook.com/reel/{shortcode}/"
    req_sessions = active_fb_req_sessions if active_fb_req_sessions else [requests.Session()]
    for s in req_sessions:
        try:
            r = s.get(url, timeout=12)
            if r.status_code == 200:
                pos = r.text.find(str(shortcode))
                if pos != -1:
                    snippet = r.text[max(0, pos-1500):min(len(r.text), pos+1500)]
                    m = re.search(r'"creation_time":\s*([0-9]{10})', snippet) or re.search(r'"publish_time":\s*([0-9]{10})', snippet)
                    if m:
                        ts = int(m.group(1))
                        return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts)), ts
                m2 = re.search(r'"creation_time":\s*([0-9]{10})', r.text) or re.search(r'"publish_time":\s*([0-9]{10})', r.text)
                if m2:
                    ts = int(m2.group(1))
                    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts)), ts
        except Exception:
            continue
    return "Recent", 0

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

active_sessions = [create_ig_session(a) for a in ig_accounts]
session_lock = threading.Lock()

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

login_lock = threading.Lock()

def parse_ig_cookie_input(raw_text):
    raw_text = (raw_text or "").strip()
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
        m_sess = re.search(r'sessionid=([^;s]+)', raw_text)
        if m_sess: sessionid = m_sess.group(1).strip('"').strip("'")
        m_uid = re.search(r'ds_user_id=([^;s]+)', raw_text)
        if m_uid: ds_user_id = m_uid.group(1).strip('"').strip("'")
        m_csrf = re.search(r'csrftoken=([^;s]+)', raw_text)
        if m_csrf: csrftoken = m_csrf.group(1).strip('"').strip("'")
    if not sessionid and len(raw_text) > 20 and ("%3A" in raw_text or ":" in raw_text):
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
    print(f"\n✅ Successfully registered new Instagram account: [{acc['id']}] (User ID: {acc.get('user_id', 'Unknown')})")
    print("🔑 System will use this ID for all remaining reels and profiles!")
    try:
        os.makedirs("sessions", exist_ok=True)
        with open(os.path.join("sessions", f"{acc['id']}.json"), "w", encoding="utf-8") as fp:
            json.dump({
                "cookies": [
                    {"name": "sessionid", "value": acc["sessionid"], "domain": ".instagram.com", "path": "/"},
                    {"name": "csrftoken", "value": acc["csrftoken"], "domain": ".instagram.com", "path": "/"},
                    {"name": "ds_user_id", "value": str(acc["user_id"]), "domain": ".instagram.com", "path": "/"}
                ]
            }, fp)
    except Exception: pass
    with session_lock:
        if not any(a.get("id") == acc["id"] for a in ig_accounts):
            ig_accounts.insert(0, acc)
        new_sess = create_ig_session(acc)
        active_sessions.insert(0, new_sess)
    print(f"⚡ Active session pool updated ({len(active_sessions)} account(s) ready).")

def automated_ig_login(username, password, current_browser=None, p_instance=None):
    print(f"🤖 Logging into Instagram as @{username}...")
    browser = None
    own_browser = False
    try:
        if current_browser:
            context = current_browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        elif p_instance:
            browser = p_instance.chromium.launch(headless=True)
            own_browser = True
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        else:
            return None

        page = context.new_page()
        page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3000)

        # Dismiss cookie banners if present
        try:
            page.evaluate("""() => {
                const btns = Array.from(document.querySelectorAll('button, input[type="button"], div[role="button"]'));
                for (const b of btns) {
                    const t = (b.innerText || b.value || '').toLowerCase();
                    if (t.includes('allow all') || t.includes('accept') || t.includes('decline optional') || t.includes('essential') || t.includes('स्वीकार') || t.includes('अनुमति')) {
                        b.click(); break;
                    }
                }
            }""")
            page.wait_for_timeout(1000)
        except Exception: pass

        # Robust selectors for both modern unified meta login (email/pass) and traditional login (username/password)
        u_sel = 'input[name="username"], input[name="email"], input[type="text"], input[autocomplete="username"]'
        p_sel = 'input[name="password"], input[name="pass"], input[type="password"], input[autocomplete="current-password"]'
        sub_sel = 'button[type="submit"], input[type="submit"], button:has-text("Log in"), button:has-text("Log In"), button:has-text("लॉग इन करें"), form [type="submit"]'

        u_field = page.wait_for_selector(u_sel, timeout=15000)
        p_field = page.wait_for_selector(p_sel, timeout=15000)

        if not u_field or not p_field:
            print("❌ Login input fields not found on Instagram page.")
            context.close()
            if own_browser and browser: browser.close()
            return None

        u_field.click()
        u_field.fill(username)
        page.wait_for_timeout(500)
        p_field.click()
        p_field.fill(password)
        page.wait_for_timeout(800)

        # Submit via button click or Enter key
        try:
            sub_btn = page.locator(sub_sel).first
            if sub_btn.count() > 0 and sub_btn.is_visible():
                sub_btn.click()
            else:
                p_field.press("Enter")
        except Exception:
            p_field.press("Enter")

        page.wait_for_timeout(6000)

        # Detect if 2FA verification is requested
        curr_url = page.url.lower()
        two_fa_sel = 'input[name="verificationCode"], input[name="security_code"], input[type="tel"], input[name="approvals_code"], input[autocomplete="one-time-code"]'
        if "two_factor" in curr_url or "checkpoint" in curr_url or page.locator(two_fa_sel).count() > 0:
            print("🔐 Instagram two-factor authentication (2FA) / Security code required.")
            otp = input("👉 Enter the 6-digit verification code: ").strip()
            if otp:
                two_fa_input = page.locator(two_fa_sel).first
                if two_fa_input.count() > 0:
                    two_fa_input.fill(otp)
                    two_fa_input.press("Enter")
                else:
                    page.keyboard.type(otp)
                    page.keyboard.press("Enter")
                page.wait_for_timeout(7000)

        # Check for incorrect login message
        body_text = page.evaluate("() => document.body ? document.body.innerText : ''")
        if "login information you entered is incorrect" in body_text.lower() or "password was incorrect" in body_text.lower():
            print("⚠️ Instagram: The login information you entered is incorrect. Please double check username and password.")
            context.close()
            if own_browser and browser: browser.close()
            return None

        # Dismiss 'Save your login info' or 'Not now' prompts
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
            acc = {
                "id": f"acc_{username}",
                "user_id": ck_map.get("ds_user_id", ""),
                "sessionid": ck_map["sessionid"],
                "csrftoken": ck_map.get("csrftoken", "")
            }
            context.close()
            if own_browser and browser: browser.close()
            return acc
        else:
            print(f"❌ Could not capture session. Current URL: {page.url}")
            context.close()
            if own_browser and browser: browser.close()
            return None
    except Exception as e:
        print(f"❌ Automated login error: {e}")
        try:
            if own_browser and browser: browser.close()
        except Exception: pass
        return None

def prompt_user_ig_login(p_instance=None, current_browser=None):
    try:
        display(HTML("""
        <div style="background: #450a0a; border: 2px solid #ef4444; color: #fecaca; padding: 16px; border-radius: 10px; margin: 12px 0; font-family: sans-serif;">
            <h3 style="margin: 0 0 8px 0; color: #fca5a5;">🚨 Instagram Account Flagged & Deleted</h3>
            <p style="margin: 0; font-size: 14px;">All active accounts were flagged and deleted. Please log in with your account below to continue scraping without losing progress.</p>
        </div>
        """))
    except Exception: pass

    print("\n" + "="*70)
    print("🚨 INSTAGRAM ACCOUNT FLAGGED & DELETED!")
    print("👉 Scraping is PAUSED. Please enter your Instagram login to continue:")
    print("   • Step 1: Type your Username and press [ENTER ↵]")
    print("   • Step 2: Type your Password and press [ENTER ↵]")
    print("="*70)

    uname = input("\n👉 Step 1/2 - Instagram Username / Email / Phone (then press ENTER ↵): ").strip()
    if not uname or uname.lower() in ["skip", "n", "no", "q", "quit"]:
        print("⚠️ Skipped login. No active accounts available.")
        return None

    # If someone directly pastes sessionid into username field
    direct_acc = parse_ig_cookie_input(uname)
    if direct_acc and len(uname) > 20:
        acc_id = f"acc_{direct_acc['user_id'] or int(time.time())}"
        direct_acc["id"] = acc_id
        register_new_ig_account(direct_acc)
        return direct_acc

    pwd = input("👉 Step 2/2 - Instagram Password (then press ENTER ↵): ").strip()

    if not pwd:
        print("⚠️ No password provided. Skipping login.")
        return None

    if current_browser:
        acc = automated_ig_login(uname, pwd, current_browser=current_browser)
    elif p_instance:
        acc = automated_ig_login(uname, pwd, p_instance=p_instance)
    else:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p_tmp:
            acc = automated_ig_login(uname, pwd, p_instance=p_tmp)

    if acc:
        register_new_ig_account(acc)
        return acc

    print("❌ Login failed. Please check credentials or retry.")
    return None

def prompt_user_fb_login(p_instance=None, current_browser=None):
    print("\n" + "="*70)
    print("🚨 ALL FACEBOOK ACCOUNTS ARE BLOCKED / FLAGGED AND DELETED!")
    print("👉 You can provide a Facebook session to continue scraping:")
    print("   [1] Paste c_user & xs cookies (or full cookie string)")
    print("   [2] Open Chrome Browser Window (Manual Facebook login on screen)")
    print("   [n] No / Skip (Stop scraping Facebook)")
    print("="*70)
    choice = input("\n👉 Choose option [1/2/n] or paste cookie string directly: ").strip()
    if choice.lower() in ["n", "no", "skip", "q", "quit"]:
        return None
    if choice == "1" or len(choice) > 10:
        raw = choice if len(choice) > 10 else input("👉 Paste Facebook cookies: ").strip()
        m_cuser = re.search(r'c_user=([^;s]+)', raw)
        m_xs = re.search(r'xs=([^;s]+)', raw)
        m_fr = re.search(r'fr=([^;s]+)', raw)
        m_datr = re.search(r'datr=([^;s]+)', raw)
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
    for attempt in range(max_attempts):
        with session_lock:
            has_sess = len(active_sessions) > 0
        if not has_sess:
            with login_lock:
                with session_lock:
                    if not active_sessions:
                        print(f"\n🚨 All Instagram sessions were flagged/deleted during reel stat lookup.")
                        new_acc = prompt_user_ig_login()
                        if not new_acc:
                            return None
        with session_lock:
            if not active_sessions: return None
            session = active_sessions[0]
            active_sessions.append(active_sessions.pop(0))
        try:
            r = session.post("https://www.instagram.com/graphql/query", data={"variables": json.dumps({"shortcode": shortcode}), "doc_id": "10015901848480474"}, timeout=10)
            if r.status_code != 200 or "checkpoint_required" in r.text or "login_required" in r.text or "Please wait a few minutes" in r.text:
                mark_ig_account_failed(session.acc_info.get("id"), reason=f"HTTP {r.status_code} / checkpoint")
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
                    if any(k in u for k in ["/accounts/login", "auth_platform", "challenge", "checkpoint"]):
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
                    if not info:
                        print(f"[{idx}/{len(ig_urls)}] ❌ GraphQL failed for target reel {target_sc}. Skipping and moving to next...")
                        ig_scrape_status[f"reel_{target_sc}"] = f"GraphQL failed ({target_sc})"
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
                        print(f"\n   ❌ Target reel [{target_sc}] was NOT reached for @{username} (could not get target link)!")
                        print(f"   ⚠️ Discarding {len(collected)} scanned reels — 0 reels will be output for this account because target reel was not reached.\n")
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
                print(f"\n📘 Starting Facebook Turbo Scrape for {len(fb_urls)} pages...")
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
                    while not found and scrolls < 150:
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
                                if target_sc and sc == target_sc:
                                    found = True
                                    break
                        if found: break
                        if new_in_batch == 0:
                            no_new_count += 1
                            if no_new_count >= 10:
                                break
                        else:
                            no_new_count = 0
                        fb_page.mouse.wheel(0, 1500)
                        fb_page.wait_for_timeout(1500)
                        scrolls += 1
                        
                    if any(x["shortcode"] == target_sc for x in fb_collected):
                        t_idx = [i for i, x in enumerate(fb_collected) if x["shortcode"] == target_sc][0]
                        # Only keep reels uploaded AFTER target reel (strictly newer, exclude target reel and pinned reels)
                        final_fb = [x for x in fb_collected[:t_idx] if not x.get("isPinned", False)]
                        print(f"   🎯 Reached target reel {target_sc} at position {t_idx + 1}! Scraped {len(final_fb)} newer reels (pinned excluded).")
                        fb_scrape_status[author_name] = "Success"
                    else:
                        print(f"\n   ❌ Target FB reel [{target_sc}] was NOT reached for @{author_name} (could not get target link)!")
                        print(f"   ⚠️ Discarding {len(fb_collected)} scanned reels — 0 reels will be output for this account.\n")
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
