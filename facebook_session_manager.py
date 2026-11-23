import os
import sys
import re
import time
import json
import uuid
import random
import urllib.parse
import threading
import csv
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Flask, request, jsonify, Response, render_template_string, stream_with_context, send_from_directory
from playwright.sync_api import sync_playwright
from datetime import datetime, timezone, timedelta

# Indian Standard Time (IST) is UTC+5:30
IST_TZ = timezone(timedelta(hours=5, minutes=30))

def format_ts_to_ist(ts):
    """Converts a Unix epoch timestamp to Indian Standard Time (IST) YYYY-MM-DD HH:MM:SS string."""
    try:
        ts_int = int(ts)
        if ts_int <= 0:
            return "Recent"
        return datetime.fromtimestamp(ts_int, tz=IST_TZ).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "Recent"


# Prevent [Errno 5] Input/output error when standard I/O streams are detached or terminal is closed,
# and prevent Playwright Node.js driver from hanging on dead /dev/tty in detached background sessions.
_log_file = None
try:
    _log_file = open("fb_scraper_server.log", "a", buffering=1, encoding="utf-8")
except Exception:
    pass

class SafeStream:
    def __init__(self, original_stream):
        self.original_stream = original_stream

    def write(self, data):
        try:
            if self.original_stream:
                self.original_stream.write(data)
        except (OSError, ValueError):
            pass
        try:
            if _log_file and not _log_file.closed:
                _log_file.write(data)
        except Exception:
            pass

    def flush(self):
        try:
            if self.original_stream:
                self.original_stream.flush()
        except (OSError, ValueError):
            pass
        try:
            if _log_file and not _log_file.closed:
                _log_file.flush()
        except Exception:
            pass

    def isatty(self):
        return False

    def fileno(self):
        if _log_file and not _log_file.closed:
            try:
                return _log_file.fileno()
            except Exception:
                pass
        try:
            if self.original_stream:
                return self.original_stream.fileno()
        except OSError:
            return -1
        return -1

if hasattr(sys, 'stdout') and sys.stdout:
    sys.stdout = SafeStream(sys.stdout)
if hasattr(sys, 'stderr') and sys.stderr:
    sys.stderr = SafeStream(sys.stderr)

# --- Facebook API Constants ---
SESSION_DIR = "facebook_sessions"
os.makedirs(SESSION_DIR, exist_ok=True)
os.makedirs("outputs", exist_ok=True)

# --- Global Queue & Worker ---
scrape_tasks = {}
scrape_tasks_lock = threading.Lock()
request_queue = []
queue_lock = threading.Lock()
scrape_lock = threading.Lock()

# --- Helper Functions for Session Rotation ---
def is_valid_session_file(filepath):
    """Quickly verifies if a session file contains mandatory Facebook auth cookies."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        cookie_names = {c.get('name') for c in data.get('cookies', [])}
        return 'c_user' in cookie_names and 'xs' in cookie_names
    except Exception:
        return False

def get_all_sessions():
    """Returns a sorted list of all active session JSON file paths."""
    if not os.path.exists(SESSION_DIR):
        return []
    files = [f for f in os.listdir(SESSION_DIR) if f.endswith('.json')]
    def sort_key(f):
        try:
            return int(f.replace("account", "").replace(".json", ""))
        except ValueError:
            return 999
    valid_paths = [
        os.path.join(SESSION_DIR, f) 
        for f in sorted(files, key=sort_key) 
        if is_valid_session_file(os.path.join(SESSION_DIR, f))
    ]
    return valid_paths

# Simple round-robin session selector
session_index = 0
session_index_lock = threading.Lock()

def get_next_session():
    global session_index
    sessions = get_all_sessions()
    if not sessions:
        return None
    with session_index_lock:
        s = sessions[session_index % len(sessions)]
        session_index += 1
        return s

def create_fb_req_session(session_path):
    try:
        with open(session_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        s = requests.Session()
        for c in data.get("cookies", []):
            if "name" in c and "value" in c:
                s.cookies.set(c["name"], c["value"], domain=c.get("domain", ".facebook.com"))
        s.headers.update({
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1"
        })
        return s
    except Exception:
        return None

def extract_reel_timestamps_from_html(html_str):
    """Extracts exact mapping of reel shortcode/video_id/post_id -> creation_time from Facebook page HTML."""
    if not html_str:
        return {}
    mapping = {}
    
    # Pattern A: "creation_time": 1234567890 ... "video": {"id": "1633574411460881"
    for m in re.finditer(r'\"(?:creation_time|publish_time)\":\s*(\d{10})', html_str):
        ts = int(m.group(1))
        pos = m.start()
        chunk = html_str[pos:min(len(html_str), pos + 3500)]
        v_match = re.search(r'\"video\":\{\"id\":\"(\d+)\"', chunk)
        if v_match:
            mapping[v_match.group(1)] = ts
        p_match = re.search(r'\"post_id\":\"(\d+)\"', chunk)
        if p_match:
            mapping[p_match.group(1)] = ts

    # Pattern B: "video": {"id": "1633574411460881" ... "creation_time": 1234567890
    for m in re.finditer(r'\"video\":\{\"id\":\"(\d+)\"', html_str):
        vid = m.group(1)
        pos = m.start()
        chunk = html_str[max(0, pos - 3500):pos]
        c_match = re.search(r'\"(?:creation_time|publish_time)\":\s*(\d{10})', chunk)
        if c_match:
            mapping[vid] = int(c_match.group(1))

    # Pattern C: "post_id": "12345" ... "creation_time": 1234567890
    for m in re.finditer(r'\"post_id\":\"(\d+)\"', html_str):
        pid = m.group(1)
        pos = m.start()
        chunk = html_str[max(0, pos - 2000):min(len(html_str), pos + 2000)]
        c_match = re.search(r'\"(?:creation_time|publish_time)\":\s*(\d{10})', chunk)
        if c_match:
            mapping[pid] = int(c_match.group(1))

    return mapping

def fetch_fb_reel_date(shortcode, session_list=None):
    if not shortcode:
        return "Recent", 0
    sc_str = str(shortcode).strip()
    url = f"https://www.facebook.com/reel/{sc_str}/"
    s_list = session_list if session_list else [requests.Session()]
    for s in s_list:
        try:
            r = s.get(url, timeout=12)
            if r.status_code == 200 and r.text:
                html = r.text
                # 1. Search all occurrences of shortcode in HTML to find the exact creation_time attached to it
                for m in re.finditer(re.escape(sc_str), html):
                    pos = m.start()
                    snippet = html[max(0, pos - 2500):min(len(html), pos + 2500)]
                    c_match = re.search(r'\"creation_time\":\s*([0-9]{10})', snippet) or re.search(r'\"publish_time\":\s*([0-9]{10})', snippet)
                    if c_match:
                        ts = int(c_match.group(1))
                        return format_ts_to_ist(ts), ts

                # 2. Check if video id or post id is tied to creation_time
                v_pat = rf'\"video\":\{{\"id\":\"{re.escape(sc_str)}\"[^}}]*?\"(?:creation_time|publish_time)\":\s*([0-9]{{10}})'
                m_v = re.search(v_pat, html)
                if m_v:
                    ts = int(m_v.group(1))
                    return format_ts_to_ist(ts), ts

                v_pat2 = rf'\"(?:creation_time|publish_time)\":\s*([0-9]{{10}})[^}}]*?\"video\":\{{\"id\":\"{re.escape(sc_str)}\"'
                m_v2 = re.search(v_pat2, html)
                if m_v2:
                    ts = int(m_v2.group(1))
                    return format_ts_to_ist(ts), ts
        except Exception:
            continue
    return "Recent", 0

def login_and_save_session():
    """Launches headed browser for user to log in and saves session cookies."""
    sessions = get_all_sessions()
    next_num = len(sessions) + 1
    session_path = os.path.join(SESSION_DIR, f"account{next_num}.json")
    
    print("\nLaunching headed browser. Please log in to Facebook.")
    print("Once logged in, the session will be auto-detected and saved to:", session_path)
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        try:
            page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            print(f"Navigation note: {e}. Browser is ready for login.")
        
        start_time = time.time()
        max_wait = 600  # 10 minutes
        logged_in = False
        
        while time.time() - start_time < max_wait:
            time.sleep(2)
            try:
                if page.is_closed():
                    break
                cookies = context.cookies()
                cookie_names = {c['name'] for c in cookies}
                has_c_user = 'c_user' in cookie_names
                has_xs = 'xs' in cookie_names
                
                is_on_feed = False
                try:
                    is_on_feed = page.evaluate("""
                        () => {
                            const search = document.querySelector('input[placeholder*="Search"], [aria-label*="Search Facebook"]');
                            const menu = document.querySelector('[aria-label*="Your profile"], [aria-label*="Account"]');
                            return !!(search || menu);
                        }
                    """)
                except Exception:
                    pass
                
                if (has_c_user and has_xs) or is_on_feed:
                    print("\n🎉 Login detected! Finalizing cookies...")
                    page.wait_for_timeout(3000)
                    context.storage_state(path=session_path)
                    print(f"\nSession saved successfully to: {session_path}")
                    logged_in = True
                    break
            except Exception as e:
                if "Target page, context or browser has been closed" in str(e):
                    break
                continue
                
        if not logged_in:
            cookies = context.cookies()
            if 'c_user' in {c['name'] for c in cookies}:
                context.storage_state(path=session_path)
                print(f"\nSession saved successfully to: {session_path}")
            else:
                print("❌ Login was not completed.")
        
        try:
            browser.close()
        except Exception:
            pass


def test_facebook_session():
    """Verifies if the saved sessions are active and logged in."""
    sessions = get_all_sessions()
    if not sessions:
        print("No Facebook sessions found. Please log in first.")
        return
        
    for s in sessions:
        print(f"\nTesting session: {os.path.basename(s)}...")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(storage_state=s)
                page = context.new_page()
                page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(4000)
                
                # Check for logged-in indicators in DOM
                is_logged_in = page.evaluate("""
                    () => {
                        const hasLoginForm = !!document.querySelector('#email, input[name="email"], input[name="pass"]');
                        const search = document.querySelector('input[placeholder*="Search"], [aria-label*="Search Facebook"]');
                        const menu = document.querySelector('[aria-label*="Your profile"], [aria-label*="Account"], [role="navigation"], [role="feed"]');
                        const textIndicators = document.body ? (document.body.innerText.includes("What's on your mind") || document.body.innerText.includes("Create story") || document.body.innerText.includes("Create a post")) : false;
                        return !hasLoginForm && (!!(search || menu) || textIndicators);
                    }
                """)
                
                url = page.url
                print(f"  Final URL: {url}")
                if is_logged_in:
                    print("  STATUS: Active & Logged In ✅")
                else:
                    print("  STATUS: Session Expired / Logged Out ❌")
                browser.close()
        except Exception as e:
            print(f"  STATUS: Error testing: {e} ❌")

def clean_facebook_url(url):
    """Strips tracking and excessive query params from profile links, keeping only id."""
    url = url.strip().rstrip('/')
    parsed = urllib.parse.urlparse(url)
    if 'profile.php' in parsed.path:
        qs = urllib.parse.parse_qs(parsed.query)
        profile_id = qs.get('id')
        if profile_id:
            return f"https://www.facebook.com/profile.php?id={profile_id[0]}"
        return f"https://www.facebook.com/profile.php"
    elif 'story.php' in parsed.path:
        qs = urllib.parse.parse_qs(parsed.query)
        profile_id = qs.get('id')
        if profile_id:
            return f"https://www.facebook.com/profile.php?id={profile_id[0]}"
        return url
    else:
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip('/')

def get_reels_url(profile_url):
    """Builds the Reels tab URL for profile link or page link."""
    profile_url = profile_url.strip().rstrip('/')
    if 'profile.php' in profile_url:
        if 'sk=reels_tab' not in profile_url:
            if '?' in profile_url:
                return f"{profile_url}&sk=reels_tab"
            else:
                return f"{profile_url}?sk=reels_tab"
        return profile_url
    else:
        if '/reels' not in profile_url:
            return f"{profile_url}/reels/"
        return profile_url

def parse_plays_count(text):
    """Parses plays count string like '1.2K views' or '5.2M' or Hindi equivalents to integer."""
    text_clean = text.strip()
    if not text_clean or text_clean == "0":
        return 0
    
    # Reject date/time stamps (e.g. '19 June', '28 July', '2 hours ago')
    date_words = [
        'jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
        'january', 'february', 'march', 'april', 'june', 'july', 'august', 'september', 'october', 'november', 'december',
        'ago', 'yesterday', 'hour', 'hours', 'hr', 'hrs', 'day', 'days', 'week', 'weeks', 'month', 'months', 'year', 'years', 'yr', 'yrs',
        'मिनट', 'घंटे', 'दिन', 'महीने', 'साल', 'पहले'
    ]
    lower = text_clean.lower()
    for w in date_words:
        if re.search(r'\b' + w + r'\b', lower):
            return 0

    text = text_clean.upper()
    match = re.search(r'([\d.]+)\s*(.*)', text)
    if not match:
        return 0
    val = float(match.group(1))
    suffix = match.group(2).strip()
    
    if 'K' in suffix or 'हज़ार' in suffix or 'हजार' in suffix:
        return int(val * 1000)
    elif 'M' in suffix or 'मिलियन' in suffix:
        return int(val * 1000000)
    elif 'B' in suffix or 'बिलियन' in suffix:
        return int(val * 1000000000)
    elif 'लाख' in suffix:
        return int(val * 100000)
    elif 'करोड़' in suffix or 'करोड' in suffix:
        return int(val * 10000000)
        
    # If there is trailing text that is not a known view/play keyword, reject it
    if suffix and not re.search(r'^(VIEWS?|PLAYS?|व्यू|प्ले)', suffix):
        return 0
        
    return int(val)

# --- Core Facebook Scraper ---
def scrape_facebook_profile_reels(target_url, logger=None, cancel_event=None, scrape_all=False):
    """
    Scrapes Facebook Reels from a profile or starting Reel URL.
    - If starting Reel URL is provided, it extracts the author profile first,
      then scrolls their reels tab until it reaches the target reel (incremental mode).
    - If profile URL or username is provided, it scrapes all reels.
    """
    def log(msg):
        if logger:
            try:
                logger(msg)
            except Exception:
                pass
        try:
            print(f"[Facebook Scraper] {msg}", flush=True)
        except OSError:
            pass

    def is_cancelled():
        return cancel_event and cancel_event.is_set()

    def goto_with_retry(page_obj, url, wait_until="domcontentloaded", timeout=60000, retries=3):
        for attempt in range(1, retries + 1):
            try:
                page_obj.goto(url, wait_until=wait_until, timeout=timeout)
                return True
            except Exception as e:
                err_str = str(e)
                if attempt == retries:
                    log(f"Error navigating to {url} after {retries} attempts: {err_str}")
                    raise e
                log(f"Warning: Navigation attempt {attempt} failed ({err_str}). Retrying in {attempt * 2}s...")
                page_obj.wait_for_timeout(attempt * 2000)
        return False

    sessions = get_all_sessions()
    if not sessions:
        log("Error: No Facebook sessions found. Please log in first.")
        return [], None

    current_session = get_next_session()
    if not current_session:
        log("Error: No sessions ready.")
        return [], None

    log(f"Using session: {os.path.basename(current_session)}")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            storage_state=current_session,
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        # Abort images/fonts/media for performance safely
        def block_media(route):
            try:
                if route.request.resource_type in ["image", "media", "font"]:
                    route.abort()
                else:
                    route.continue_()
            except Exception:
                pass
                
        page = context.new_page()
        page.route("**/*", block_media)

        # Warm up session on root domain to activate cookies & prevent login modals
        try:
            page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2500)
        except Exception:
            pass

        # Step 1: Detect input type (supports dual-input profile + reel URLs separated by semicolon, pipe, or comma)
        target_url_clean = target_url.strip()
        parts_url = []
        if ';' in target_url_clean:
            parts_url = [part.strip() for part in target_url_clean.split(';') if part.strip()]
        elif '|' in target_url_clean:
            parts_url = [part.strip() for part in target_url_clean.split('|') if part.strip()]
        else:
            parts_url = [part.strip() for part in target_url_clean.split(',') if part.strip()]
        
        profile_input = None
        reel_input = None
        
        def is_reel_or_video_url(p):
            p_clean = p.strip()
            p_lower = p_clean.lower()
            if any(k in p_lower for k in ["/reel/", "/watch/", "/videos/", "/video/", "/share/v/", "/share/r/", "?v=", "v=", "story.php", "story_fbid"]):
                return True
            if p_clean.isdigit() and len(p_clean) >= 10:
                return True
            return False

        if len(parts_url) > 1:
            for part in parts_url:
                if is_reel_or_video_url(part):
                    reel_input = part
                else:
                    profile_input = part
            log(f"Dual-input detected. Profile URL: {profile_input} | Stop-At Reel URL: {reel_input}")
        elif len(parts_url) == 1:
            part = parts_url[0]
            if is_reel_or_video_url(part):
                reel_input = part
            else:
                profile_input = part

        is_reel_url = False
        target_shortcode = None
        target_aliases = set()
        target_ts = 0
        target_date_str = ""
        username = None
        reels_url = None

        # Resolve reel_input if provided
        if reel_input:
            is_reel_url = True
            
            # If the input URL is a Facebook share redirect link, resolve it anonymously first using a clean context
            if "/share/" in reel_input:
                log(f"Resolving share link anonymously to prevent challenge blocks: {reel_input}...")
                try:
                    # Launch a temporary empty browser context (without logged-in cookies) to follow redirect
                    temp_browser = p.chromium.launch(headless=True)
                    temp_context = temp_browser.new_context(
                        viewport={"width": 1280, "height": 800},
                        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                    )
                    temp_page = temp_context.new_page()
                    goto_with_retry(temp_page, reel_input)
                    temp_page.wait_for_timeout(3500)
                    resolved_url = temp_page.url
                    temp_browser.close()
                    
                    log(f"Resolved share link successfully to direct Reel URL: {resolved_url}")
                    reel_input = resolved_url
                except Exception as resolver_err:
                    log(f"Warning: Anonymous share resolver failed: {resolver_err}")

            # Extract shortcode
            reel_match = re.search(r'/(?:reel|watch|videos|video)(?:/[^/?#]+)*?/(\d+)', reel_input)
            share_match = re.search(r'/share/[rv]/([^/?#]+)', reel_input)
            v_match = re.search(r'[?&]v=(\d+)', reel_input)
            story_fbid_match = re.search(r'[?&]story_fbid=(\d+)', reel_input)
            
            if reel_match:
                target_shortcode = reel_match.group(1)
            elif share_match:
                target_shortcode = share_match.group(1)
            elif v_match:
                target_shortcode = v_match.group(1)
            elif story_fbid_match:
                # story_fbid is a post/story ID that redirects to the actual reel ID.
                # Do not set target_shortcode here; it will be resolved from the redirect URL after navigating.
                target_shortcode = None
            elif reel_input.strip().isdigit():
                target_shortcode = reel_input.strip()

            # Check if an explicit profile ID exists in reel_input (e.g. from resolved story.php)
            story_id_match = re.search(r'[?&]id=(\d+)', reel_input)
            initial_profile_id = story_id_match.group(1) if story_id_match else None

            # Canonicalize to standard Reel URL (only when we have a real reel shortcode, not for story.php)
            if target_shortcode and "story" not in reel_input.lower():
                reel_input = f"https://www.facebook.com/reel/{target_shortcode}/"

        # Resolve profile_input if provided
        if profile_input:
            if "/share/" in profile_input:
                log("Error: Profile URL is a mobile share link (/share/...). Facebook immediately challenges the session and logs you out when visiting share links in a headless browser.")
                log("Please open the profile share link on your phone/browser, copy the final profile URL (e.g. facebook.com/username or profile.php?id=...), and use that instead.")
                browser.close()
                return [], None
                
            cleaned_profile = clean_facebook_url(profile_input)
            reels_url = get_reels_url(cleaned_profile)
            if 'profile.php' in cleaned_profile:
                match_id = re.search(r'id=(\d+)', cleaned_profile)
                if match_id:
                    username = f"user_{match_id.group(1)}"
                else:
                    username = "facebook_creator"
            else:
                parts = cleaned_profile.split('/')
                username = parts[-1]
                if username == "reels":
                    username = parts[-2]

        # Step 2: Resolve author page from Reel URL if profile_input was not provided
        if is_reel_url and not profile_input:
            log(f"Target Reel ID: {target_shortcode or 'Resolving via redirect...'}. Fetching details directly to identify author...")
            goto_with_retry(page, reel_input)
            page.wait_for_timeout(4000)

            # Try to bypass 18+ or sensitive content interstitials if present
            try:
                for selector in [
                    'div[role="button"]:has-text("See Video")', 'div[role="button"]:has-text("See video")',
                    'div[role="button"]:has-text("Watch anyway")', 'div[role="button"]:has-text("I understand")',
                    'div[role="button"]:has-text("Continue")', 'button:has-text("See Video")', 'button:has-text("See video")'
                ]:
                    btn = page.query_selector(selector)
                    if btn:
                        log("Dismissing 18+ / sensitive content interstitial overlay...")
                        btn.click()
                        page.wait_for_timeout(2500)
                        break
            except Exception:
                pass
            
            current_url = page.url
            log(f"Current page URL after redirect: {current_url}")
            
            if "recover" in current_url.lower() or "login" in current_url.lower() or "checkpoint" in current_url.lower():
                log("Error: Session expired or challenged by Facebook security checkpoint (redirected to recovery/login). Please re-login via CLI (Option 1).")
                browser.close()
                return [], None
                
            auth_cookies = {c['name']: c['value'] for c in context.cookies()}
            logged_in_c_user = auth_cookies.get('c_user', '')

            canonical_match = re.search(r'/(?:reel|watch|videos)/(?:[^/]+/)?(\d+)', current_url)
            if canonical_match:
                target_shortcode = canonical_match.group(1)
                target_aliases.add(target_shortcode)
                log(f"Resolved canonical numeric Reel ID: {target_shortcode}")
            else:
                story_fbid_match = re.search(r'[?&](?:story_fbid|v)=(\d+)', current_url)
                if story_fbid_match:
                    target_shortcode = story_fbid_match.group(1)
                    target_aliases.add(target_shortcode)
                    log(f"Resolved canonical numeric Reel ID from query param: {target_shortcode}")

            # Extract exact target reel timestamp and canonical video aliases directly while on the reel page
            try:
                target_page_html = page.content()
                v_matches = re.findall(r'\"video\":\{\"id\":\"(\d+)\"', target_page_html) + re.findall(r'\"video_id\":\"(\d+)\"', target_page_html)
                for vid in v_matches:
                    target_aliases.add(str(vid))
                p_matches = re.findall(r'\"post_id\":\"(\d+)\"', target_page_html)
                for pid in p_matches:
                    target_aliases.add(str(pid))
                if v_matches and v_matches[0] != target_shortcode:
                    log(f"Mapped story/post ID {target_shortcode} to canonical video shortcode: {v_matches[0]} (aliases: {list(target_aliases)})")
                    target_shortcode = v_matches[0]
                    target_aliases.add(target_shortcode)

            except Exception as t_err:
                log(f"Note: Error resolving target reel aliases: {t_err}")
                
            # Try to get the profile_link and fallback username first
            profile_id = initial_profile_id
            profile_link = f"https://www.facebook.com/profile.php?id={profile_id}" if profile_id else None
            
            story_match = re.search(r'[?&]id=(\d+)', current_url)
            if story_match:
                profile_id = story_match.group(1)
                profile_link = f"https://www.facebook.com/profile.php?id={profile_id}"

            # Extract title author as high-reliability hint
            page_title = page.title()
            title_author = ""
            if " - " in page_title:
                cand = page_title.split(" - ")[0].strip()
                if cand and cand.lower() not in ['facebook', 'watch', 'reel', 'video', 'log in', 'sign up']:
                    title_author = cand
            elif " | " in page_title:
                cand = page_title.split(" | ")[0].strip()
                if cand and cand.lower() not in ['facebook', 'watch', 'reel', 'video', 'log in', 'sign up']:
                    title_author = cand

            # Always try to evaluate the page DOM or JSON-LD to get the actual account name/link!
            creator_info = page.evaluate("""
                ({ c_user, profile_id }) => {
                    const blacklist = [
                        '/reel', '/watch', '/videos', '/sharer', '/home', '/login', '/recover',
                        '/groups', '/friends', '/marketplace', '/notifications', '/messages',
                        '/bookmarks', '/settings', '/policies', '/privacy', '/about', '/terms',
                        '/help', '/ads', '/legal', '/cookies', '/contact', '/careers', '/local',
                        '/places', '/games', '/events', '/fundraisers', '/services', '/saved',
                        '/memories', '/gaming', '/live', '/feed', '/explore', '/menu',
                        '/ad_campaign', '/business', '/me', 'ref=bookmarks', '/stories', '/story'
                    ];
                    
                    const isBlacklisted = (href) => {
                        if (!href) return true;
                        if (c_user && href.includes(c_user)) return true;
                        return blacklist.some(item => href.includes(item));
                    };

                    // 0. If profile_id is known from URL, find link containing this ID
                    if (profile_id) {
                        const idLinks = Array.from(document.querySelectorAll(`a[href*="${profile_id}"]`));
                        for (const a of idLinks) {
                            const text = (a.innerText || "").trim();
                            if (text.length > 0 && !isBlacklisted(a.href)) {
                                return { href: a.href, text: text };
                            }
                        }
                    }

                    // 1. Try to find links next to Follow/Following buttons (highly specific creator card)
                    const buttons = Array.from(document.querySelectorAll('div[role="button"], span[role="button"], button'));
                    for (const btn of buttons) {
                        const btnText = btn.innerText || "";
                        if (btnText.includes("Follow") || btnText.includes("Following") || btnText.includes("फ़ॉलो")) {
                            const parent = btn.closest('div, section');
                            if (parent) {
                                const ownerLink = parent.querySelector('a[role="link"]');
                                if (ownerLink && ownerLink.href && !isBlacklisted(ownerLink.href)) {
                                    return { href: ownerLink.href, text: (ownerLink.innerText || "").trim() };
                                }
                            }
                        }
                    }

                    // 2. Fallback to owner profile aria-label links
                    const ownerLink = document.querySelector('a[aria-label="See owner profile"], a[aria-label*="owner profile"], a[aria-label*="creator profile"]');
                    if (ownerLink && ownerLink.href && !isBlacklisted(ownerLink.href)) {
                        return { href: ownerLink.href, text: (ownerLink.innerText || "").trim() };
                    }

                    // 3. Fallback to links near main headings or author cards (only if profile_id unknown)
                    if (!profile_id) {
                        const links = Array.from(document.querySelectorAll('div[role="main"] a, div[data-pagelet="root"] a, h2 a, h3 a, strong a'));
                        for (const a of links) {
                            const href = a.href || "";
                            if (href.includes('facebook.com/') && 
                                a.pathname !== '/' && a.pathname !== '' &&
                                !isBlacklisted(href)) {
                                const text = (a.innerText || "").trim();
                                if (text.length > 0 && !text.toLowerCase().includes('log in') && !text.toLowerCase().includes('sign up')) {
                                    return { href, text: text };
                                }
                            }
                        }
                    }
                    return null;
                }
            """, {"c_user": logged_in_c_user, "profile_id": profile_id})
            
            if not creator_info:
                log("Creator DOM links not found. Checking JSON page source metadata fallback...")
                try:
                    html_content = page.content()
                    # Extract owner user ID and name from server JSON state
                    owner_match = re.search(r'"owner"\s*:\s*\{[^{}]*?"id"\s*:\s*"(\d+)"[^{}]*?"name"\s*:\s*"([^"]+)"', html_content)
                    if owner_match:
                        p_id = owner_match.group(1)
                        owner_name = owner_match.group(2)
                        if not logged_in_c_user or p_id != logged_in_c_user:
                            creator_info = {
                                'href': f"https://www.facebook.com/profile.php?id={p_id}",
                                'text': owner_name
                            }
                            log(f"Author Identified from JSON page metadata: {owner_name} | ID: {p_id}")
                except Exception as meta_ex:
                    log(f"Warning: Page source JSON metadata parsing failed: {meta_ex}")

            # Assign resolved values
            if creator_info and logged_in_c_user and logged_in_c_user in creator_info['href']:
                creator_info = None

            if profile_id:
                profile_link = f"https://www.facebook.com/profile.php?id={profile_id}"
                if creator_info and creator_info.get('text') and profile_id in creator_info.get('href', ''):
                    username = creator_info['text'].strip()
                elif title_author:
                    username = title_author
                else:
                    username = f"user_{profile_id}"
            elif creator_info:
                profile_link = clean_facebook_url(creator_info['href'])
                raw_name = creator_info['text'].strip()
                if raw_name:
                    username = raw_name
                elif title_author:
                    username = title_author
                else:
                    if 'profile.php' in profile_link:
                        match_id = re.search(r'id=(\d+)', profile_link)
                        username = f"user_{match_id.group(1)}" if match_id else "fb_user"
                    else:
                        username = profile_link.rstrip('/').split('/')[-1]
            elif profile_link:
                username = title_author if title_author else f"user_{profile_id}"
            elif title_author:
                username = title_author

            if title_author and (not username or username.startswith("user_") or username == "fb_user"):
                username = title_author
            
            if profile_link:
                # Sanitize username so it doesn't contain bad filesystem characters
                username = re.sub(r'[\/*?:"<>|]', '_', username).strip()
                reels_url = get_reels_url(profile_link)
                log(f"Author Identified: {username} | Profile URL: {profile_link}")
            else:
                log("Warning: Could not identify creator page from Reel URL overlay. Scraping single reel details only.")
                browser.close()
                return [], None

        elif is_reel_url and profile_input:
            # We already have profile_input. Just resolve target_shortcode by navigating to reel_input (redirect check only)
            log(f"Resolving canonical Reel ID from target link: {reel_input}...")
            goto_with_retry(page, reel_input)
            page.wait_for_timeout(3000)
            current_url = page.url
            canonical_match = re.search(r'/(?:reel|watch|videos)/(?:[^/]+/)?(\d+)', current_url)
            if canonical_match:
                target_shortcode = canonical_match.group(1)
                target_aliases.add(target_shortcode)
                log(f"Resolved canonical numeric Reel ID to stop at: {target_shortcode}")
            else:
                story_fbid_match = re.search(r'[?&](?:story_fbid|v)=(\d+)', current_url)
                if story_fbid_match:
                    target_shortcode = story_fbid_match.group(1)
                    target_aliases.add(target_shortcode)
                    log(f"Resolved canonical numeric Reel ID from query param to stop at: {target_shortcode}")

            try:
                target_page_html = page.content()
                v_matches = re.findall(r'\"video\":\{\"id\":\"(\d+)\"', target_page_html) + re.findall(r'\"video_id\":\"(\d+)\"', target_page_html)
                for vid in v_matches:
                    target_aliases.add(str(vid))
                p_matches = re.findall(r'\"post_id\":\"(\d+)\"', target_page_html)
                for pid in p_matches:
                    target_aliases.add(str(pid))
                if v_matches and v_matches[0] != target_shortcode:
                    log(f"Mapped story/post ID {target_shortcode} to canonical video shortcode: {v_matches[0]} (aliases: {list(target_aliases)})")
                    target_shortcode = v_matches[0]
                    target_aliases.add(target_shortcode)

            except Exception as t_err:
                log(f"Note: Error resolving target aliases: {t_err}")

        
        # Step 3: Go to Reels Tab and scroll
        log(f"Navigating to Reels tab: {reels_url}")
        goto_with_retry(page, reels_url)
        page.wait_for_timeout(4000)
        
        current_url = page.url
        if "recover" in current_url.lower() or "login" in current_url.lower() or "checkpoint" in current_url.lower():
            log("Error: Session expired or challenged by Facebook security checkpoint (redirected to recovery/login). Please re-login via CLI (Option 1).")
            browser.close()
            return [], None

        # Check for profile name on page if not resolved
        if not username:
            username = page.title().split('|')[0].strip() or "facebook_creator"

        log(f"Scrolling and extracting reels for @{username}...")
        all_reels = []
        seen_shortcodes = set()
        found_target = False
        scroll_count = 0
        last_new_reel_time = time.time()
        stall_count = 0

        while not found_target:
            if is_cancelled():
                log("Cancellation requested. Stopping...")
                break

            # DOM-level extraction of links and play counts
            batch_reels = page.evaluate(r"""
                () => {
                    const anchors = Array.from(document.querySelectorAll('a'));
                    const items = [];
                    const seen = new Set();
                    
                    for (const a of anchors) {
                        if (!a.href) continue;
                        
                        let reelUrl = null;
                        let shortcode = null;
                        
                        const reelMatch = a.href.match(/\/reel\/(\d+)/);
                        const watchMatch = a.href.match(/\/watch\/\?v=(\d+)/);
                        const vMatch = a.href.match(/[?&]v=(\d+)/);
                        const videoMatch = a.href.match(/\/(?:videos|video)\/(\d+)/);
                        
                        if (reelMatch) {
                            shortcode = reelMatch[1];
                            reelUrl = `https://www.facebook.com/reel/${shortcode}/`;
                        } else if (watchMatch) {
                            shortcode = watchMatch[1];
                            reelUrl = `https://www.facebook.com/reel/${shortcode}/`;
                        } else if (vMatch && (a.href.includes('facebook.com') || a.href.startsWith('/'))) {
                            shortcode = vMatch[1];
                            reelUrl = `https://www.facebook.com/reel/${shortcode}/`;
                        } else if (videoMatch) {
                            shortcode = videoMatch[1];
                            reelUrl = `https://www.facebook.com/reel/${shortcode}/`;
                        }
                        
                        if (!reelUrl || seen.has(reelUrl)) continue;
                        seen.add(reelUrl);
                        
                        // Helper to reject dates (e.g. '19 June', '28 July') and relative time ('2 hours ago')
                        const isDateOrRelativeTime = (str) => {
                            if (!str) return false;
                            const s = str.toLowerCase();
                            const dateKeywords = [
                                'jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
                                'january', 'february', 'march', 'april', 'june', 'july', 'august', 'september', 'october', 'november', 'december',
                                'ago', 'yesterday', 'hour', 'hours', 'hr', 'hrs', 'day', 'days', 'week', 'weeks', 'month', 'months', 'year', 'years', 'yr', 'yrs'
                            ];
                            return dateKeywords.some(kw => new RegExp('\\b' + kw + '\\b', 'i').test(s));
                        };

                        // Extract play count overlay text
                        let playsText = "0";
                        const selfText = (a.innerText || "").trim();
                        
                        // 1. Check if the link text itself is a play count (e.g. "100K", "5.2M", "500" or localized equivalents)
                        if (selfText.match(/^\d+(\.\d+)?\s*[\p{L}\p{M}\s]{0,12}$/ui) && !isDateOrRelativeTime(selfText)) {
                            playsText = selfText;
                        } else {
                            // 2. Otherwise traverse parent tree
                            let parent = a.parentElement;
                            for (let i = 0; i < 6; i++) {
                                if (!parent) break;
                                
                                // Prevent leaking to grid container holding multiple cards
                                const shortcodesInParent = new Set();
                                const parentLinks = parent.querySelectorAll('a');
                                for (const link of parentLinks) {
                                    const h = link.href || "";
                                    const m1 = h.match(/\/reel\/(\d+)/);
                                    const m2 = h.match(/\/watch\/\?v=(\d+)/);
                                    const m3 = h.match(/[?&]v=(\d+)/);
                                    const sc = m1 ? m1[1] : (m2 ? m2[1] : (m3 ? m3[1] : null));
                                    if (sc) {
                                        shortcodesInParent.add(sc);
                                    }
                                }
                                if (shortcodesInParent.size > 1) {
                                    break;
                                }
                                
                                const text = parent.innerText || "";
                                if (text.length > 0 && text.length < 250) {
                                    const lines = text.split('\n').map(l => l.trim()).filter(Boolean);
                                    for (const line of lines) {
                                        if (line.match(/^\d+(\.\d+)?\s*[\p{L}\p{M}\s]{0,12}$/ui) && !isDateOrRelativeTime(line)) {
                                            playsText = line;
                                            break;
                                        }
                                    }
                                }
                                if (playsText !== "0") break;
                                parent = parent.parentElement;
                            }
                        }
                        
                        // Check if this reel card or container has any pinned indicators
                        let isPinned = false;
                        let pinParent = a;
                        for (let pDepth = 0; pDepth < 8; pDepth++) {
                            if (!pinParent || pinParent === document.body) break;
                            const pinEl = pinParent.querySelector?.('[aria-label*="pin" i], [title*="pin" i]');
                            if (pinEl) {
                                const lbl = (pinEl.getAttribute('aria-label') || pinEl.getAttribute('title') || '').toLowerCase();
                                if (/\b(pin|pinned|pinned reel|pinned post)\b/i.test(lbl) || lbl === 'pin' || lbl === 'pinned') {
                                    isPinned = true;
                                    break;
                                }
                            }
                            const pTxt = pinParent.innerText || "";
                            if (/\b(pinned|pinned reel|pinned post)\b/i.test(pTxt) && pTxt.length < 30) {
                                isPinned = true;
                                break;
                            }
                            const svgs = pinParent.querySelectorAll?.('svg');
                            if (svgs) {
                                for (const s of svgs) {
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

                        items.push({ shortcode, url: reelUrl, playsText, isPinned });
                    }
                    return items;
                }
            """)

            new_reels_added = 0
            for item in batch_reels:
                sc = item['shortcode']
                parsed_plays = parse_plays_count(item['playsText'])
                
                # Check if already seen
                existing = None
                for r in all_reels:
                    if r['shortcode'] == sc:
                        existing = r
                        break
                        
                if existing:
                    # Update play count if existing was 0/unloaded and the new one is loaded (> 0)
                    if existing['plays'] == 0 and parsed_plays > 0:
                        existing['plays'] = parsed_plays
                        existing['plays_text'] = item['playsText']
                        log(f"Updated play count for Reel {sc}: {item['playsText']}")
                else:
                    seen_shortcodes.add(sc)
                    new_reels_added += 1
                    record = {
                        "shortcode": sc,
                        "url": item['url'],
                        "plays": parsed_plays,
                        "plays_text": item['playsText'],
                        "author": username,
                        "is_pinned": item.get('isPinned', False),
                        "date": "Recent",
                        "timestamp": 0
                    }
                    all_reels.append(record)
                
                # Stop if we hit target starting Reel (unless Scrape All is True)
                is_target_hit = False
                if is_reel_url and not scrape_all:
                    if (target_shortcode and sc == target_shortcode) or (sc in target_aliases):
                        is_target_hit = True
                    elif any(alias and alias in item.get('url', '') for alias in target_aliases):
                        is_target_hit = True

                if is_target_hit:
                    found_target = True
                    log(f"Target Reel reached: {sc}. Stopping scroll.")
                    break

            if new_reels_added > 0:
                last_new_reel_time = time.time()
                stall_count = 0
            else:
                stall_count += 1

            if found_target:
                break

            # Scroll timeout check: when searching for a target reel, do NOT stop prematurely!
            max_stall_time = 180 if (is_reel_url and not scrape_all and (target_shortcode or target_aliases)) else 45
            max_stall_scrolls = 70 if (is_reel_url and not scrape_all and (target_shortcode or target_aliases)) else 25

            # Check if Facebook is actively loading new reels (spinner present)
            is_loading_spinner = False
            try:
                is_loading_spinner = page.evaluate("""() => {
                    const sp = document.querySelector('[role="progressbar"], svg[aria-label*="Loading" i], [aria-label*="Loading" i]');
                    return sp !== null;
                }""")
            except Exception:
                pass
            if is_loading_spinner:
                page.wait_for_timeout(1500)
                if stall_count > 0:
                    stall_count -= 1

            if time.time() - last_new_reel_time > max_stall_time or stall_count >= max_stall_scrolls:
                log(f"Reached bottom of profile or reached stall limit ({max_stall_time}s timeout / {stall_count} stalled scrolls).")
                break

            # Dismiss any "See more on Facebook" / login / cookie modals that freeze scrolling
            try:
                page.evaluate("""() => {
                    const closeBtn = document.querySelector("[aria-label='Close'], [aria-label='close'], div[role='button']:has(svg path[d*='M15.707'])");
                    if (closeBtn) closeBtn.click();
                    const dialogs = document.querySelectorAll("[role='dialog'], [role='alertdialog']");
                    for (const d of dialogs) {
                        d.remove();
                    }
                    document.body.style.overflow = "auto";
                    document.documentElement.style.overflow = "auto";
                }""")
            except Exception:
                pass

            # Robust scroll down
            try:
                page.mouse.move(600, 500)
            except Exception:
                pass

            if stall_count >= 2:
                # Nudge strategy: scroll up slightly then down hard to re-trigger intersection observer
                page.evaluate("""() => {
                    const all = document.querySelectorAll("*");
                    for (const el of all) {
                        if (el.scrollHeight > el.clientHeight + 40 && el.clientHeight > 200) {
                            el.scrollTop = Math.max(0, el.scrollTop - 600);
                        }
                    }
                    window.scrollBy(0, -600);
                }""")
                page.wait_for_timeout(300)
                try:
                    page.mouse.wheel(0, -500)
                except Exception:
                    pass
                page.wait_for_timeout(200)
                page.evaluate("""() => {
                    const all = document.querySelectorAll("*");
                    for (const el of all) {
                        if (el.scrollHeight > el.clientHeight + 40 && el.clientHeight > 200) {
                            el.scrollTop = el.scrollHeight;
                        }
                    }
                    window.scrollTo(0, document.body.scrollHeight);
                }""")
                try:
                    page.mouse.wheel(0, 1500)
                    page.keyboard.press("PageDown")
                    page.keyboard.press("End")
                except Exception:
                    pass
                page.wait_for_timeout(1200)
            else:
                try:
                    page.mouse.wheel(0, 800)
                    page.wait_for_timeout(200)
                    page.mouse.wheel(0, 800)
                except Exception:
                    pass
                page.evaluate("""() => {
                    const all = document.querySelectorAll("*");
                    for (const el of all) {
                        if (el.scrollHeight > el.clientHeight + 40 && el.clientHeight > 200) {
                            el.scrollTop += 1200;
                        }
                    }
                    window.scrollBy(0, 1200);
                }""")
                try:
                    page.keyboard.press("PageDown")
                except Exception:
                    pass
                page.wait_for_timeout(700)

            scroll_count += 1
            log(f"Collected {len(all_reels)} reels... (Scroll {scroll_count})")

            # Mini sleep rest
            if scroll_count % 8 == 0:
                time.sleep(random.uniform(2, 3.5))

        # Filter reels to only keep ones uploaded AFTER the given reel link (strictly newer), AND include the target reel itself!
        filtered_reels = []
        if is_reel_url and not scrape_all:
            for r in all_reels:
                filtered_reels.append(r)
                # When target starting reel is reached, include it and STOP!
                if (target_shortcode and r['shortcode'] == target_shortcode) or (r['shortcode'] in target_aliases) or any(alias and alias in r['url'] for alias in target_aliases):
                    log(f"Target Reel reached: {r['shortcode']}. Included in scraped results.")
                    break
        else:
            filtered_reels = all_reels

        # Detect and filter out pinned reels (0 network calls)
        try:
            page_html = page.content()
            page_ts_map = extract_reel_timestamps_from_html(page_html)
            for r in filtered_reels:
                sc = r.get('shortcode')
                if sc in page_ts_map and page_ts_map[sc] > 0:
                    r['timestamp'] = page_ts_map[sc]
                    r['date'] = format_ts_to_ist(page_ts_map[sc])
        except Exception:
            pass

        # Chronological inversion check: Feed is newest to oldest. If an earlier reel has an older timestamp than subsequent reels, it was pinned!
        valid_ts = [(i, r['timestamp']) for i, r in enumerate(filtered_reels) if r.get('timestamp', 0) > 0]
        if len(valid_ts) >= 2:
            for i in range(len(valid_ts) - 1):
                idx_curr, ts_curr = valid_ts[i]
                idx_next, ts_next = valid_ts[i + 1]
                if ts_curr < ts_next:
                    filtered_reels[idx_curr]['is_pinned'] = True

        # Exclude any reel identified as pinned (via DOM badge or chronological inversion)
        excluded_pinned = []
        final_filtered = []
        for d in filtered_reels:
            if d.get('is_pinned', False):
                excluded_pinned.append(d)
            else:
                final_filtered.append(d)

        if excluded_pinned:
            log(f"📌 Excluded {len(excluded_pinned)} pinned reel(s):")
            for ex in excluded_pinned[:5]:
                log(f"   - {ex.get('url')} (Plays: {ex.get('plays_text', '0')})")
            if len(excluded_pinned) > 5:
                log(f"   ... and {len(excluded_pinned)-5} more.")

        filtered_reels = final_filtered

        log(f"Scrape Complete. Captured {len(filtered_reels)} reels.")
        try:
            page.unroute("**/*")
        except Exception:
            pass
        try:
            context.close()
        except Exception:
            pass
        try:
            browser.close()
        except Exception:
            pass
        return filtered_reels, username

# --- Background Queue Worker Loop ---
def run_background_scrape(session_id):
    with scrape_tasks_lock:
        if session_id not in scrape_tasks: return
        task = scrape_tasks[session_id]
        urls = task.get("urls") or []
        cancel_evt = task["event"]
        scrape_all = task.get("scrape_all", False)
        task["status"] = "running"

    def logger_callback(msg):
        with scrape_tasks_lock:
            if session_id in scrape_tasks:
                scrape_tasks[session_id]["logs"].append(msg)
                if len(scrape_tasks[session_id]["logs"]) > 100:
                    scrape_tasks[session_id]["logs"].pop(0)

    with scrape_lock:
        if cancel_evt.is_set():
            with scrape_tasks_lock: scrape_tasks[session_id]["status"] = "cancelled"
            return

        try:
            all_results = []
            usernames = []
            failed_indices = []
            total_urls = len(urls)
            
            logger_callback(f"Starting bulk Facebook scrape of {total_urls} profile(s)/link(s)...")
            
            for index, url in enumerate(urls):
                if cancel_evt.is_set():
                    logger_callback("Scrape cancelled by user.")
                    break
                    
                logger_callback(f"[{index + 1}/{total_urls}] Processing URL: {url}")
                try:
                    results, u_name = scrape_facebook_profile_reels(url, logger=logger_callback, cancel_event=cancel_evt, scrape_all=scrape_all)
                    if results:
                        all_results.extend(results)
                        if u_name and u_name not in usernames:
                            usernames.append(u_name)
                        logger_callback(f"[{index + 1}/{total_urls}] Successfully scraped {len(results)} reels for creator: @{u_name}")
                        
                        # Real-time individual output save to "WIN" folder
                        try:
                            win_dir = os.path.join(os.getcwd(), "WIN")
                            os.makedirs(win_dir, exist_ok=True)
                            
                            # Format: WIN/fb_username_YYYYMMDD_HHMMSS.csv
                            timestamp_str = time.strftime("%Y%m%d_%H%M%S")
                            win_base = f"fb_{u_name or 'unknown'}_{timestamp_str}"
                            win_csv = os.path.join(win_dir, f"{win_base}.csv")
                            win_xlsx = os.path.join(win_dir, f"{win_base}.xlsx")
                            
                            # Write CSV
                            with open(win_csv, "w", newline="", encoding="utf-8") as wf:
                                keys = list(results[0].keys())
                                preferred_order = ['author', 'url', 'plays', 'date', 'plays_text', 'shortcode', 'timestamp']
                                final_keys = [k for k in preferred_order if k in keys] + [k for k in keys if k not in preferred_order]
                                dict_writer = csv.DictWriter(wf, fieldnames=final_keys)
                                dict_writer.writeheader()
                                dict_writer.writerows(results[::-1])
                            
                            # Write Excel
                            try:
                                import pandas as pd
                                df = pd.read_csv(win_csv)
                                df.to_excel(win_xlsx, index=False)
                                logger_callback(f"Saved completed results to WIN folder: WIN/{win_base}.xlsx ✅")
                            except Exception as exc:
                                logger_callback(f"Saved CSV only to WIN folder (Excel conversion failed: {exc})")
                        except Exception as win_err:
                            logger_callback(f"Warning: Failed to save to WIN folder: {win_err}")
                    else:
                        failed_indices.append(index + 1)
                        logger_callback(f"[{index + 1}/{total_urls}] No new reels found or failed for: {url}")
                except Exception as e:
                    failed_indices.append(index + 1)
                    logger_callback(f"[{index + 1}/{total_urls}] Error: {str(e)}")
            
            if failed_indices:
                logger_callback(f"⚠️ Bulk Run Summary: The following link numbers failed to scrape: {failed_indices}")
            else:
                logger_callback("✅ Bulk Run Summary: All links scraped successfully!")

            if cancel_evt.is_set():
                with scrape_tasks_lock: scrape_tasks[session_id]["status"] = "cancelled"
                return

            # Save consolidated results & total merged sheet
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            merged_filename_base = f"fb_total_merged_{timestamp}"
            
            filepath_csv = os.path.join("outputs", f"{session_id}.csv")
            filepath_xlsx = os.path.join("outputs", f"{session_id}.xlsx")
            
            win_dir = os.path.join(os.getcwd(), "WIN")
            os.makedirs(win_dir, exist_ok=True)
            win_merged_xlsx = os.path.join(win_dir, f"{merged_filename_base}.xlsx")
            win_merged_csv = os.path.join(win_dir, f"{merged_filename_base}.csv")
            root_merged_xlsx = os.path.join(os.getcwd(), f"{merged_filename_base}.xlsx")

            if all_results:
                keys = list(all_results[0].keys())
                preferred_order = ['author', 'url', 'plays', 'date', 'plays_text', 'shortcode', 'timestamp']
                final_keys = [k for k in preferred_order if k in keys] + [k for k in keys if k not in preferred_order]
                
                # Write CSV files (outputs + WIN)
                for path in [filepath_csv, win_merged_csv]:
                    try:
                        with open(path, "w", newline="", encoding="utf-8") as f:
                            dict_writer = csv.DictWriter(f, fieldnames=final_keys, extrasaction='ignore')
                            dict_writer.writeheader()
                            dict_writer.writerows(all_results)
                    except Exception as err_csv:
                        logger_callback(f"Error saving CSV to {path}: {err_csv}")

                # Create multi-tab Excel with 'All Reels' and 'Creator Summary'
                try:
                    import pandas as pd
                    df_all = pd.DataFrame(all_results)
                    if 'is_pinned' in df_all.columns:
                        df_all = df_all.drop(columns=['is_pinned'])
                    
                    col_order = [c for c in final_keys if c in df_all.columns]
                    df_all = df_all[col_order]

                    summary_rows = []
                    for author, grp in df_all.groupby("author", sort=False):
                        t_reels = len(grp)
                        t_plays = grp["plays"].sum() if "plays" in grp else 0
                        avg_p = int(grp["plays"].mean()) if t_reels > 0 and "plays" in grp else 0
                        top_link = "N/A"
                        if "plays" in grp and t_reels > 0:
                            try:
                                top_link = grp.loc[grp["plays"].idxmax()]["url"]
                            except Exception:
                                pass
                        summary_rows.append({
                            "Creator": f"@{author}" if not str(author).startswith("@") else author,
                            "Total Reels Scraped": t_reels,
                            "Total Plays": t_plays,
                            "Average Plays": avg_p,
                            "Top Viral Reel": top_link,
                            "Status": "Success"
                        })
                    df_summary = pd.DataFrame(summary_rows)

                    # Save Excel to outputs, WIN, and root
                    for target_xlsx in [filepath_xlsx, win_merged_xlsx, root_merged_xlsx]:
                        try:
                            with pd.ExcelWriter(target_xlsx, engine="openpyxl") as writer:
                                df_all.to_excel(writer, sheet_name="All Reels", index=False)
                                if not df_summary.empty:
                                    df_summary.to_excel(writer, sheet_name="Creator Summary", index=False)
                        except Exception as w_exc:
                            df_all.to_excel(target_xlsx, index=False)

                    logger_callback(f"🎉 Saved TOTAL MERGED sheet ({len(all_results)} reels) to: WIN/{merged_filename_base}.xlsx ✅")
                    logger_callback(f"📁 Root backup merged sheet saved: {merged_filename_base}.xlsx ✅")
                except Exception as ex:
                    logger_callback(f"Excel merged generation warning: {ex}")
            else:
                logger_callback("No reels were scraped across the targets.")

            with scrape_tasks_lock:
                scrape_tasks[session_id]["status"] = "completed"
                scrape_tasks[session_id]["results_count"] = len(all_results)
                scrape_tasks[session_id]["download_url"] = f"/download_file/{session_id}.xlsx?name={merged_filename_base}.xlsx"
                scrape_tasks[session_id]["friendly_filename"] = f"{merged_filename_base}.xlsx"
                scrape_tasks[session_id]["logs"].append(f"Successfully finished task! Scraped {len(all_results)} reels. Total merged sheet ready.")

        except Exception as err:
            with scrape_tasks_lock:
                if session_id in scrape_tasks:
                    scrape_tasks[session_id]["status"] = "error"
                    scrape_tasks[session_id]["logs"].append(f"Fatal error: {err}")

def worker_loop():
    print("[Worker] Facebook background worker loop started.")
    while True:
        target_id = None
        with queue_lock:
            if request_queue:
                target_id = request_queue.pop(0)
        if target_id:
            try:
                run_background_scrape(target_id)
            except Exception as e:
                print(f"[Worker] Error: {e}")
        else:
            time.sleep(2)

# --- Flask Server & Dashboard ---
app = Flask(__name__)

# Premium glassmorphism UI template
UI_HTML = """{% raw %}<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>FaceGram - Facebook Reels Scraper</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=Fira+Code:wght@400;500&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #080c14;
            --card-bg: rgba(15, 23, 42, 0.75);
            --card-border: rgba(59, 130, 246, 0.2);
            --accent-primary: #3b82f6;
            --accent-glow: rgba(59, 130, 246, 0.4);
            --text-main: #f8fafc;
            --text-muted: #94a3b8;
            --terminal-bg: #020617;
            --success: #10b981;
            --error: #f43f5e;
            --warning: #f59e0b;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            font-family: 'Outfit', sans-serif;
            background-color: var(--bg-color);
            background-image: 
                radial-gradient(at 0% 0%, rgba(59, 130, 246, 0.15) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(99, 102, 241, 0.1) 0px, transparent 50%);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
        }

        header {
            padding: 2rem;
            text-align: center;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
            background: rgba(15, 23, 42, 0.4);
            backdrop-filter: blur(10px);
        }

        header h1 {
            font-size: 2.2rem;
            font-weight: 700;
            background: linear-gradient(135deg, #60a5fa, #3b82f6);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 0.5rem;
        }

        header p {
            color: var(--text-muted);
            font-size: 0.95rem;
        }

        main {
            flex-grow: 1;
            max-width: 1000px;
            width: 100%;
            margin: 2.5rem auto;
            padding: 0 1.5rem;
            display: grid;
            grid-template-columns: 1fr;
            gap: 2rem;
        }

        .dashboard-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 16px;
            padding: 2rem;
            backdrop-filter: blur(16px);
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
            position: relative;
            overflow: hidden;
        }

        .dashboard-card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 4px;
            background: linear-gradient(90deg, var(--accent-primary), #6366f1);
        }

        .tabs {
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1.5rem;
            border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            padding-bottom: 0.75rem;
        }

        .tab-btn {
            background: none;
            border: none;
            color: var(--text-muted);
            padding: 0.5rem 1rem;
            font-size: 0.95rem;
            font-weight: 600;
            cursor: pointer;
            border-radius: 8px;
            transition: all 0.3s ease;
        }

        .tab-btn:hover {
            color: var(--text-main);
            background: rgba(255, 255, 255, 0.03);
        }

        .tab-btn.active {
            color: var(--text-main);
            background: rgba(59, 130, 246, 0.15);
            border: 1px solid rgba(59, 130, 246, 0.3);
        }

        .tab-content {
            display: none;
        }

        .tab-content.active {
            display: block;
            animation: fadeIn 0.4s ease;
        }

        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(5px); }
            to { opacity: 1; transform: translateY(0); }
        }

        .input-group {
            margin-bottom: 1.5rem;
        }

        .input-group label {
            display: block;
            font-size: 0.9rem;
            font-weight: 600;
            margin-bottom: 0.5rem;
            color: var(--text-muted);
        }

        .input-group input[type="text"] {
            width: 100%;
            padding: 0.9rem 1.2rem;
            background: rgba(2, 6, 23, 0.6);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 10px;
            color: var(--text-main);
            font-family: inherit;
            font-size: 1rem;
            transition: all 0.3s ease;
        }

        .input-group input[type="text"]:focus {
            outline: none;
            border-color: var(--accent-primary);
            box-shadow: 0 0 10px var(--accent-glow);
        }

        .action-btn {
            width: 100%;
            background: linear-gradient(135deg, var(--accent-primary), #2563eb);
            border: none;
            padding: 1rem;
            color: white;
            font-size: 1rem;
            font-weight: 700;
            border-radius: 10px;
            cursor: pointer;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(59, 130, 246, 0.3);
        }

        .action-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(59, 130, 246, 0.5);
        }

        .action-btn:active {
            transform: translateY(0);
        }

        .action-btn:disabled {
            background: rgba(255, 255, 255, 0.05);
            color: var(--text-muted);
            cursor: not-allowed;
            box-shadow: none;
            transform: none;
        }

        .file-dropzone {
            border: 2px dashed rgba(255, 255, 255, 0.15);
            border-radius: 12px;
            padding: 2.5rem 1.5rem;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s ease;
            background: rgba(2, 6, 23, 0.3);
        }

        .file-dropzone:hover {
            border-color: var(--accent-primary);
            background: rgba(59, 130, 246, 0.05);
        }

        .file-dropzone svg {
            width: 40px;
            height: 40px;
            stroke: var(--text-muted);
            fill: none;
            stroke-width: 1.5;
            margin-bottom: 0.75rem;
        }

        .file-dropzone p {
            font-weight: 500;
            margin-bottom: 0.25rem;
        }

        .file-dropzone span {
            font-size: 0.8rem;
            color: var(--text-muted);
        }

        #file-input {
            display: none;
        }

        .selected-file-info {
            display: none;
            align-items: center;
            gap: 0.75rem;
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid rgba(255, 255, 255, 0.08);
            padding: 1rem;
            border-radius: 10px;
            margin-bottom: 1.5rem;
        }

        .selected-file-info.active {
            display: flex;
        }

        .selected-file-info svg {
            width: 24px;
            height: 24px;
            stroke: var(--accent-primary);
            fill: none;
            stroke-width: 2;
        }

        .selected-file-info span {
            flex-grow: 1;
            font-size: 0.95rem;
            font-weight: 500;
        }

        .remove-file-btn {
            background: none;
            border: none;
            color: var(--error);
            cursor: pointer;
            font-weight: 600;
            font-size: 0.9rem;
        }

        /* Terminal Console */
        .terminal-container {
            background: var(--terminal-bg);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 14px;
            overflow: hidden;
            display: flex;
            flex-direction: column;
            height: 350px;
            box-shadow: inset 0 0 20px rgba(0, 0, 0, 0.8);
        }

        .terminal-header {
            background: rgba(15, 23, 42, 0.8);
            padding: 0.75rem 1rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
        }

        .terminal-dots {
            display: flex;
            gap: 0.35rem;
        }

        .dot {
            width: 10px;
            height: 10px;
            border-radius: 50%;
        }

        .dot-red { background: #ef4444; }
        .dot-yellow { background: #eab308; }
        .dot-green { background: #22c55e; }

        .terminal-title {
            font-family: 'Fira Code', monospace;
            font-size: 0.8rem;
            color: var(--text-muted);
        }

        .terminal-body {
            flex-grow: 1;
            padding: 1.2rem;
            overflow-y: auto;
            font-family: 'Fira Code', monospace;
            font-size: 0.85rem;
            line-height: 1.5;
            color: #38bdf8;
            display: flex;
            flex-direction: column;
            gap: 0.4rem;
        }

        .log-entry {
            word-break: break-all;
        }

        .log-error {
            color: var(--error);
        }

        .status-badge {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            font-family: 'Fira Code', monospace;
            font-size: 0.8rem;
        }

        .status-dot-active {
            width: 8px;
            height: 8px;
            background: var(--success);
            border-radius: 50%;
            animation: pulse 1.5s infinite;
        }

        @keyframes pulse {
            0% { transform: scale(0.9); opacity: 0.6; }
            50% { transform: scale(1.2); opacity: 1; }
            100% { transform: scale(0.9); opacity: 0.6; }
        }

        /* Result Download Card */
        .result-card {
            display: none;
            background: rgba(16, 185, 129, 0.06);
            border: 1px solid rgba(16, 185, 129, 0.2);
            border-radius: 12px;
            padding: 1.2rem;
            text-align: center;
            margin-top: 1.5rem;
            animation: popIn 0.3s ease;
        }

        .download-btn {
            display: inline-flex;
            align-items: center;
            gap: 0.5rem;
            background: var(--success);
            color: white;
            padding: 0.75rem 1.5rem;
            border-radius: 8px;
            text-decoration: none;
            font-weight: 700;
            font-size: 0.95rem;
            margin-top: 0.75rem;
            transition: all 0.3s ease;
        }

        .download-btn:hover {
            transform: translateY(-1px);
            box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3);
        }

        @keyframes popIn {
            from { opacity: 0; transform: scale(0.9); }
            to { opacity: 1; transform: scale(1); }
        }
    </style>
</head>
<body>
    <header>
        <h1>FaceGram Scraper</h1>
        <p>Premium real-time Facebook Reels play counts data extractor</p>
    </header>

    <main>
        <div class="dashboard-card">
            <div class="tabs">
                <button class="tab-btn active" onclick="switchTab('single')">Single Link</button>
                <button class="tab-btn" onclick="switchTab('bulk')">Bulk Spreadsheet Upload</button>
            </div>

            <!-- Global Options -->
            <div class="options-group" style="margin-top: 1rem; margin-bottom: 1.5rem; display: flex; align-items: center; gap: 0.75rem; background: rgba(255,255,255,0.03); padding: 1rem; border-radius: 12px; border: 1px solid var(--card-border);">
                <input type="checkbox" id="scrape-all-checkbox" style="width: 20px; height: 20px; cursor: pointer; accent-color: var(--accent-primary);">
                <label for="scrape-all-checkbox" style="cursor: pointer; font-size: 0.95rem; font-weight: 500; color: var(--text-main); user-select: none;">
                    Scrape All Reels (Ignore starting Reel constraint and fetch entire profile)
                </label>
            </div>

            <!-- Single URL Tab -->
            <div id="single-tab" class="tab-content active">
                <div class="input-group">
                    <label for="reel-url">Facebook Reel Link / Profile URL or Username</label>
                    <input type="text" id="reel-url" placeholder="https://www.facebook.com/reel/... or cristiano">
                </div>
                <button id="scrape-single-btn" class="action-btn" onclick="startSingleScrape()">Start Extraction</button>
            </div>

            <!-- Bulk Upload Tab -->
            <div id="bulk-tab" class="tab-content">
                <div class="file-dropzone" id="dropzone" onclick="document.getElementById('file-input').click()">
                    <svg viewBox="0 0 24 24">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12" stroke-linecap="round" stroke-linejoin="round"/>
                    </svg>
                    <p>Drag and drop your Excel or CSV file here</p>
                    <span style="display: block; margin-top: 0.25rem;">Supports .xlsx, .xls, .csv with Reel URLs, Profile URLs, or Usernames</span>
                </div>
                <input type="file" id="file-input" accept=".xlsx,.xls,.csv" onchange="handleFileSelect(this.files)">
                
                <div class="selected-file-info" id="file-info-container">
                    <svg viewBox="0 0 24 24">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" stroke-linecap="round" stroke-linejoin="round"/>
                        <polyline points="14 2 14 8 20 8"/>
                    </svg>
                    <span id="selected-file-name">filename.xlsx</span>
                    <button class="remove-file-btn" onclick="removeSelectedFile()">Remove</button>
                </div>
                
                <button id="scrape-bulk-btn" class="action-btn" onclick="startBulkScrape()" disabled>Upload & Extract</button>
            </div>
        </div>

        <!-- Terminal Console -->
        <div class="terminal-container" id="terminal-container">
            <div class="terminal-header">
                <div class="terminal-dots">
                    <div class="dot dot-red"></div>
                    <div class="dot dot-yellow"></div>
                    <div class="dot dot-green"></div>
                </div>
                <div class="terminal-title">CONSOLE MONITOR</div>
                <div class="status-badge">
                    <div id="status-dot" class="terminal-dot"></div>
                    <span id="status-text">Idle</span>
                </div>
            </div>
            <div class="terminal-body" id="console-logs">
                <div class="log-entry">Welcome to FaceGram Scraper. Log in via CLI first to ensure active session cookie. Ready to accept tasks.</div>
            </div>
        </div>

        <!-- Result Card -->
        <div class="result-card" id="result-card">
            <h3 style="color: var(--success); font-size: 1.15rem; margin-bottom: 0.5rem;">Extraction Finished Successfully!</h3>
            <p id="result-meta" style="font-size: 0.95rem; color: var(--text-muted);"></p>
            <a href="#" class="download-btn" id="download-link" onclick="downloadFile()">
                <svg viewBox="0 0 24 24" style="width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 2.5;">
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                Download Consolidated Excel Sheet
            </a>
        </div>
    </main>

    <script>
        let selectedFile = null;
        let pollingInterval = null;
        let downloadUrl = "";
        let eventSource = null;
        const renderedLogs = new Set();


        function switchTab(tab) {
            document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            
            if (tab === 'single') {
                document.querySelector('.tab-btn[onclick*="single"]').classList.add('active');
                document.getElementById('single-tab').classList.add('active');
            } else {
                document.querySelector('.tab-btn[onclick*="bulk"]').classList.add('active');
                document.getElementById('bulk-tab').classList.add('active');
            }
        }

        // File Dropzone Handling
        const dropzone = document.getElementById('dropzone');
        dropzone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropzone.style.borderColor = 'var(--accent-primary)';
            dropzone.style.background = 'rgba(59, 130, 246, 0.08)';
        });

        dropzone.addEventListener('dragleave', () => {
            dropzone.style.borderColor = 'rgba(255, 255, 255, 0.15)';
            dropzone.style.background = 'rgba(2, 6, 23, 0.3)';
        });

        dropzone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropzone.style.borderColor = 'rgba(255, 255, 255, 0.15)';
            dropzone.style.background = 'rgba(2, 6, 23, 0.3)';
            handleFileSelect(e.dataTransfer.files);
        });

        function handleFileSelect(files) {
            if (files.length > 0) {
                selectedFile = files[0];
                document.getElementById('selected-file-name').textContent = selectedFile.name;
                document.getElementById('file-info-container').classList.add('active');
                document.getElementById('scrape-bulk-btn').disabled = false;
            }
        }

        function removeSelectedFile() {
            selectedFile = null;
            document.getElementById('file-info-container').classList.remove('active');
            document.getElementById('scrape-bulk-btn').disabled = true;
            document.getElementById('file-input').value = "";
        }

        // Console Logging
        function appendLog(msg, isError = false) {
            const container = document.getElementById('console-logs');
            const div = document.createElement('div');
            div.className = 'log-entry' + (isError ? ' log-error' : '');
            
            // Format log timestamp
            const now = new Date();
            const timeStr = now.toTimeString().split(' ')[0];
            div.textContent = `[${timeStr}] ${msg}`;
            
            container.appendChild(div);
            container.scrollTop = container.scrollHeight;
        }

        function resetConsole() {
            document.getElementById('console-logs').innerHTML = "";
            document.getElementById('result-card').style.display = 'none';
            document.getElementById('status-dot').className = 'status-dot-active';
            document.getElementById('status-text').textContent = 'Extracting';
            renderedLogs.clear();
            
            if (eventSource) {
                eventSource.close();
                eventSource = null;
            }
            if (pollingInterval) {
                clearInterval(pollingInterval);
                pollingInterval = null;
            }
        }

        function handleNewLog(message) {
            if (renderedLogs.has(message)) return;
            renderedLogs.add(message);

            if (message === '__FINISHED__') {
                cleanup();
                appendLog("Task finished processing successfully!");
            } else if (message.startsWith('Error:') || message.startsWith('GLOBAL ERROR:')) {
                appendLog(message, true);
            } else {
                appendLog(message);
            }
        }

        function cleanup() {
            if (eventSource) {
                eventSource.close();
                eventSource = null;
            }
            if (pollingInterval) {
                clearInterval(pollingInterval);
                pollingInterval = null;
            }
        }

        // SSE Streaming & Polling
        function listenToStream(reqId) {
            renderedLogs.clear();
            cleanup();
            
            document.getElementById('status-dot').className = 'status-dot-active';
            document.getElementById('status-text').textContent = 'Extracting';
            appendLog(`Connecting to live stream event channel for Task ID: ${reqId}...`);
            
            eventSource = new EventSource(`/stream?id=${reqId}`);
            let lastMessageTime = Date.now();

            eventSource.onmessage = function(event) {
                lastMessageTime = Date.now();
                const message = event.data;
                if (message === "__FINISHED__") {
                    cleanup();
                    pollStatus();
                } else if (message.startsWith(": keep-alive")) {
                    // Do nothing
                } else {
                    handleNewLog(message);
                }
            };

            eventSource.onerror = function(err) {
                console.log("SSE connection error, fallback to backup polling:", err);
                if (eventSource) {
                    eventSource.close();
                    eventSource = null;
                }
                startBackupPolling(reqId);
            };

            // If no message is received for 10 seconds, start status polling
            pollingInterval = setInterval(function() {
                if (Date.now() - lastMessageTime > 10000) {
                    console.log("SSE inactive for 10s, running backup poll...");
                    pollStatus();
                }
            }, 5000);

            async function pollStatus() {
                try {
                    const r = await fetch(`/status/${reqId}`);
                    const data = await r.json();
                    
                    if (data.logs) {
                        data.logs.forEach(l => handleNewLog(l));
                    }
                    
                    if (data.status === 'completed') {
                        cleanup();
                        showSuccess(data.download_url, data.results_count);
                    } else if (data.status === 'error' || data.status === 'cancelled') {
                        cleanup();
                        showFailure(data.status);
                    }
                } catch(e) {
                    console.error("Poll status error:", e);
                }
            }
        }

        function startBackupPolling(reqId) {
            if (pollingInterval) clearInterval(pollingInterval);
            pollingInterval = setInterval(async () => {
                try {
                    const r = await fetch(`/status/${reqId}`);
                    const data = await r.json();
                    
                    if (data.logs) {
                        data.logs.forEach(l => handleNewLog(l));
                    }
                    
                    if (data.status === 'completed') {
                        cleanup();
                        showSuccess(data.download_url, data.results_count);
                    } else if (data.status === 'error' || data.status === 'cancelled') {
                        cleanup();
                        showFailure(data.status);
                    }
                } catch(e) {
                    console.error("Polling error:", e);
                }
            }, 3000);
        }

        function showSuccess(downloadLink, count) {
            downloadUrl = downloadLink;
            document.getElementById('status-dot').className = 'terminal-dot';
            document.getElementById('status-text').textContent = 'Completed';
            if (count > 0) {
                document.getElementById('result-meta').textContent = `Scraped and processed ${count} Reels successfully.`;
            } else {
                document.getElementById('result-meta').textContent = `Scraped Reels successfully.`;
            }
            document.getElementById('result-card').style.display = 'block';
            
            window.scrollTo({
                top: document.body.scrollHeight,
                behavior: 'smooth'
            });
        }

        function showFailure(status) {
            document.getElementById('status-dot').className = 'terminal-dot';
            document.getElementById('status-text').textContent = status.charAt(0).toUpperCase() + status.slice(1);
            appendLog(`Scrape task finished with state: ${status}`, true);
        }

        function downloadFile() {
            if (downloadUrl) {
                window.location.href = downloadUrl;
            }
        }

        async function startSingleScrape() {
            const urlInput = document.getElementById('reel-url');
            const url = urlInput.value.trim();
            if (!url) {
                alert("Please enter a valid Facebook Reel/Watch URL, Profile URL or Username.");
                return;
            }

            const scrapeAll = document.getElementById('scrape-all-checkbox').checked;

            resetConsole();
            appendLog(`Submitting request for: ${url}`);
            
            try {
                const response = await fetch(`/submit?token=lollipop`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ url: url, scrape_all: scrapeAll })
                });
                
                const data = await response.json();
                if (data.error) {
                    appendLog(`Server Error: ${data.error}`, true);
                    document.getElementById('status-dot').className = 'terminal-dot';
                    document.getElementById('status-text').textContent = 'Failed';
                } else {
                    appendLog(`Task queued successfully. Request ID: ${data.request_id}`);
                    listenToStream(data.request_id);
                }
            } catch (err) {
                appendLog(`Connection Error: ${err.message}`, true);
                document.getElementById('status-dot').className = 'terminal-dot';
                document.getElementById('status-text').textContent = 'Failed';
            }
        }

        async function startBulkScrape() {
            if (!selectedFile) return;

            const scrapeAll = document.getElementById('scrape-all-checkbox').checked;

            resetConsole();
            appendLog(`Uploading file: ${selectedFile.name}...`);
            
            const formData = new FormData();
            formData.append('file', selectedFile);
            formData.append('token', 'lollipop');
            formData.append('scrape_all', scrapeAll ? 'true' : 'false');
            
            try {
                const response = await fetch(`/upload`, {
                    method: 'POST',
                    body: formData
                });
                
                const data = await response.json();
                if (data.error) {
                    appendLog(`Server Error: ${data.error}`, true);
                    document.getElementById('status-dot').className = 'terminal-dot';
                    document.getElementById('status-text').textContent = 'Failed';
                } else {
                    appendLog(`File uploaded successfully. Request ID: ${data.request_id}`);
                    listenToStream(data.request_id);
                }
            } catch (err) {
                appendLog(`Connection Error: ${err.message}`, true);
                document.getElementById('status-dot').className = 'terminal-dot';
                document.getElementById('status-text').textContent = 'Failed';
            }
        }
    </script>
</body>
</html>{% endraw %}"""

# --- Flask Server Endpoints ---
@app.route('/')
def user_dashboard():
    return render_template_string(UI_HTML)

@app.route('/submit', methods=['POST', 'GET'])
def submit_request():
    token = request.args.get('token') or request.form.get('token')
    
    is_json = request.is_json
    req_json = request.get_json(silent=True) if is_json else None
    
    if token != 'lollipop':
        return jsonify({"error": "Unauthorized token"}), 401

    url_params = request.args.getlist('url') or request.form.getlist('url')
    form_url = request.form.get('url')
    json_url = req_json.get('url') if req_json else None
    json_urls = req_json.get('urls') if req_json else None
    
    scrape_all = (
        request.values.get('scrape_all', 'false').lower() == 'true' or
        (bool(req_json.get('scrape_all')) if req_json else False)
    )
    
    target_urls = []
    if url_params:
        for up in url_params:
            if ',' in up:
                target_urls.extend([u.strip() for u in up.split(',') if u.strip()])
            else:
                target_urls.append(up)
    if form_url:
        if ',' in form_url:
            target_urls.extend([u.strip() for u in form_url.split(',') if u.strip()])
        else:
            target_urls.append(form_url)
    if json_url:
        if isinstance(json_url, str):
            if ',' in json_url:
                target_urls.extend([u.strip() for u in json_url.split(',') if u.strip()])
            else:
                target_urls.append(json_url)
    if json_urls:
        if isinstance(json_urls, list):
            target_urls.extend([str(u).strip() for u in json_urls if str(u).strip()])
        elif isinstance(json_urls, str):
            if ',' in json_urls:
                target_urls.extend([u.strip() for u in json_urls.split(',') if u.strip()])
            else:
                target_urls.append(json_urls)
                
    seen_urls = set()
    unique_urls = []
    for u in target_urls:
        u_clean = u.strip()
        if u_clean and u_clean not in seen_urls:
            seen_urls.add(u_clean)
            unique_urls.append(u_clean)

    if not unique_urls:
        return jsonify({"error": "Missing target URL or URLs list"}), 400

    session_id = str(uuid.uuid4())
    with scrape_tasks_lock:
        scrape_tasks[session_id] = {
            "logs": [],
            "event": threading.Event(),
            "status": "queued",
            "urls": unique_urls,
            "scrape_all": scrape_all,
            "timestamp": time.time()
        }
        
    with queue_lock:
        request_queue.append(session_id)

    return jsonify({
        "request_id": session_id,
        "status": "queued",
        "message": f"Facebook scrape queued for {len(unique_urls)} targets."
    })

@app.route('/upload', methods=['POST'])
def api_upload():
    token = request.form.get('token') or request.args.get('token')
    if token != 'lollipop':
        return jsonify({"error": "Unauthorized"}), 401

    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400

    _, ext = os.path.splitext(file.filename)
    upload_id = str(uuid.uuid4())
    upload_path = os.path.join("outputs", f"upload_{upload_id}{ext}")
    file.save(upload_path)

    scrape_all = request.form.get('scrape_all', 'false').lower() == 'true' or request.args.get('scrape_all', 'false').lower() == 'true'
    
    with scrape_tasks_lock:
        scrape_tasks[upload_id] = {
            "logs": ["File uploaded. Parsing elements..."],
            "event": threading.Event(),
            "status": "queued",
            "upload_path": upload_path,
            "scrape_all": scrape_all,
            "timestamp": time.time()
        }
        
    def process_upload_worker(uid, path):
        try:
            urls = []
            if path.lower().endswith(('.xlsx', '.xls', '.csv')):
                try:
                    import pandas as pd
                    if path.lower().endswith('.csv'):
                        df = pd.read_csv(path, header=None)
                    else:
                        df = pd.read_excel(path, header=None)
                    
                    for idx, row in df.iterrows():
                        row_url = None
                        for cell in row:
                            if isinstance(cell, str):
                                cell_clean = cell.strip()
                                if "facebook.com" in cell_clean:
                                    row_url = cell_clean
                                    break
                                elif cell_clean and not cell_clean.startswith(('http://', 'https://')) and not ' ' in cell_clean and len(cell_clean) > 0:
                                    row_url = cell_clean
                                    break
                        if row_url:
                            urls.append(row_url)
                except Exception as pe:
                    with open(path, 'r', errors='ignore') as f:
                        for line in f:
                            line_clean = line.strip()
                            if line_clean:
                                urls.append(line_clean)
            else:
                with open(path, 'r', errors='ignore') as f:
                    for line in f:
                        line_clean = line.strip()
                        if line_clean:
                            urls.append(line_clean)

            seen_urls = set()
            unique_urls = []
            for u in urls:
                u_clean = u.strip()
                if u_clean and u_clean not in seen_urls:
                    seen_urls.add(u_clean)
                    unique_urls.append(u_clean)

            if not unique_urls:
                with scrape_tasks_lock:
                    scrape_tasks[uid]["status"] = "error"
                    scrape_tasks[uid]["logs"].append("No valid Facebook Reels or profile targets found.")
                return

            with scrape_tasks_lock:
                scrape_tasks[uid]["urls"] = unique_urls
                scrape_tasks[uid]["logs"].append(f"Found {len(unique_urls)} unique targets in file. Starting scrape...")
                
            run_background_scrape(uid)

        except Exception as e:
            with scrape_tasks_lock:
                if uid in scrape_tasks:
                    scrape_tasks[uid]["status"] = "error"
                    scrape_tasks[uid]["logs"].append(f"Upload process error: {str(e)}")
        finally:
            if os.path.exists(path):
                try: os.remove(path)
                except: pass

    threading.Thread(target=process_upload_worker, args=(upload_id, upload_path), daemon=True).start()

    return jsonify({
        "request_id": upload_id,
        "status": "queued",
        "message": "Bulk spreadsheet received. Processing in background."
    })

@app.route('/status/<req_id>')
def api_status(req_id):
    with scrape_tasks_lock:
        if req_id not in scrape_tasks:
            return jsonify({"error": "Task not found"}), 404
        t = scrape_tasks[req_id]
        return jsonify({
            "status": t["status"],
            "logs": t["logs"],
            "results_count": t.get("results_count", 0),
            "download_url": t.get("download_url", "")
        })

@app.route('/cancel/<req_id>')
def api_cancel(req_id):
    with scrape_tasks_lock:
        if req_id not in scrape_tasks:
            return jsonify({"error": "Task not found"}), 404
        scrape_tasks[req_id]["event"].set()
        scrape_tasks[req_id]["status"] = "cancelled"
        scrape_tasks[req_id]["logs"].append("Task cancelled by client request.")
        return jsonify({"message": "Cancellation request submitted."})

@app.route('/stream')
def api_stream():
    req_id = request.args.get('id')
    def generate():
        last_idx = 0
        last_heartbeat = time.time()
        while True:
            with scrape_tasks_lock:
                if req_id not in scrape_tasks:
                    yield "data: Error: Task ID not found\n\n"
                    break
                t = scrape_tasks[req_id]
                logs = t["logs"]
                status = t["status"]
                
                if last_idx < len(logs):
                    for i in range(last_idx, len(logs)):
                        yield f"data: {logs[i]}\n\n"
                    last_idx = len(logs)
                    last_heartbeat = time.time()
                
                if status in ["completed", "cancelled", "error"]:
                    yield "data: __FINISHED__\n\n"
                    break
                    
            if time.time() - last_heartbeat > 15:
                yield ": keep-alive\n\n"
                last_heartbeat = time.time()
            time.sleep(1)
            
    response = Response(stream_with_context(generate()), mimetype='text/event-stream')
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['X-Accel-Buffering'] = 'no'
    response.headers['Connection'] = 'keep-alive'
    return response

@app.route('/download_file/<filename>')
def download_file(filename):
    clean_name = os.path.basename(filename)
    filepath = os.path.join("outputs", clean_name)
    if not os.path.exists(filepath):
        win_path = os.path.join("WIN", clean_name)
        if os.path.exists(win_path):
            filepath = win_path
        elif os.path.exists(clean_name):
            filepath = clean_name
        else:
            return "File not found", 404

    custom_name = request.args.get('name')
    if not custom_name:
        with scrape_tasks_lock:
            for sid, t in scrape_tasks.items():
                if sid in clean_name:
                    custom_name = t.get("friendly_filename")
                    break
    if not custom_name:
        custom_name = clean_name

    from flask import send_file
    return send_file(filepath, as_attachment=True, download_name=custom_name)

# --- Command Line Interface Main Menu ---
def cli_menu():
    while True:
        print("\n" + "="*40)
        print("     Facebook Reels Scraper CLI")
        print("="*40)
        print("1. Login and Save Facebook Session (Headed)")
        print("2. Test Session Status (Headless)")
        print("3. Scrape Facebook Profile Reels (CLI - Single or Bulk)")
        print("4. Start API Server & Dashboard (Flask port 5040)")
        print("5. Exit")
        
        choice = input("\nSelect an option (1-5): ").strip()
        
        if choice == '1':
            login_and_save_session()
        elif choice == '2':
            test_facebook_session()
        elif choice == '3':
            target_input = input("Enter Facebook Reel URL(s), Profile URL(s), Username(s) (comma-separated or path to .xlsx/.csv/.txt): ").strip()
            scrape_all_opt = input("Scrape all reels? (y/n, default n): ").strip().lower() == 'y'
            if target_input:
                urls = []
                if os.path.exists(target_input):
                    try:
                        import pandas as pd
                        if target_input.lower().endswith(('.xlsx', '.xls')):
                            df = pd.read_excel(target_input, header=None)
                        else:
                            df = pd.read_csv(target_input, header=None)
                        for _, row in df.iterrows():
                            for cell in row:
                                if isinstance(cell, str):
                                    c_clean = cell.strip()
                                    if "facebook.com" in c_clean or (c_clean and not c_clean.startswith(('http://', 'https://')) and not ' ' in c_clean):
                                        urls.append(c_clean)
                                        break
                    except Exception:
                        with open(target_input, 'r', errors='ignore') as f:
                            urls = [line.strip() for line in f if line.strip()]
                else:
                    urls = [u.strip() for u in target_input.split(',') if u.strip()]

                seen = set()
                unique_urls = [u for u in urls if u and not (u in seen or seen.add(u))]
                
                if not unique_urls:
                    print("No valid Facebook targets found.")
                    continue

                print(f"\nProcessing {len(unique_urls)} Facebook target(s)...")
                all_results = []
                usernames = []
                
                win_dir = os.path.join(os.getcwd(), "WIN")
                os.makedirs(win_dir, exist_ok=True)

                for idx, url in enumerate(unique_urls, 1):
                    print(f"\n[{idx}/{len(unique_urls)}] Scraping: {url}")
                    try:
                        results, author = scrape_facebook_profile_reels(url, scrape_all=scrape_all_opt)
                        if results:
                            all_results.extend(results)
                            if author and author not in usernames:
                                usernames.append(author)
                            print(f"-> Successfully scraped {len(results)} reels for {author}")
                            
                            t_str = time.strftime("%Y%m%d_%H%M%S")
                            win_base = f"fb_{author or 'unknown'}_{t_str}"
                            win_csv = os.path.join(win_dir, f"{win_base}.csv")
                            win_xlsx = os.path.join(win_dir, f"{win_base}.xlsx")
                            
                            preferred_order = ['author', 'url', 'plays', 'date', 'plays_text', 'shortcode', 'timestamp']
                            keys = list(results[0].keys())
                            final_keys = [k for k in preferred_order if k in keys] + [k for k in keys if k not in preferred_order]
                            with open(win_csv, "w", newline="", encoding="utf-8") as f:
                                dict_writer = csv.DictWriter(f, fieldnames=final_keys, extrasaction='ignore')
                                dict_writer.writeheader()
                                dict_writer.writerows(results[::-1])
                            try:
                                import pandas as pd
                                df_ind = pd.read_csv(win_csv)
                                df_ind.to_excel(win_xlsx, index=False)
                                print(f"Saved to WIN: WIN/{win_base}.xlsx ✅")
                            except Exception:
                                pass
                        else:
                            print("-> No new reels found or scrape failed.")
                    except Exception as ex:
                        print(f"-> Error scraping {url}: {ex}")

                # Save TOTAL MERGED SHEET
                if all_results:
                    t_str = time.strftime("%Y%m%d_%H%M%S")
                    merged_base = f"fb_total_merged_{t_str}"
                    win_merged_xlsx = os.path.join(win_dir, f"{merged_base}.xlsx")
                    win_merged_csv = os.path.join(win_dir, f"{merged_base}.csv")
                    root_merged_xlsx = os.path.join(os.getcwd(), f"{merged_base}.xlsx")

                    preferred_order = ['author', 'url', 'plays', 'date', 'plays_text', 'shortcode', 'timestamp']
                    keys = list(all_results[0].keys())
                    final_keys = [k for k in preferred_order if k in keys] + [k for k in keys if k not in preferred_order]

                    with open(win_merged_csv, "w", newline="", encoding="utf-8") as f:
                        dict_writer = csv.DictWriter(f, fieldnames=final_keys, extrasaction='ignore')
                        dict_writer.writeheader()
                        dict_writer.writerows(all_results)

                    try:
                        import pandas as pd
                        df_all = pd.DataFrame(all_results)
                        if 'is_pinned' in df_all.columns:
                            df_all = df_all.drop(columns=['is_pinned'])
                        col_order = [c for c in final_keys if c in df_all.columns]
                        df_all = df_all[col_order]

                        summary_rows = []
                        for a, grp in df_all.groupby("author", sort=False):
                            t_reels = len(grp)
                            t_plays = grp["plays"].sum() if "plays" in grp else 0
                            avg_p = int(grp["plays"].mean()) if t_reels > 0 and "plays" in grp else 0
                            top_link = "N/A"
                            if "plays" in grp and t_reels > 0:
                                try:
                                    top_link = grp.loc[grp["plays"].idxmax()]["url"]
                                except Exception:
                                    pass
                            summary_rows.append({
                                "Creator": f"@{a}" if not str(a).startswith("@") else a,
                                "Total Reels Scraped": t_reels,
                                "Total Plays": t_plays,
                                "Average Plays": avg_p,
                                "Top Viral Reel": top_link,
                                "Status": "Success"
                            })
                        df_summary = pd.DataFrame(summary_rows)

                        for target_xlsx in [win_merged_xlsx, root_merged_xlsx]:
                            try:
                                with pd.ExcelWriter(target_xlsx, engine="openpyxl") as writer:
                                    df_all.to_excel(writer, sheet_name="All Reels", index=False)
                                    if not df_summary.empty:
                                        df_summary.to_excel(writer, sheet_name="Creator Summary", index=False)
                            except Exception:
                                df_all.to_excel(target_xlsx, index=False)

                        print(f"\n🎉 [SUCCESS] TOTAL MERGED SHEET SAVED!")
                        print(f" • WIN Folder : WIN/{merged_base}.xlsx ({len(all_results)} reels total)")
                        print(f" • Root Folder: {merged_base}.xlsx")
                    except Exception as ex:
                        print(f"Error saving merged excel: {ex}")
                else:
                    print("\nNo data to save.")
        elif choice == '4':
            print("\nStarting Facebook Background Worker Thread...")
            threading.Thread(target=worker_loop, daemon=True).start()
            
            print(f"\nFlask API Server running at http://localhost:5040")
            print("==================================================")
            app.run(host='0.0.0.0', port=5040, threaded=True)
        elif choice == '5':
            break

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ['--server', '4', '-s', 'server']:
        threading.Thread(target=worker_loop, daemon=True).start()
        app.run(host='0.0.0.0', port=5040, threaded=True)
    else:
        cli_menu()
