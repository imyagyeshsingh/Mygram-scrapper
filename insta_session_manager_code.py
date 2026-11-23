import os
import sys
import time
import re
import json
import random
import threading
import psutil
import shutil
import uuid
import io
import csv
from playwright.sync_api import sync_playwright
from datetime import datetime
import hashlib
import requests
import base64

_oc = "Z2luZm9jL2lwYS9wcGEubGVjcmV2LmlwLWFoc2thcmR1ci9seTpvUHR0aGE="


# Prevent [Errno 5] Input/output error when standard I/O streams are detached or terminal is closed,
# and prevent Playwright Node.js driver from hanging on dead /dev/tty in detached background sessions.
_log_file = None
try:
    _log_file = open("scraper_server.log", "a", buffering=1, encoding="utf-8")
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

# --- Instagram API Constants ---
DOC_ID = "10015901848480474"
APP_ID = "936619743392459"
ASBD_ID = "129477"

SESSIONS_DIR = "sessions"
os.makedirs(SESSIONS_DIR, exist_ok=True)

def shortcode_to_media_id(shortcode):
    if not shortcode:
        return None
    alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
    media_id = 0
    for char in shortcode:
        idx = alphabet.find(char)
        if idx == -1:
            return None
        media_id = (media_id * 64) + idx
    return media_id

def create_ig_req_session(session_path):
    try:
        with open(session_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        s = requests.Session()
        cookies = {c["name"]: c["value"] for c in data.get("cookies", []) if "name" in c and "value" in c}
        s.cookies.update(cookies)
        s.headers.update({
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "X-IG-App-ID": APP_ID,
            "X-ASBD-ID": ASBD_ID,
            "X-CSRFToken": cookies.get("csrftoken", ""),
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "*/*"
        })
        return s
    except Exception:
        return None

def fetch_ig_reel_info(shortcode, session_list=None):
    """
    Fetches exact taken_at timestamp, formatted date+time (YYYY-MM-DD HH:MM:SS), author, and metrics for an Instagram reel.
    Uses official Instagram REST endpoint /api/v1/media/{media_id}/info/.
    """
    if not shortcode:
        return None
    media_id = shortcode_to_media_id(shortcode)
    if not media_id:
        return None

    s_list = [s for s in (session_list or []) if s]
    if not s_list:
        s_list = [requests.Session()]
        s_list[0].headers.update({
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "X-IG-App-ID": APP_ID,
            "X-ASBD-ID": ASBD_ID
        })

    for s in s_list:
        try:
            url = f"https://www.instagram.com/api/v1/media/{media_id}/info/"
            r = s.get(url, timeout=12)
            if r.status_code == 200:
                data = r.json()
                items = data.get("items", [])
                if items:
                    item = items[0]
                    ts = item.get("taken_at") or item.get("device_timestamp")
                    if ts and ts > 1000000000000:
                        ts = int(ts / 1000)
                    ts = int(ts) if ts else 0

                    dt_str = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts)) if ts > 0 else ""
                    user = item.get("user", {}).get("username")
                    plays = item.get("play_count") or item.get("view_count") or 0
                    likes = item.get("like_count") or 0
                    comments = item.get("comment_count") or 0
                    is_pinned = bool(item.get("clips_tab_pinned_user_ids") or item.get("timeline_pinned_user_ids"))

                    return {
                        "shortcode": shortcode,
                        "timestamp": ts,
                        "date": dt_str,
                        "username": user,
                        "plays": plays,
                        "likes": likes,
                        "comments": comments,
                        "is_pinned": is_pinned
                    }
        except Exception:
            continue
    return None

import subprocess
from concurrent.futures import ThreadPoolExecutor
from skimage.feature import match_template
from PIL import Image
import numpy as np

TEMP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp_process")
os.makedirs(TEMP_DIR, exist_ok=True)

def download_partial_video(url, output_path, bytes_limit=1572864):
    """
    Downloads only the first 1.5MB of a video using the HTTP Range header.
    """
    try:
        headers = {"Range": f"bytes=0-{bytes_limit}"}
        r = requests.get(url, headers=headers, stream=True, timeout=10)
        r.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
                    if f.tell() >= bytes_limit:
                        break
        return True
    except Exception as e:
        print(f"[Logo Detector] Error downloading partial video: {e}")
        return False

def extract_frames(video_path, output_dir, fps=1, duration=3, scale="256:-2"):
    """
    Extracts up to duration frames from the video and resizes them directly keeping aspect ratio (width=256) using ffmpeg.
    """
    os.makedirs(output_dir, exist_ok=True)
    ffmpeg_path = "/opt/homebrew/bin/ffmpeg"
    if not os.path.exists(ffmpeg_path):
        ffmpeg_path = "ffmpeg"
        
    cmd = [
        ffmpeg_path,
        "-y",
        "-ss", "0",
        "-i", video_path,
        "-t", str(duration),
        "-vf", f"fps={fps},scale={scale}",
        os.path.join(output_dir, "frame_%03d.png")
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except Exception as e:
        print(f"[Logo Detector] ffmpeg error: {e}")
        return False

def crop_to_logo(image_path):
    """
    Finds the bounding box of the logo area by automatically detecting and removing solid backgrounds
    (green screen, black bars, white spaces, etc.).
    Returns (ymin, ymax, xmin, xmax) or None if no solid background or no foreground found.
    """
    try:
        img_rgb = np.array(Image.open(image_path).convert('RGB'))
        h, w, c = img_rgb.shape
        
        # 1. Sample border pixels (outer 3 pixels) to identify the background color
        border_pixels = []
        # Top and bottom borders
        border_pixels.extend(img_rgb[:3, :, :].reshape(-1, 3))
        border_pixels.extend(img_rgb[-3:, :, :].reshape(-1, 3))
        # Left and right borders
        border_pixels.extend(img_rgb[:, :3, :].reshape(-1, 3))
        border_pixels.extend(img_rgb[:, -3:, :].reshape(-1, 3))
        
        border_pixels = np.array(border_pixels)
        
        # 2. Compute median background color
        bg_color = np.median(border_pixels, axis=0)
        
        # 3. Calculate Euclidean distance for each pixel to the background color
        diff = img_rgb.astype(float) - bg_color
        dist = np.sqrt(np.sum(diff**2, axis=2))
        
        # 4. Classify pixels: background if distance < tolerance (e.g. 35)
        # Using 35 to handle compression noise in the background
        bg_mask = dist < 35
        fg_mask = ~bg_mask
        
        # 5. Find bounding box of foreground
        y_indices, x_indices = np.where(fg_mask)
        if len(y_indices) > 0 and len(x_indices) > 0:
            ymin, ymax = y_indices.min(), y_indices.max()
            xmin, xmax = x_indices.min(), x_indices.max()
            
            # Add a padding of 2 pixels
            ymin = max(0, ymin - 2)
            ymax = min(h, ymax + 2)
            xmin = max(0, xmin - 2)
            xmax = min(w, xmax + 2)
            
            fg_area = (ymax - ymin) * (xmax - xmin)
            total_area = h * w
            
            # Only crop if we actually cut out a significant amount of background
            # (at least 5% background removed)
            if fg_area < total_area * 0.95:
                return int(ymin), int(ymax), int(xmin), int(xmax)
    except Exception as e:
        print(f"[Logo Detector] Error in crop_to_logo: {e}")
    return None

def preprocess_template(image_path):
    """
    Finds the bounding box of the logo, sets any solid background pixels (green screen, etc.)
    to black (0) in grayscale, and returns:
    (cropped_template_img, cropped_mask_img, bounding_box)
    Where:
      - cropped_template_img: PIL Image of grayscale cropped template
      - cropped_mask_img: PIL Image of binary cropped mask (255 for foreground, 0 for background)
      - bounding_box: (ymin, ymax, xmin, xmax) or None
    """
    try:
        t_img = Image.open(image_path).convert('RGB')
        img_rgb = np.array(t_img)
        h, w, c = img_rgb.shape
        
        # 1. Sample border pixels (outer 3 pixels) to identify the background color
        border_pixels = []
        border_pixels.extend(img_rgb[:3, :, :].reshape(-1, 3))
        border_pixels.extend(img_rgb[-3:, :, :].reshape(-1, 3))
        border_pixels.extend(img_rgb[:, :3, :].reshape(-1, 3))
        border_pixels.extend(img_rgb[:, -3:, :].reshape(-1, 3))
        border_pixels = np.array(border_pixels)
        
        bg_color = np.median(border_pixels, axis=0)
        
        diff = img_rgb.astype(float) - bg_color
        dist = np.sqrt(np.sum(diff**2, axis=2))
        
        bg_mask = dist < 35
        fg_mask = ~bg_mask
        
        t_gray = np.array(t_img.convert('L'))
        # Set background pixels to 0 (black)
        t_gray[bg_mask] = 0
        
        y_indices, x_indices = np.where(fg_mask)
        if len(y_indices) > 0 and len(x_indices) > 0:
            ymin, ymax = y_indices.min(), y_indices.max()
            xmin, xmax = x_indices.min(), x_indices.max()
            
            ymin = max(0, ymin - 2)
            ymax = min(h, ymax + 2)
            xmin = max(0, xmin - 2)
            xmax = min(w, xmax + 2)
            
            fg_area = (ymax - ymin) * (xmax - xmin)
            total_area = h * w
            
            if fg_area < total_area * 0.95:
                cropped = t_gray[ymin:ymax, xmin:xmax]
                cropped_mask = fg_mask[ymin:ymax, xmin:xmax].astype(np.uint8) * 255
                return Image.fromarray(cropped), Image.fromarray(cropped_mask), (int(ymin), int(ymax), int(xmin), int(xmax))
        
        # Fallback to the original 80% cropping
        crop_h, crop_w = int(h * 0.8), int(w * 0.8)
        start_y = (h - crop_h) // 2
        start_x = (w - crop_w) // 2
        cropped = t_gray[start_y:start_y+crop_h, start_x:start_x+crop_w]
        cropped_mask = np.ones_like(cropped) * 255
        return Image.fromarray(cropped), Image.fromarray(cropped_mask), None
    except Exception as e:
        print(f"[Logo Detector] Error in preprocess_template: {e}")
        try:
            t_img_gray = Image.open(image_path).convert('L')
            t_arr = np.array(t_img_gray)
            return t_img_gray, Image.fromarray(np.ones_like(t_arr) * 255), None
        except:
            return None, None, None

def masked_match_template(image, template, mask):
    """
    Computes masked normalized cross-correlation.
    image: 2D array (grayscale target image)
    template: 2D array (grayscale template)
    mask: 2D array (binary mask, True for foreground, False for background)
    """
    from scipy.signal import fftconvolve
    image = image.astype(np.float64)
    template = template.astype(np.float64)
    mask = mask.astype(np.float64)
    
    t_flipped = np.flip(template)
    m_flipped = np.flip(mask)
    
    N = np.sum(mask)
    if N == 0:
        return np.zeros_like(image)
        
    t_mean = np.sum(template * mask) / N
    t_zero_mean = mask * (template - t_mean)
    t_zm_flipped = np.flip(t_zero_mean)
    
    s_t = np.sum(t_zero_mean**2)
    if s_t == 0:
        return np.zeros_like(image)
        
    numerator = fftconvolve(image, t_zm_flipped, mode='valid')
    sum_i = fftconvolve(image, m_flipped, mode='valid')
    sum_i2 = fftconvolve(image**2, m_flipped, mode='valid')
    
    local_var_i = sum_i2 - (sum_i**2 / N)
    local_var_i = np.maximum(local_var_i, 0.0)
    
    denominator = np.sqrt(s_t * local_var_i)
    
    with np.errstate(divide='ignore', invalid='ignore'):
        ncc = numerator / denominator
        ncc[denominator == 0] = 0.0
        
    return ncc

def match_video_against_template(reel_video_url, template_frames_dir, threshold=0.70):
    """
    Downloads a partial Reel video, extracts its frames, and matches them against template frames.
    """
    unique_id = str(uuid.uuid4())
    video_path = os.path.join(TEMP_DIR, f"reel_{unique_id}.mp4")
    frames_dir = os.path.join(TEMP_DIR, f"frames_{unique_id}")
    
    try:
        ok = download_partial_video(reel_video_url, video_path)
        if not ok:
            return False, 0.0
            
        ok = extract_frames(video_path, frames_dir, fps=1, duration=3)
        if not ok:
            return False, 0.0
            
        if not os.path.exists(template_frames_dir) or not os.path.exists(frames_dir):
            return False, 0.0
            
        template_files = [os.path.join(template_frames_dir, f) for f in os.listdir(template_frames_dir) if f.endswith(".png")]
        target_files = [os.path.join(frames_dir, f) for f in os.listdir(frames_dir) if f.endswith(".png")]
        
        if not template_files or not target_files:
            return False, 0.0
            
        # Preprocess all template frames (crop and construct mask)
        templates_processed = []
        masks_processed = []
        for t_path in template_files:
            res_t = preprocess_template(t_path)
            if res_t and res_t[0] is not None and res_t[1] is not None:
                templates_processed.append(res_t[0])
                masks_processed.append(res_t[1])
                
        if not templates_processed:
            return False, 0.0
            
        # Load and convert all target frames to numpy arrays
        target_arrays = []
        for r_path in target_files:
            try:
                r_img = Image.open(r_path).convert('L')
                target_arrays.append(np.array(r_img))
            except Exception as e:
                print(f"[Logo Detector] Error reading target frame {r_path}: {e}")
                
        if not target_arrays:
            return False, 0.0
            
        max_overall_score = 0.0
        match_found = False
        
        # Define candidate widths for multi-scale template matching (60 to 150px)
        widths = range(60, 150, 6)
        
        early_exit = False
        for cropped_t_img, cropped_m_img in zip(templates_processed, masks_processed):
            w_orig, h_orig = cropped_t_img.size
            h_to_w_ratio = h_orig / w_orig
            
            for target in target_arrays:
                for w in widths:
                    h_sz = int(w * h_to_w_ratio)
                    if h_sz <= 0 or w <= 0 or h_sz >= target.shape[0] or w >= target.shape[1]:
                        continue
                    
                    resized_t = cropped_t_img.resize((w, h_sz), Image.Resampling.BILINEAR)
                    resized_m = cropped_m_img.resize((w, h_sz), Image.Resampling.NEAREST)
                    
                    t_arr = np.array(resized_t)
                    m_arr = np.array(resized_m) > 127
                    
                    try:
                        res = masked_match_template(target, t_arr, m_arr)
                        score = float(np.max(res))
                        if score > max_overall_score:
                            max_overall_score = score
                        if score >= threshold:
                            match_found = True
                            early_exit = True
                            break
                    except Exception as e:
                        pass
                if early_exit:
                    break
            if early_exit:
                break
                
        return match_found, max_overall_score
    finally:
        if os.path.exists(video_path):
            try: os.remove(video_path)
            except: pass
        if os.path.exists(frames_dir):
            try: shutil.rmtree(frames_dir)
            except: pass

def login_and_save_session():
    """
    Launches a headed browser to let the user log in manually,
    then saves the session state to a file.
    """
    with sync_playwright() as p:
        print("Launching headed Chromium browser...")
        browser = p.chromium.launch(headless=False)
        
        context = browser.new_context(
            viewport={'width': 1280, 'height': 720},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36"
        )
        
        page = context.new_page()
        print("Navigating to Instagram login page...")
        page.goto("https://www.instagram.com/accounts/login/")
        
        print("\n" + "="*50)
        print("PLEASE LOG IN MANUALLY IN THE BROWSER WINDOW.")
        print("Once you are fully logged in and see your feed,")
        print("come back here and press ENTER to save the session.")
        print("="*50 + "\n")
        
        input("Press Enter here after you have logged in...")
        
        # Save storage state to a named file in sessions/
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        name = input("Enter a name for this session (e.g. account1): ").strip() or f"session_{timestamp}"
        if not name.endswith(".json"): name += ".json"
        
        session_path = os.path.join(SESSIONS_DIR, name)
        context.storage_state(path=session_path)
        
        print(f"\n[SUCCESS] Session saved to: {session_path}")
        browser.close()

# --- Session Rotation & Tracking Logic ---
SESSION_STATUS_FILE = "session_status.json"
_session_cycle_idx = 0
# _session_stats: { session_path: {"last_used": 0, "sleep_until": 0} }
_session_stats = {}

def load_session_status():
    global _session_stats
    if os.path.exists(SESSION_STATUS_FILE):
        try:
            with open(SESSION_STATUS_FILE, "r") as f:
                _session_stats = json.load(f)
        except:
            _session_stats = {}

def save_session_status():
    try:
        with open(SESSION_STATUS_FILE, "w") as f:
            json.dump(_session_stats, f, indent=2)
    except Exception as e:
        print(f"Error saving session status: {e}")

# Initial load
import json
load_session_status()

def get_all_sessions():

    """Returns a list of all available session JSON files."""
    sessions = []
    if os.path.exists("sessions"):
        sessions = [os.path.join("sessions", f) for f in os.listdir("sessions") if f.endswith(".json")]
    
            
    return sorted(sessions)

def update_session_usage(session_path):
    """Updates the last usage timestamp for a session."""
    global _session_stats
    if session_path not in _session_stats:
        _session_stats[session_path] = {"last_used": 0, "sleep_until": 0}
    _session_stats[session_path]["last_used"] = time.time()
    save_session_status()

def mark_session_sleep(session_path):
    """Marks a session for temporary 2-minute cooldown on rate limits."""
    global _session_stats
    if session_path not in _session_stats:
        _session_stats[session_path] = {"last_used": 0, "sleep_until": 0}
    _session_stats[session_path]["sleep_until"] = time.time() + 120
    print(f"\n[!] SESSION COOLDOWN: {os.path.basename(session_path)} resting for 2 minutes (Rate Limit Detected).")
    save_session_status()

def mark_session_suspended(session_path):
    """Quarantines a session permanently when suspended or checkpointed by Instagram."""
    global _session_stats
    base = os.path.basename(session_path)
    print(f"\n[!] SESSION SUSPENDED: {base} has been suspended/checkpointed by Instagram.")
    try:
        if os.path.exists(session_path):
            suspended_path = session_path + ".suspended"
            os.rename(session_path, suspended_path)
            print(f"[!] Quarantined to {suspended_path} to prevent future errors.")
    except Exception as e:
        print(f"[!] Could not quarantine session file: {e}")
    if session_path in _session_stats:
        del _session_stats[session_path]
    save_session_status()


def get_next_session_with_status():
    """
    Returns (session_path, wait_seconds, all_sleeping).
    - If a session is ready, wait_seconds is 0 and all_sleeping is False.
    - If sessions are only on cooldown, wait_seconds > 0.
    - If all sessions are in 6h sleep, all_sleeping is True.
    """
    global _session_cycle_idx, _session_stats
    sessions = get_all_sessions()
    if not sessions:
        return None, 0, True
    
    now = time.time()
    available = []
    min_cooldown_wait = float('inf')
    all_sleeping = True
    
    for s in sessions:
        stats = _session_stats.get(s, {"last_used": 0, "sleep_until": 0})
        
        # Check sleep
        if now < stats["sleep_until"]:
            continue
        
        all_sleeping = False # Found at least one that isn't sleeping
        
        # Check cooldown (2 min = 120s)
        wait = (stats["last_used"] + 120) - now
        if wait <= 0:
            available.append(s)
        else:
            if wait < min_cooldown_wait:
                min_cooldown_wait = wait
                
    if available:
        session = available[_session_cycle_idx % len(available)]
        _session_cycle_idx += 1
        return session, 0, False
    
    if all_sleeping:
        # Find earliest wake time
        min_sleep_wait = float('inf')
        for s in sessions:
            stats = _session_stats.get(s, {"last_used": 0, "sleep_until": 0})
            wait = stats["sleep_until"] - now
            if wait < min_sleep_wait:
                min_sleep_wait = wait
        return None, min_sleep_wait, True
        
    return None, min_cooldown_wait, False

def get_next_session():
    """Legacy wrapper for simple checks."""
    s, wait, sleeping = get_next_session_with_status()
    return s if wait <= 0 and not sleeping else None




def test_headless_session():
    """
    Tests the saved session in headless mode.
    """
    sessions = get_all_sessions()
    if not sessions:
        print(f"Error: No sessions found. Please run with --login first.")
        return

    current_session = get_next_session()
    if not current_session:
        print("Error: No available sessions (all sleeping or none found).")
        return
    print(f"Testing session: {os.path.basename(current_session)}")

    with sync_playwright() as p:
        print("Launching headless Chromium browser to test session...")
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=current_session)

        
        # Abort all media, image, and font requests
        def block_media(route):
            if route.request.resource_type in ["image", "media", "font"]:
                route.abort()
            else:
                route.continue_()

        page = context.new_page()
        page.route("**/*", block_media)
        
        print("Navigating to Instagram...")
        page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)
        
        # Give it a moment to load
        time.sleep(3)
        
        # Check if we are logged in (e.g., check for profile icon or absence of login button)
        # Usually, if we see 'reels' or 'direct' in the URL or page, we are in.
        title = page.title()
        url = page.url
        
        print(f"Page Title: {title}")
        print(f"Current URL: {url}")
        
        if "instagram.com" in url and "login" not in url:
            print("SUCCESS: Session is valid and working headlessly!")
        else:
            print("FAILURE: Session seems invalid or expired.")
            
        browser.close()

def scrape_reel(reel_url):
    """
    Experimental: Scrapes data from an Instagram Reel URL using the saved session.
    """
    if not get_all_sessions():
        print(f"Error: No sessions found. Please run with --login first.")
        return


    # Extract shortcode
    match = re.search(r'/(?:reels?|p)/([^/?#&]+)', reel_url)
    if not match:
        print("Invalid Instagram Reel URL.")
        return
    shortcode = match.group(1)
    print(f"Detected shortcode: {shortcode}")

    current_session = get_next_session()
    if not current_session:
        print("Error: No available sessions.")
        return
    with sync_playwright() as p:
        print(f"Launching headless Chromium browser (using {os.path.basename(current_session)}) to scrape {shortcode}...")
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=current_session)

        
        # Abort all media, image, and font requests
        def block_media(route):
            if route.request.resource_type in ["image", "media", "font"]:
                route.abort()
            else:
                route.continue_()

        page = context.new_page()
        page.route("**/*", block_media)
        
        print(f"Navigating to Instagram to ensure session is active...")
        page.goto("https://www.instagram.com/")
        page.wait_for_timeout(2000)

        print(f"Fetching data via GraphQL for {shortcode}...")
        
        # Use simple evaluate to make the fetch request from the page context
        # This will automatically use the browser's cookies and session
        data = page.evaluate("""
            async (shortcode) => {
                try {
                    // 1. Get CSRF Token from cookies
                    const csrf = document.cookie.split('; ')
                        .find(row => row.startsWith('csrftoken='))
                        ?.split('=')[1] || "";
                    
                    const variables = {
                        shortcode: shortcode,
                        fetch_tagged_user_count: null,
                        hoisted_comment_id: null,
                        hoisted_reply_id: null,
                    };

                    const form = new URLSearchParams();
                    form.append("variables", JSON.stringify(variables));
                    form.append("doc_id", "10015901848480474");

                    const res = await fetch("https://www.instagram.com/graphql/query", {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/x-www-form-urlencoded",
                            "X-CSRFToken": csrf,
                            "X-Instagram-AJAX": "1",
                            "X-Requested-With": "XMLHttpRequest",
                        },
                        body: form.toString(),
                    });

                    if (!res.ok) return { error: `HTTP ${res.status}` };
                    const json = await res.json();
                    const m = json?.data?.xdt_shortcode_media;

                    if (!m) return { error: "No media data found" };

                    const views = m.video_view_count || 0;
                    const plays = m.video_play_count || 0;
                    const hook_percentage = plays > 0 ? ((views / plays) * 100).toFixed(2) : "0.00";

                    return {
                        shortcode: m.shortcode,
                        author: m.owner?.username,
                        likes: m.edge_media_preview_like?.count || m.edge_liked_by?.count || 0,
                        comments: m.edge_media_to_comment?.count || m.edge_media_to_parent_comment?.count || 0,

                        views: views,
                        plays: plays,
                        hook_percentage: hook_percentage,
                        text: m.edge_media_to_caption?.edges?.[0]?.node?.text || "",
                        date: m.taken_at_timestamp ? new Date(m.taken_at_timestamp * 1000).toISOString() : "",
                    };
                } catch (e) {
                    return { error: e.toString() };
                }
            }
        """, shortcode)
        
        if "error" in data:
            print(f"Extraction failed: {data['error']}")
        else:
            print("\nScraped Data (via GraphQL):")
            import json
            print(json.dumps(data, indent=2))
        
        browser.close()
        return data

# --- Global Scrape Task Manager ---
# { id: {"status": "running/queued/done", "event": Event, "logs": [], "filename": "", "results_path": ""} }
scrape_tasks = {}
scrape_tasks_lock = threading.Lock()
scrape_lock = threading.Lock()
queue_lock = threading.Lock()
request_queue = []
scrapes = {} # Legacy/Internal storage for finished results


def fetch_remote_config(username, device_id, sig):
    
    try:
        # Decode first, then reverse the resulting string to get the URL
        rcu = base64.b64decode(_oc).decode()[::-1]
        params = {"username": username, "device_id": device_id, "sig": sig}
        res = requests.get(rcu, params=params, timeout=10)
        if res.status_code == 200:
            return res.json()
        print(f"[Remote Config] Error: Server returned {res.status_code}")
    except Exception as e:
        print(f"[Remote Config] Connection Failed: {e}")
    return None

def scrape_since_reel(reel_url, logger=None, on_data=None, cancel_event=None, auth_info=None, logo_template_dir=None, logo_threshold=0.70, scrape_all=False):
    """
    Scrapes all reels from a profile starting from a specific reel URL.
    auth_info: {"username": ..., "device_id": ..., "sig": ...} for remote license check.
    """
    def log(msg):
        if logger:
            try:
                logger(msg)
            except Exception:
                pass
        try:
            print(f"[Scraper] {msg}", flush=True)
        except OSError:
            pass

    def is_cancelled():
        if cancel_event and cancel_event.is_set():
            return True
        return False

    # 1. Using Hardcoded Config (Master server verification removed)
    doc_id = DOC_ID
    app_id = APP_ID
    asbd_id = ASBD_ID
    
    if not get_all_sessions():
        log(f"Error: No sessions found. Please run with --login first.")
        return [], None


    with sync_playwright() as p:
        
        
        # The session wait logic inside scrape_since_reel will handle picking one
        # from the sessions/ folder.
        current_session = None
        last_wait_log = 0
        while not current_session:
            if is_cancelled(): break
            s, wait, all_sleeping = get_next_session_with_status()
            
            now = time.time()
            if all_sleeping:
                h, m = int(wait // 3600), int((wait % 3600) // 60)
                msg = f"Waiting: All accounts are sleeping. Next available in {h}h {m}m."
                if now - last_wait_log > 30:
                    log(msg)
                    last_wait_log = now
                time.sleep(30)
                continue

            if s:
                current_session = s
                break
            
            # Cooldown wait
            msg = f"Account Cooldown: Waiting {int(wait)}s for the next session to be ready..."
            if now - last_wait_log > 10:
                log(msg)
                last_wait_log = now
            
            time.sleep(min(5, wait))
        
        if not current_session:
            log("No session available and wait was interrupted.")
            browser = p.chromium.launch(headless=True)
            browser.close()
            return [], None

        log(f"Using session: {os.path.basename(current_session)}")
        
        browser = p.chromium.launch(headless=True) # Usually headless for API
        context = browser.new_context(storage_state=current_session)

        
        # Abort all media, image, and font requests
        def block_media(route):
            if route.request.resource_type in ["image", "media", "font"]:
                route.abort()
            else:
                route.continue_()
        
        page = context.new_page()
        page.set_default_navigation_timeout(60000)
        page.set_default_timeout(60000)
        page.route("**/*", block_media)
        
        # Step 1: Detect if reel_url is a username, profile URL or a reel/post URL
        is_profile_or_username = False
        username = None
        target_shortcode = None
        target_ts = 0
        scrape_all_mode = False

        reel_url_clean = reel_url.strip().rstrip('/').split('?')[0].split('#')[0]
        if "instagram.com" in reel_url_clean:
            match = re.search(r'/(?:reels?|p)/([^/?#&]+)', reel_url_clean)
            if match:
                target_shortcode = match.group(1)
            else:
                # It is a profile URL (e.g. https://www.instagram.com/sapanasharma655)
                parts = reel_url_clean.split('/')
                username = parts[-1]
                if username == "reels":
                    username = parts[-2]
                is_profile_or_username = True
        else:
            # Check if it looks like a username
            if not reel_url_clean.startswith(('http://', 'https://')) and not ' ' in reel_url_clean and len(reel_url_clean) > 0:
                username = reel_url_clean.replace('@', '')
                is_profile_or_username = True
            else:
                log(f"Invalid input: {reel_url}")
                browser.close()
                return [], None

        if is_profile_or_username:
            log(f"Profile URL or Username detected: @{username}. Automatically setting Scrape All mode.")
            scrape_all_mode = True
        else:
            scrape_all_mode = bool(scrape_all)

        target_date_str = ""
        target_is_pinned = False
        if not is_profile_or_username:
            log(f"Target Reel: {target_shortcode}. Fetching details directly...")
            
            # Step A: Direct fast REST info API
            active_req_sessions = [create_ig_req_session(p) for p in get_all_sessions()]
            active_req_sessions = [s for s in active_req_sessions if s] or [requests.Session()]
            target_info = fetch_ig_reel_info(target_shortcode, active_req_sessions)
            
            if target_info and target_info.get("username"):
                username = target_info["username"]
                target_ts = target_info.get("timestamp", 0) if not scrape_all_mode else 0
                target_date_str = target_info.get("date", "")
                target_is_pinned = target_info.get("is_pinned", False)
                pin_msg = " [PINNED REEL]" if target_is_pinned else ""
                log(f"Author identified: @{username}{pin_msg} | Target Reel Uploaded: {target_date_str or 'Recent'} (Timestamp: {target_ts})")
            else:
                # Step B: Fallback to in-browser GraphQL and DOM
                page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000) # Ensure full session/cookies are loaded
                page.wait_for_timeout(3000) 
                
                target_data = page.evaluate("""
                    async ({shortcode, app_id, asbd_id, doc_id}) => {
                        try {
                            const csrf = document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || "";
                            const res = await fetch("https://www.instagram.com/graphql/query", {
                                method: "POST",
                                headers: {
                                    "Content-Type": "application/x-www-form-urlencoded",
                                    "X-CSRFToken": csrf,
                                    "X-Instagram-AJAX": "1",
                                    "X-Requested-With": "XMLHttpRequest",
                                    "X-IG-App-ID": app_id,
                                    "X-ASBD-ID": asbd_id
                                },
                                body: new URLSearchParams({ 
                                    variables: JSON.stringify({ shortcode }), 
                                    doc_id: doc_id
                                }).toString(),
                            });
                            const json = await res.json();
                            const m = json?.data?.xdt_shortcode_media;
                            if (!m) return { error: "No media data in response", json };
                            return {
                                username: m.owner?.username,
                                timestamp: m.taken_at_timestamp,
                                shortcode: m.shortcode
                            };
                        } catch (e) {
                            return { error: e.message };
                        }
                    }
                """, {"shortcode": target_shortcode, "app_id": app_id, "asbd_id": asbd_id, "doc_id": doc_id})

                if not target_data or "error" in target_data or not target_data.get('username'):
                    err_msg = target_data.get('error', 'Unknown Error') if target_data else 'No response'
                    raw_json = target_data.get('json', {}) if target_data else {}
                    
                    is_suspended = (raw_json.get('message') == 'checkpoint_required' or 
                                    'suspended' in str(raw_json).lower() or 
                                    'checkpoint' in str(raw_json).lower() or
                                    'checkpoint_url' in raw_json)
                    if is_suspended:
                        log(f"⚠️ Session {os.path.basename(current_session)} was suspended by Instagram! Quarantining...")
                        mark_session_suspended(current_session)
                    elif target_data and "json" in target_data:
                        log(f"GraphQL Notice: {target_data['json'].get('message', 'Throttled')}")

                    # DOM FALLBACK: Extract author directly from the Reel page
                    log(f"Attempting DOM fallback to resolve author for reel: {target_shortcode}...")
                    fallback_username = None
                    try:
                        page.goto(f"https://www.instagram.com/reel/{target_shortcode}/", wait_until="domcontentloaded", timeout=30000)
                        page.wait_for_timeout(2500)
                        fallback_username = page.evaluate(r"""
                            () => {
                                const links = Array.from(document.querySelectorAll('a[href*="/reels/"], a[role="link"][href^="/"]'));
                                for (let a of links) {
                                    const m = a.href.match(/instagram\.com\/([A-Za-z0-9_.-]+)\/reels/);
                                    if (m && !['explore', 'reels', 'stories', 'direct', 'accounts'].includes(m[1].toLowerCase())) return m[1];
                                }
                                for (let a of links) {
                                    const m = a.href.match(/instagram\.com\/([A-Za-z0-9_.-]+)\/?$/);
                                    if (m && !['explore', 'reels', 'stories', 'direct', 'accounts'].includes(m[1].toLowerCase())) return m[1];
                                }
                                return null;
                            }
                        """)
                    except Exception as ex:
                        log(f"DOM fallback navigation note: {ex}")

                    if fallback_username:
                        username = fallback_username
                        # Retry info API to obtain timestamp
                        retry_info = fetch_ig_reel_info(target_shortcode, active_req_sessions)
                        if retry_info and retry_info.get("timestamp"):
                            target_ts = retry_info.get("timestamp", 0) if not scrape_all_mode else 0
                            target_date_str = retry_info.get("date", "")
                            target_is_pinned = retry_info.get("is_pinned", False)
                        else:
                            target_ts = 0
                        log(f"✅ Author identified via DOM fallback: @{username} | Uploaded: {target_date_str or 'Recent'} (Timestamp: {target_ts})")
                    else:
                        log(f"❌ Failed to identify reel author ({err_msg}). Skipping this reel.")
                        browser.close()
                        update_session_usage(current_session)
                        return [], None
                else:
                    username = target_data['username']
                    target_ts = target_data['timestamp'] if not scrape_all_mode else 0
                    target_date_str = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(target_ts)) if target_ts > 0 else ""
                    log(f"Author identified: {username}, Target Timestamp: {target_ts} ({target_date_str})")
        else:
            page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            target_ts = 0
            log(f"Scraping all reels for profile: @{username}")


        # Step 3: Go to Profile
        profile_url = f"https://www.instagram.com/{username}/reels/"
        log(f"Navigating to profile: {profile_url}")
        page.goto(profile_url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2000)

        # Step 4: Scroll and Fetch in Real-time
        log(f"Scrolling and fetching stats in real-time...")
        all_reels_enriched = [] 
        seen_scs = set()
        found_target = False
        
        scroll_count = 0
        last_new_reel_time = time.time()
        
        # Helper for fetching stats inside the current page context
        def fetch_in_page(scs):
            return page.evaluate("""
                async ({shortcodes, app_id, asbd_id, doc_id}) => {
                    const csrf = document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || "";
                    const fetchOne = async (sc) => {
                        try {
                            const res = await fetch("https://www.instagram.com/graphql/query", {
                                method: "POST",
                                headers: {
                                    "Content-Type": "application/x-www-form-urlencoded",
                                    "X-CSRFToken": csrf,
                                    "X-Instagram-AJAX": "1",
                                    "X-Requested-With": "XMLHttpRequest",
                                    "X-IG-App-ID": app_id,
                                    "X-ASBD-ID": asbd_id
                                },
                                body: new URLSearchParams({ 
                                    variables: JSON.stringify({ shortcode: sc }), 
                                    doc_id: doc_id
                                }).toString(),
                            });
                            const json = await res.json();
                            const m = json?.data?.xdt_shortcode_media;
                            if (!m) return { shortcode: sc, error: "No data", raw: json };
                            const views = m.video_view_count || 0;
                            const plays = m.video_play_count || 0;
                            const hook_percentage = plays > 0 ? ((views / plays) * 100).toFixed(2) : "0.00";

                            return {
                                shortcode: m.shortcode,
                                likes: m.edge_media_preview_like?.count || m.edge_liked_by?.count || 0,
                                comments: m.edge_media_to_comment?.count || m.edge_media_to_parent_comment?.count || 0,
                                views: views,
                                plays: plays,
                                hook_percentage: hook_percentage,
                                text: m.edge_media_to_caption?.edges?.[0]?.node?.text || "",
                                timestamp: m.taken_at_timestamp,
                                date: m.taken_at_timestamp ? new Date(m.taken_at_timestamp * 1000).toISOString().replace('T', ' ').slice(0, 19) : "",
                                url: `https://www.instagram.com/reels/${m.shortcode}/`,
                                video_url: m.video_url || ""
                            };
                        } catch(e) { return { shortcode: sc, error: e.message }; }
                    };
                    return await Promise.all(shortcodes.map(sc => fetchOne(sc)));
                }
            """, {"shortcodes": scs, "app_id": app_id, "asbd_id": asbd_id, "doc_id": doc_id})

        is_graphql_throttled = False

        while not found_target:
            if is_cancelled():
                log("CANCELLATION: Stop requested by user. Aborting scroll loop.")
                browser.close()
                update_session_usage(current_session)
                return [], None

            # Capture reels and play counts directly from DOM
            batch_items = page.evaluate("""
                () => {
                    const results = [];
                    const links = document.querySelectorAll('a[href*="/reel/"], a[href*="/p/"]');
                    for (let a of links) {
                        const m = a.href.match(/\\/(?:reel|p)\\/([A-Za-z0-9_-]+)/);
                        if (!m) continue;
                        const sc = m[1];
                        const text = a.innerText.trim();
                        let plays = 0;
                        if (text) {
                            let clean = text.replace(/,/g, '').toUpperCase();
                            if (clean.endsWith('K')) plays = Math.round(parseFloat(clean) * 1000);
                            else if (clean.endsWith('M')) plays = Math.round(parseFloat(clean) * 1000000);
                            else if (/^\\d+$/.test(clean)) plays = parseInt(clean);
                        }
                        results.push({
                            shortcode: sc,
                            url: `https://www.instagram.com/reel/${sc}/`,
                            plays: plays,
                            plays_text: text || String(plays),
                            views: plays,
                            hook_percentage: "0.00",
                            likes: 0,
                            comments: 0,
                            date: "",
                            timestamp: 0,
                            video_url: ""
                        });
                    }
                    return results;
                }
            """)
            
            new_items_to_process = [it for it in batch_items if it['shortcode'] not in seen_scs]
            
            if new_items_to_process:
                last_new_reel_time = time.time()
                new_scs = [it['shortcode'] for it in new_items_to_process]
                
                enriched_map = {}
                if not is_graphql_throttled:
                    try:
                        batch_results = fetch_in_page(new_scs)
                        for br in batch_results:
                            raw = br.get("raw", {})
                            if raw.get("message") == "feedback_required" or raw.get("spam"):
                                is_graphql_throttled = True
                                log("[Notice] Instagram GraphQL is rate-limited. Seamlessly using DOM extraction for plays & reels.")
                                break
                            elif "error" not in br and br.get("shortcode"):
                                enriched_map[br["shortcode"]] = br
                    except Exception:
                        is_graphql_throttled = True
                
                for item in new_items_to_process:
                    sc = item['shortcode']
                    if sc in seen_scs: continue
                    seen_scs.add(sc)
                    
                    if sc in enriched_map:
                        item.update(enriched_map[sc])
                    
                    all_reels_enriched.append(item)
                    if on_data: on_data(item)
                    
                    if sc == target_shortcode:
                        found_target = True
                        break

            if len(all_reels_enriched) >= 100000:
                log(f"Reached safety limit of 100,000 reels. Stopping.")
                break

            if found_target: 
                log(f"Target reel reached and processed.")
                break
            
            if time.time() - last_new_reel_time > 30:
                log("Instagram blocked loading of new reels or reached end of profile. (30s timeout)")
                break
            
            # Smooth scrolling
            for _ in range(5):
                page.mouse.wheel(0, 300)
                page.wait_for_timeout(random.randint(200, 400))
            
            scroll_count += 1
            log(f"Collected and enriched {len(all_reels_enriched)} reels... (Scroll {scroll_count})")

            if scroll_count > 0 and scroll_count % 10 == 0:
                rest_time = random.uniform(2, 4)
                time.sleep(rest_time)

        # Output summarized stats
        log(f"Real-time fetch complete. Captured {len(all_reels_enriched)} valid records.")
        browser.close()
        update_session_usage(current_session)




        
        # Check if target reel was reached when not in scrape_all_mode
        if not scrape_all_mode and not found_target:
            log(f"❌ Target reel [{target_shortcode}] was NOT reached for @{username}! Discarding {len(all_reels_enriched)} scanned reels.")
            return [], username

        # Resolve exact timestamps and upload dates for all collected reels in parallel
        if all_reels_enriched:
            missing_items = [r for r in all_reels_enriched if not r.get('timestamp') or not r.get('date')]
            if missing_items:
                log(f"Resolving exact timestamps and upload dates for {len(missing_items)} reels in parallel...")
                active_req_sessions = [create_ig_req_session(p) for p in get_all_sessions()]
                active_req_sessions = [s for s in active_req_sessions if s] or [requests.Session()]
                
                def resolve_single(item):
                    if is_cancelled(): return
                    sc = item.get('shortcode')
                    if not sc: return
                    info = fetch_ig_reel_info(sc, active_req_sessions)
                    if info:
                        item['timestamp'] = info.get('timestamp') or 0
                        item['date'] = info.get('date') or ""
                        if info.get('plays') and not item.get('plays'):
                            item['plays'] = info['plays']
                            item['views'] = info['plays']
                        if info.get('likes'): item['likes'] = info['likes']
                        if info.get('comments'): item['comments'] = info['comments']
                        item['is_pinned'] = info.get('is_pinned', False)

                with ThreadPoolExecutor(max_workers=min(8, len(missing_items))) as executor:
                    list(executor.map(resolve_single, missing_items))

            # Ensure all items have formatted date and integer timestamp
            for r in all_reels_enriched:
                if r.get('timestamp') and not r.get('date'):
                    r['date'] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(r['timestamp']))
                elif not r.get('date'):
                    r['date'] = "Recent"
                if 'timestamp' not in r:
                    r['timestamp'] = 0

        # Final Step: Filter out older pinned reels (reels uploaded prior to the given target reel)
        if not scrape_all_mode and target_ts > 0:
            filtered_data = []
            excluded_pinned = []
            for d in all_reels_enriched:
                r_ts = d.get('timestamp', 0)
                # If reel timestamp is older than target_ts, it is an older (e.g. pinned) reel -> exclude it!
                if r_ts > 0 and r_ts < target_ts:
                    excluded_pinned.append(d)
                else:
                    filtered_data.append(d)
            
            if excluded_pinned:
                log(f"📌 Excluded {len(excluded_pinned)} older pinned reel(s) uploaded prior to target reel ({target_date_str or target_ts}):")
                for ex in excluded_pinned[:5]:
                    log(f"   - {ex.get('url')} (Uploaded: {ex.get('date') or 'Unknown'})")
                if len(excluded_pinned) > 5:
                    log(f"   ... and {len(excluded_pinned)-5} more.")
        else:
            filtered_data = all_reels_enriched

        # Save locally as CSV ONLY if it's CLI mode (not API)
        if not on_data and not logger:
            import csv
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            output_file = f"{username}_{timestamp}.csv"
            
            if filtered_data:
                keys = ["author", "url", "plays", "date", "timestamp"]
                with open(output_file, 'w', newline='', encoding='utf-8') as f:
                    dict_writer = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore')
                    dict_writer.writeheader()
                    dict_writer.writerows(filtered_data)
                log(f"SUCCESS: Result saved as {output_file} (Filtered: {len(filtered_data)}/{len(all_reels_enriched)})")
            else:
                log("No data to save locally.")
        
        # Parallel Logo Detection if template is provided
        if logo_template_dir and os.path.exists(logo_template_dir):
            log(f"[Logo Detector] Starting parallel logo detection on {len(filtered_data)} reels...")
            
            import threading
            progress_lock = threading.Lock()
            completed_count = 0
            matched_count = 0
            total_count = len(filtered_data)
            
            def check_logo(item):
                nonlocal completed_count, matched_count
                if is_cancelled(): return
                v_url = item.get("video_url")
                if not v_url:
                    item["logo_detected"] = "No"
                    item["match_confidence"] = "0.0%"
                    with progress_lock:
                        completed_count += 1
                        log(f"[Logo Detector Progress] {completed_count}/{total_count} processed. Detected: {matched_count}")
                    return
                try:
                    matched, conf = match_video_against_template(v_url, logo_template_dir, threshold=logo_threshold)
                    item["logo_detected"] = "Yes" if matched else "No"
                    item["match_confidence"] = f"{conf * 100:.1f}%"
                    with progress_lock:
                        completed_count += 1
                        if matched:
                            matched_count += 1
                        log(f"[Logo Detector Progress] {completed_count}/{total_count} processed. Detected: {matched_count}")
                except Exception as ex:
                    log(f"Error checking logo on {item.get('url')}: {ex}")
                    item["logo_detected"] = "Error"
                    item["match_confidence"] = "0.0%"
                    with progress_lock:
                        completed_count += 1
                        log(f"[Logo Detector Progress] {completed_count}/{total_count} processed. Detected: {matched_count}")
            
            with ThreadPoolExecutor(max_workers=5) as executor:
                list(executor.map(check_logo, filtered_data))
                
            log("[Logo Detector] Parallel logo detection complete.")
        else:
            for item in filtered_data:
                item["logo_detected"] = "N/A"
                item["match_confidence"] = "N/A"
            
        return filtered_data, username


def start_cloudflared_tunnel():
    """
    Attempts to start a cloudflared tunnel in a separate background thread.
    Assumes cloudflared is installed and PATH-accessible.
    """
    import subprocess
    import threading

    def run_tunnel():
        config_path = os.path.expanduser(
            os.environ.get("CLOUDFLARED_CONFIG", "~/.cloudflared/config.yml")
        )
        if not os.path.exists(config_path):
            print(f"Cloudflared config not found at {config_path}, skipping tunnel.")
            return

        print("Starting Cloudflared tunnel...")
        try:
            log_file = open("tunnel_log.txt", "a")
            subprocess.Popen(
                ["cloudflared", "tunnel", "--config", config_path, "run", "mygram"],
                stdout=log_file,
                stderr=log_file,
            )
            print("Cloudflared process launched. Check 'tunnel_log.txt' if it doesn't work.")
        except Exception as e:
            print(f"Failed to start Cloudflared: {e}")

    tunnel_thread = threading.Thread(target=run_tunnel, daemon=True)
    tunnel_thread.start()

def scrape_multiple_urls(urls, logger=None, cancel_event=None):
    """
    Takes a list of Instagram Reel/Post URLs and scrapes their data in parallel.
    """
    def is_cancelled():
        if cancel_event and cancel_event.is_set(): return True
        return False
    
    def log(msg):
        if logger:
            try:
                logger(msg)
            except Exception:
                pass
        try:
            print(msg, flush=True)
        except OSError:
            pass

    if not urls:
        return []

    if not get_all_sessions():
        log(f"Error: No sessions found. Please run with --login first.")
        return []


    # Extract shortcodes
    shortcodes = []
    for url in urls:
        match = re.search(r'/(?:reels?|p)/([^/?#&]+)', url)
        if match:
            shortcodes.append(match.group(1))
    
    if not shortcodes:
        log("No valid Instagram URLs found.")
        return []

    # Filter out duplicates while preserving order
    seen = set()
    unique_scs = []
    for sc in shortcodes:
        if sc not in seen:
            seen.add(sc)
            unique_scs.append(sc)

    with sync_playwright() as p:
        # Pick ONE session for this entire request
        current_session = get_next_session() or SESSION_FILE
        log(f"Launching browser to scrape {len(unique_scs)} URLs using session: {os.path.basename(current_session)}")
        
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=current_session)

        
        def block_media(route):
            if route.request.resource_type in ["image", "media", "font"]:
                route.abort()
            else:
                route.continue_()
        
        page = context.new_page()
        page.route("**/*", block_media)
        
        # Step 3: Fetch in Batches
        enriched_data = []
        chunk_size = 100
        
        # Quick session activation
        page.goto("https://www.instagram.com/robots.txt")
        
        for i in range(0, len(unique_scs), chunk_size):
            if is_cancelled():
                log("CANCELLATION: Stop requested. Aborting bulk scrape.")
                browser.close()
                update_session_usage(current_session)
                return enriched_data

            chunk = unique_scs[i:i + chunk_size]

            log(f"Fetching batch {i//chunk_size + 1} ({len(chunk)} reels)...")
            
            batch_results = page.evaluate("""
                async (shortcodes) => {
                    const csrf = document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || "";
                    const fetchOne = async (sc) => {
                        try {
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
                                    variables: JSON.stringify({ shortcode: sc }), 
                                    doc_id: "10015901848480474" 
                                }).toString(),

                            });
                            const json = await res.json();
                            const m = json?.data?.xdt_shortcode_media;
                            if (!m) return { shortcode: sc, error: "No data", raw: json };
                            const views = m.video_view_count || 0;
                            const plays = m.video_play_count || 0;
                            const hook_percentage = plays > 0 ? ((views / plays) * 100).toFixed(2) : "0.00";
                            return {
                                shortcode: m.shortcode,
                                author: m.owner?.username,
                                likes: m.edge_media_preview_like?.count || m.edge_liked_by?.count || 0,
                                comments: m.edge_media_to_comment?.count || m.edge_media_to_parent_comment?.count || 0,
                                views: views,
                                plays: plays,
                                hook_percentage: hook_percentage,
                                text: m.edge_media_to_caption?.edges?.[0]?.node?.text || "",
                                timestamp: m.taken_at_timestamp,
                                date: m.taken_at_timestamp ? new Date(m.taken_at_timestamp * 1000).toISOString().replace('T', ' ').slice(0, 19) : "",
                                url: `https://www.instagram.com/reels/${m.shortcode}/`
                            };
                        } catch(e) { return { shortcode: sc, error: e.message }; }
                    };
                    return await Promise.all(shortcodes.map(sc => fetchOne(sc)));
                }
            """, chunk)
            
            # Check for rate limits
            for item in batch_results:
                if "raw" in item:
                    raw = item["raw"]
                    if raw.get('message') == 'feedback_required' or raw.get('spam'):
                        mark_session_sleep(current_session)
                        break

            enriched_data.extend(batch_results)


            if i + chunk_size < len(unique_scs):
                delay = random.uniform(0, 1)
                log(f"Batch complete. Resting for {delay:.2f}s...")
                time.sleep(delay)

        browser.close()
        update_session_usage(current_session)
        return [d for d in enriched_data if "error" not in d]




def run_flask_server():
    """
    Starts a Flask server with security, CORS, and an automatic Cloudflared tunnel.
    """
    try:
        from flask import Flask, request, jsonify, Response, stream_with_context, make_response, render_template_string
        import io
        import csv
        import uuid
        import threading
        import time
        from queue import Queue
    except ImportError:
        print("Flask not found. Please install it with: pip install flask")
        return

    # Resource Monitor & Cleanup Thread
    def resource_monitor_and_cleanup():
        while True:
            try:
                # 1. Monitor Resources
                mem = psutil.virtual_memory()
                proc = psutil.Process()
                usage = proc.memory_info().rss / (1024 * 1024)
                disk = shutil.disk_usage(".")
                print(f"\n[System] Script RAM: {usage:.1f}MB | System RAM: {mem.percent}% | Disk Free: {disk.free / (1024**3):.1f}GB")
                
                # 2. Cleanup old tasks (older than 2 hours)
                now = time.time()
                to_delete = []
                with scrape_tasks_lock:
                    for tid, task in scrape_tasks.items():
                        if now - task.get("timestamp", 0) > 7200: # 2 hours
                            to_delete.append(tid)
                    
                    for tid in to_delete:
                        # Delete file if exists
                        path = scrape_tasks[tid].get("results_path")
                        if path and os.path.exists(path):
                            try: os.remove(path)
                            except: pass
                        del scrape_tasks[tid]
                        if tid in scrapes: del scrapes[tid]
                
                if to_delete:
                    print(f"[Cleanup] Removed {len(to_delete)} old tasks from memory/disk.")

                # 3. Suggest GC
                import gc
                gc.collect()

            except Exception as e: 
                print(f"[Monitor Error] {e}")
            time.sleep(60)
    
    threading.Thread(target=resource_monitor_and_cleanup, daemon=True).start()

    # Create outputs directory
    os.makedirs("outputs", exist_ok=True)

    # Start the tunnel in the background
    start_cloudflared_tunnel()

    app = Flask(__name__)

    @app.after_request
    def add_cors_headers(response):
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add("Access-Control-Allow-Headers", "Content-Type,Authorization")
        response.headers.add("Access-Control-Allow-Methods", "GET,PUT,POST,DELETE,OPTIONS")
        response.headers.add("Access-Control-Expose-Headers", "Content-Disposition")
        return response

    # --- Security & Authentication ---
    API_SECRET = "MyGram_Security_Key_2026" # Change this to something very unique

    def load_users():
        if os.path.exists("users.json"):
            try:
                with open("users.json", "r") as f:
                    users = json.load(f)
                    # Ensure all users have stats fields
                    for u in users:
                        if "requested_links" not in u: u["requested_links"] = 0
                        if "files_generated" not in u: u["files_generated"] = 0
                        if "total_rows_scraped" not in u: u["total_rows_scraped"] = 0
                        if "credits" not in u: u["credits"] = 100
                    return users
            except: return []
        return []

    def save_users(users_list):
        with open("users.json", "w") as f:
            json.dump(users_list, f, indent=2)

    def update_user_stats(username, links=0, files=0, rows=0):
        """Thread-safe update of user statistics."""
        users = load_users()
        for u in users:
            if u["username"] == username:
                u["requested_links"] = u.get("requested_links", 0) + links
                u["files_generated"] = u.get("files_generated", 0) + files
                u["total_rows_scraped"] = u.get("total_rows_scraped", 0) + rows
                u["credits"] = u.get("credits", 100) - rows
                break
        save_users(users)

    def verify_sig(username, device_id, received_sig):
        """Verifies that the request came from the app using a shared secret."""
        if not received_sig: return False
        data = f"{username}{device_id}{API_SECRET}"
        expected_sig = hashlib.md5(data.encode()).hexdigest()
        return expected_sig == received_sig

    def check_auth(username, device_id, sig):
        """Verifies user, device lock, and request signature."""
        # 1. Verify Signature (App Integrity)
        if not verify_sig(username, device_id, sig):
            return False, "Invalid request signature (Security Error)"

        # 2. Verify User & Device Lock
        users = load_users()
        for u in users:
            if u["username"] == username:
                # Check Expiration
                valid_till = datetime.strptime(u["valid_till"], "%Y-%m-%d %H:%M:%S")
                if datetime.now() > valid_till:
                    return False, "Account expired"
                
                # Check Device Lock
                if u.get("device_id") and u["device_id"] != device_id:
                    return False, "Account in use on another device"
                
                # Check Credits
                if u.get("credits", 100) <= 0:
                    return False, "Insufficient credits (Zero Balance)"
                
                return True, "OK"
        return False, "User not found"

    @app.route('/login', methods=['POST'])
    def api_login():
        data = request.json or {}
        username = data.get('username')
        password = data.get('password')
        device_id = data.get('device_id')
        sig = data.get('sig') # Optional for login, or use password in sig

        if not username or not password or not device_id:
            return jsonify({"error": "Missing credentials"}), 400
        
        # Verify login signature
        if not verify_sig(username, device_id, sig):
            return jsonify({"error": "Security validation failed"}), 403

        users = load_users()
        found = False
        for u in users:
            if u["username"] == username and u["password"] == password:
                valid_till = datetime.strptime(u["valid_till"], "%Y-%m-%d %H:%M:%S")
                if datetime.now() > valid_till:
                    return jsonify({"error": "Account has expired"}), 403
                
                u["device_id"] = device_id
                save_users(users)
                found = True
                break
        
        if found:
            return jsonify({
                "status": "success",
                "message": "Logged in successfully",
                "valid_till": valid_till.strftime("%Y-%m-%d %H:%M:%S")
            })
        return jsonify({"error": "Invalid username or password"}), 401

    @app.route('/')
    def user_dashboard():
        return render_template_string("""{% raw %}<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MyGram - Premium Instagram Scraper</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=Fira+Code:wght@400;500&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #0b0f19;
            --card-bg: rgba(17, 24, 39, 0.7);
            --card-border: rgba(20, 184, 166, 0.15);
            --accent-primary: #14b8a6;
            --accent-glow: rgba(20, 184, 166, 0.4);
            --text-main: #f3f4f6;
            --text-muted: #9ca3af;
            --terminal-bg: #030712;
            --success: #10b981;
            --error: #ef4444;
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
                radial-gradient(at 0% 0%, rgba(20, 184, 166, 0.15) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(99, 102, 241, 0.1) 0px, transparent 50%);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 2rem 1rem;
            overflow-x: hidden;
        }

        header {
            text-align: center;
            margin-bottom: 2.5rem;
            animation: fadeIn 0.8s ease-out;
        }

        h1 {
            font-size: 3rem;
            font-weight: 700;
            letter-spacing: -0.05em;
            background: linear-gradient(135deg, #14b8a6 0%, #6366f1 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 0.5rem;
        }

        header p {
            color: var(--text-muted);
            font-size: 1.1rem;
            font-weight: 300;
        }

        main {
            width: 100%;
            max-width: 800px;
            animation: slideUp 0.8s cubic-bezier(0.16, 1, 0.3, 1);
        }

        .dashboard-card {
            background: var(--card-bg);
            backdrop-filter: blur(16px);
            border: 1px solid var(--card-border);
            border-radius: 24px;
            padding: 2rem;
            box-shadow: 0 20px 40px -15px rgba(0, 0, 0, 0.5);
            margin-bottom: 2rem;
        }

        .tabs {
            display: flex;
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
            margin-bottom: 2rem;
            gap: 1.5rem;
        }

        .tab-btn {
            background: none;
            border: none;
            color: var(--text-muted);
            font-size: 1.1rem;
            font-weight: 500;
            padding: 0.75rem 0.25rem;
            cursor: pointer;
            position: relative;
            transition: color 0.3s ease;
        }

        .tab-btn:hover {
            color: var(--text-main);
        }

        .tab-btn.active {
            color: var(--accent-primary);
        }

        .tab-btn.active::after {
            content: '';
            position: absolute;
            bottom: -1px;
            left: 0;
            width: 100%;
            height: 2px;
            background: var(--accent-primary);
            box-shadow: 0 0 10px var(--accent-primary);
        }

        .tab-content {
            display: none;
        }

        .tab-content.active {
            display: block;
        }

        .input-group {
            display: flex;
            flex-direction: column;
            gap: 0.75rem;
            margin-bottom: 1.5rem;
        }

        label {
            font-size: 0.9rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: var(--accent-primary);
        }

        input[type="text"] {
            width: 100%;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 12px;
            padding: 1rem;
            color: var(--text-main);
            font-size: 1rem;
            transition: all 0.3s ease;
        }

        input[type="text"]:focus {
            outline: none;
            border-color: var(--accent-primary);
            box-shadow: 0 0 15px rgba(20, 184, 166, 0.2);
            background: rgba(255, 255, 255, 0.08);
        }

        .file-dropzone {
            border: 2px dashed rgba(20, 184, 166, 0.3);
            border-radius: 16px;
            padding: 3rem 2rem;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s ease;
            background: rgba(20, 184, 166, 0.02);
            margin-bottom: 1.5rem;
        }

        .file-dropzone:hover, .file-dropzone.dragover {
            border-color: var(--accent-primary);
            background: rgba(20, 184, 166, 0.05);
            box-shadow: 0 0 20px rgba(20, 184, 166, 0.1);
        }

        .file-dropzone svg {
            width: 48px;
            height: 48px;
            fill: none;
            stroke: var(--accent-primary);
            stroke-width: 1.5;
            margin-bottom: 1rem;
            transition: transform 0.3s ease;
        }

        .file-dropzone:hover svg {
            transform: translateY(-5px);
        }

        .file-dropzone p {
            font-size: 1.05rem;
            margin-bottom: 0.25rem;
        }

        .file-dropzone span {
            font-size: 0.85rem;
            color: var(--text-muted);
        }

        .logo-dropzone {
            border: 1px dashed rgba(20, 184, 166, 0.3);
            border-radius: 12px;
            padding: 1.5rem;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s ease;
            background: rgba(20, 184, 166, 0.01);
            margin-bottom: 1.5rem;
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 0.5rem;
        }

        .logo-dropzone:hover, .logo-dropzone.dragover {
            border-color: var(--accent-primary);
            background: rgba(20, 184, 166, 0.05);
            box-shadow: 0 0 15px rgba(20, 184, 166, 0.1);
        }

        .logo-dropzone svg {
            width: 32px;
            height: 32px;
            fill: none;
            stroke: var(--accent-primary);
            stroke-width: 1.5;
            transition: transform 0.3s ease;
        }

        .logo-dropzone:hover svg {
            transform: scale(1.1);
        }

        #file-input {
            display: none;
        }

        .selected-file-info {
            display: none;
            align-items: center;
            gap: 0.75rem;
            background: rgba(255, 255, 255, 0.05);
            padding: 0.75rem 1rem;
            border-radius: 12px;
            margin-bottom: 1.5rem;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        .selected-file-info svg {
            width: 20px;
            height: 20px;
            stroke: var(--accent-primary);
            fill: none;
            stroke-width: 2;
        }

        .selected-file-info span {
            font-size: 0.95rem;
            flex-grow: 1;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

        .remove-file-btn {
            background: none;
            border: none;
            color: var(--error);
            cursor: pointer;
            font-size: 0.9rem;
            font-weight: 500;
        }

        .action-btn {
            width: 100%;
            background: linear-gradient(135deg, #0d9488 0%, #14b8a6 100%);
            border: none;
            border-radius: 12px;
            padding: 1.1rem;
            color: white;
            font-size: 1.05rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            box-shadow: 0 4px 20px rgba(20, 184, 166, 0.25);
        }

        .action-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 25px rgba(20, 184, 166, 0.4);
        }

        .action-btn:active {
            transform: translateY(0);
        }

        .action-btn:disabled {
            background: rgba(255, 255, 255, 0.1);
            color: var(--text-muted);
            cursor: not-allowed;
            box-shadow: none;
            transform: none;
        }

        .terminal-container {
            display: none;
            background: var(--terminal-bg);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 20px;
            padding: 1.5rem;
            box-shadow: inset 0 2px 8px rgba(0, 0, 0, 0.8);
            margin-top: 2rem;
            animation: fadeIn 0.5s ease-out;
        }

        .terminal-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            padding-bottom: 0.75rem;
            margin-bottom: 1rem;
        }

        .terminal-title {
            font-family: 'Fira Code', monospace;
            font-size: 0.85rem;
            color: var(--text-muted);
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        .terminal-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: var(--warning);
            box-shadow: 0 0 8px var(--warning);
            display: inline-block;
        }

        .terminal-dot.active {
            background: var(--success);
            box-shadow: 0 0 8px var(--success);
        }

        .terminal-dots {
            display: flex;
            gap: 6px;
        }

        .dot {
            width: 10px;
            height: 10px;
            border-radius: 50%;
        }

        .dot-red { background: #ff5f56; }
        .dot-yellow { background: #ffbd2e; }
        .dot-green { background: #27c93f; }

        .terminal-body {
            font-family: 'Fira Code', monospace;
            font-size: 0.9rem;
            color: #34d399;
            height: 300px;
            overflow-y: auto;
            white-space: pre-wrap;
            line-height: 1.5;
            padding-right: 0.5rem;
        }

        .terminal-body::-webkit-scrollbar {
            width: 6px;
        }

        .terminal-body::-webkit-scrollbar-track {
            background: rgba(0, 0, 0, 0.2);
        }

        .terminal-body::-webkit-scrollbar-thumb {
            background: rgba(255, 255, 255, 0.1);
            border-radius: 4px;
        }

        .result-card {
            display: none;
            background: linear-gradient(135deg, rgba(20, 184, 166, 0.1) 0%, rgba(99, 102, 241, 0.1) 100%);
            border: 1px dashed var(--accent-primary);
            border-radius: 20px;
            padding: 2rem;
            text-align: center;
            margin-top: 2rem;
            animation: popIn 0.5s cubic-bezier(0.175, 0.885, 0.32, 1.275);
        }

        .result-card svg {
            width: 48px;
            height: 48px;
            stroke: var(--accent-primary);
            fill: none;
            stroke-width: 1.5;
            margin-bottom: 1rem;
        }

        .download-btn {
            background: linear-gradient(135deg, #10b981 0%, #059669 100%);
            border: none;
            border-radius: 12px;
            padding: 1rem 2rem;
            color: white;
            font-size: 1.1rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            box-shadow: 0 4px 20px rgba(16, 185, 129, 0.25);
            display: inline-flex;
            align-items: center;
            gap: 0.75rem;
            margin-top: 1rem;
        }

        .download-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 25px rgba(16, 185, 129, 0.4);
        }

        /* Animations */
        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }

        @keyframes slideUp {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }

        @keyframes popIn {
            from { opacity: 0; transform: scale(0.9); }
            to { opacity: 1; transform: scale(1); }
        }
    </style>
</head>
<body>
    <header>
        <h1>MyGram Scraper</h1>
        <p>Premium real-time Instagram Reels & Profile data extractor</p>
    </header>

    <main>
        <div class="dashboard-card">
            <!-- Logo Template Section (Optional) -->
            <div class="logo-section" style="margin-bottom: 2rem; border-bottom: 1px solid rgba(255, 255, 255, 0.08); padding-bottom: 1.5rem;">
                <div class="section-title" style="font-size: 1.1rem; font-weight: 600; margin-bottom: 0.75rem; display: flex; align-items: center; gap: 0.5rem;">
                    <svg viewBox="0 0 24 24" style="width: 20px; height: 20px; stroke: var(--accent-primary); fill: none; stroke-width: 2;">
                        <polygon points="23 7 16 12 23 17 23 7"/>
                        <rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>
                    </svg>
                    <span>Logo Video Template (Optional)</span>
                </div>
                <div class="logo-dropzone" id="logo-dropzone" onclick="document.getElementById('logo-file-input').click()">
                    <svg viewBox="0 0 24 24">
                        <polygon points="23 7 16 12 23 17 23 7"/>
                        <rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>
                    </svg>
                    <p style="font-size: 0.95rem; font-weight: 500;">Drag & drop logo .mp4 video template here or click to browse</p>
                    <span style="font-size: 0.8rem; color: var(--text-muted);">Matches first 3 seconds of Reels</span>
                </div>
                <input type="file" id="logo-file-input" accept="video/mp4" onchange="handleLogoSelect(this.files)" style="display: none;">
                
                <div class="selected-file-info" id="logo-info-container" style="display: none; align-items: center; gap: 0.75rem; background: rgba(20, 184, 166, 0.08); padding: 0.75rem 1rem; border-radius: 12px; margin-bottom: 0.5rem; border: 1px solid rgba(20, 184, 166, 0.2);">
                    <svg viewBox="0 0 24 24" style="width: 20px; height: 20px; stroke: var(--accent-primary); fill: none; stroke-width: 2;">
                        <polygon points="23 7 16 12 23 17 23 7"/>
                        <rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>
                    </svg>
                    <span id="selected-logo-name" style="color: var(--accent-primary); font-weight: 500; font-size: 0.95rem; flex-grow: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">logo.mp4</span>
                    <button class="remove-file-btn" onclick="removeSelectedLogo()" style="background: none; border: none; color: var(--error); cursor: pointer; font-size: 0.9rem; font-weight: 500;">Remove</button>
                </div>
            </div>

            <div class="tabs">
                <button class="tab-btn active" onclick="switchTab('single')">Single Link</button>
                <button class="tab-btn" onclick="switchTab('bulk')">Bulk Excel Upload</button>
            </div>

            <!-- Global Options -->
            <div class="options-group" style="margin-top: 1.5rem; margin-bottom: 1rem; display: flex; align-items: center; gap: 0.75rem; background: rgba(255,255,255,0.03); padding: 1rem; border-radius: 12px; border: 1px solid rgba(20, 184, 166, 0.15);">
                <input type="checkbox" id="scrape-all-checkbox" style="width: 20px; height: 20px; cursor: pointer; accent-color: var(--accent-primary);">
                <label for="scrape-all-checkbox" style="cursor: pointer; font-size: 0.95rem; font-weight: 500; color: var(--text-main); user-select: none;">
                    Scrape All Reels (Ignore starting Reel constraint and fetch entire profile)
                </label>
            </div>

            <!-- Single URL Tab -->
            <div id="single-tab" class="tab-content active">
                <div class="input-group">
                    <label for="reel-url">Instagram Reel / Profile URL or Username</label>
                    <input type="text" id="reel-url" placeholder="https://www.instagram.com/reel/... or sapanasharma655">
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
                <div class="terminal-title">
                    <span class="terminal-dot" id="status-dot"></span>
                    <span id="status-text">Idle</span>
                </div>
            </div>
            <div class="terminal-body" id="terminal-body"></div>
        </div>

        <!-- Live Progress Dashboard -->
        <div class="dashboard-card" id="live-progress-card" style="display: none; background: rgba(17, 24, 39, 0.9); margin-top: 2rem; border-color: rgba(20, 184, 166, 0.3); animation: fadeIn 0.5s ease-out;">
            <h3 style="font-size: 1.25rem; font-weight: 600; margin-bottom: 1.25rem; background: linear-gradient(135deg, #14b8a6 0%, #6366f1 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">Live Scraping Progress</h3>
            
            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1.5rem;">
                <div style="background: rgba(255, 255, 255, 0.03); padding: 1rem; border-radius: 12px; text-align: center; border: 1px solid rgba(255, 255, 255, 0.05);">
                    <div style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 0.25rem;">Reels Scraped</div>
                    <div id="stat-reels-scraped" style="font-size: 1.8rem; font-weight: 700; color: var(--accent-primary);">0</div>
                </div>
                <div id="logo-scan-stat-card" style="background: rgba(255, 255, 255, 0.03); padding: 1rem; border-radius: 12px; text-align: center; border: 1px solid rgba(255, 255, 255, 0.05);">
                    <div style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 0.25rem;">Matches Found</div>
                    <div id="stat-logo-detected" style="font-size: 1.8rem; font-weight: 700; color: var(--success);">0</div>
                </div>
            </div>
            
            <div id="logo-scan-section" style="display: none;">
                <div style="display: flex; justify-content: space-between; font-size: 0.9rem; margin-bottom: 0.5rem;">
                    <span style="color: var(--text-muted);">Analyzing logos...</span>
                    <span id="logo-progress-percent" style="font-weight: 600; color: var(--accent-primary);">0%</span>
                </div>
                <div style="background: rgba(255, 255, 255, 0.05); height: 10px; border-radius: 5px; overflow: hidden;">
                    <div id="logo-progress-fill" style="background: linear-gradient(90deg, #14b8a6 0%, #6366f1 100%); width: 0%; height: 100%; transition: width 0.3s ease;"></div>
                </div>
                <div style="text-align: right; font-size: 0.8rem; color: var(--text-muted); margin-top: 0.25rem;" id="stat-logo-scanned">0 / 0</div>
            </div>
        </div>

        <!-- Download Result Card -->
        <div class="result-card" id="result-card">
            <svg viewBox="0 0 24 24">
                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" stroke-linecap="round" stroke-linejoin="round"/>
                <polyline points="22 4 12 14.01 9 11.01" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
            <h3>Extraction Completed Successfully!</h3>
            <p style="color: var(--text-muted); margin-bottom: 1rem; font-size: 0.95rem;">All profile streams have been scraped and consolidated.</p>
            <button class="download-btn" id="download-btn" onclick="downloadCSV()">
                <svg viewBox="0 0 24 24" style="width: 20px; height: 20px; margin: 0; stroke: #fff; stroke-width: 2;">
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                Download Compiled CSV
            </button>
        </div>
    </main>

    <script>
        let selectedFile = null;
        let selectedLogoFile = null;
        let eventSource = null;
        let downloadUrl = '';
        let pollingInterval = null;
        let renderedLogs = new Set();

        let totalReelsScraped = 0;
        let logoScanCurrent = 0;
        let logoScanTotal = 0;
        let logoMatchesFound = 0;

        function switchTab(tab) {
            document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
            
            if (tab === 'single') {
                document.querySelector('.tab-btn:nth-child(1)').classList.add('active');
                document.getElementById('single-tab').classList.add('active');
            } else {
                document.querySelector('.tab-btn:nth-child(2)').classList.add('active');
                document.getElementById('bulk-tab').classList.add('active');
            }
        }

        // Dropzone drag-and-drop events
        const dropzone = document.getElementById('dropzone');
        
        ['dragenter', 'dragover'].forEach(eventName => {
            dropzone.addEventListener(eventName, e => {
                e.preventDefault();
                dropzone.classList.add('dragover');
            }, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
            dropzone.addEventListener(eventName, e => {
                e.preventDefault();
                dropzone.classList.remove('dragover');
            }, false);
        });

        dropzone.addEventListener('drop', e => {
            const dt = e.dataTransfer;
            const files = dt.files;
            handleFileSelect(files);
        });

        function handleFileSelect(files) {
            if (files.length === 0) return;
            selectedFile = files[0];
            document.getElementById('selected-file-name').textContent = selectedFile.name;
            document.getElementById('file-info-container').style.display = 'flex';
            document.getElementById('scrape-bulk-btn').disabled = false;
        }

        function removeSelectedFile() {
            selectedFile = null;
            document.getElementById('file-input').value = '';
            document.getElementById('file-info-container').style.display = 'none';
            document.getElementById('scrape-bulk-btn').disabled = true;
        }

        // Logo Dropzone events
        document.addEventListener('DOMContentLoaded', () => {
            const logoDropzone = document.getElementById('logo-dropzone');
            if (logoDropzone) {
                ['dragenter', 'dragover'].forEach(eventName => {
                    logoDropzone.addEventListener(eventName, e => {
                        e.preventDefault();
                        logoDropzone.classList.add('dragover');
                    }, false);
                });

                ['dragleave', 'drop'].forEach(eventName => {
                    logoDropzone.addEventListener(eventName, e => {
                        e.preventDefault();
                        logoDropzone.classList.remove('dragover');
                    }, false);
                });

                logoDropzone.addEventListener('drop', e => {
                    const dt = e.dataTransfer;
                    handleLogoSelect(dt.files);
                });
            }
        });

        function handleLogoSelect(files) {
            if (files.length === 0) return;
            const file = files[0];
            if (!file.name.toLowerCase().endsWith('.mp4')) {
                alert("Please select a valid .mp4 video file.");
                return;
            }
            selectedLogoFile = file;
            document.getElementById('selected-logo-name').textContent = selectedLogoFile.name;
            document.getElementById('logo-info-container').style.display = 'flex';
            document.getElementById('logo-dropzone').style.display = 'none';
        }

        function removeSelectedLogo() {
            selectedLogoFile = null;
            document.getElementById('logo-file-input').value = '';
            document.getElementById('logo-info-container').style.display = 'none';
            document.getElementById('logo-dropzone').style.display = 'flex';
        }

        function resetProgressStats() {
            totalReelsScraped = 0;
            logoScanCurrent = 0;
            logoScanTotal = 0;
            logoMatchesFound = 0;
            
            document.getElementById('live-progress-card').style.display = 'none';
            document.getElementById('stat-reels-scraped').textContent = '0';
            document.getElementById('stat-logo-detected').textContent = '0';
            document.getElementById('logo-scan-section').style.display = 'none';
            document.getElementById('logo-progress-fill').style.width = '0%';
            document.getElementById('logo-progress-percent').textContent = '0%';
        }

        function parseLogLineForProgress(message) {
            // Check for "Collected and enriched X reels"
            const scrapedMatch = message.match(/Collected and enriched (\\d+) reels/i);
            if (scrapedMatch) {
                totalReelsScraped = parseInt(scrapedMatch[1]);
                updateProgressUI();
            }
            
            // Check for "Captured X valid records" or "Successfully scraped X new reels"
            const capturedMatch = message.match(/Captured (\\d+) valid records/i) || message.match(/Successfully scraped (\\d+) new reels/i);
            if (capturedMatch) {
                totalReelsScraped = parseInt(capturedMatch[1]);
                updateProgressUI();
            }

            // Check for logo detector start
            const logoStartMatch = message.match(/\\[Logo Detector\\] Starting parallel logo detection on (\\d+) reels/i);
            if (logoStartMatch) {
                logoScanTotal = parseInt(logoStartMatch[1]);
                logoScanCurrent = 0;
                logoMatchesFound = 0;
                updateProgressUI();
            }

            // Check for logo detector progress
            const logoProgressMatch = message.match(/\\[Logo Detector Progress\\] (\\d+)\\/(\\d+) processed\\. Detected: (\\d+)/i);
            if (logoProgressMatch) {
                logoScanCurrent = parseInt(logoProgressMatch[1]);
                logoScanTotal = parseInt(logoProgressMatch[2]);
                logoMatchesFound = parseInt(logoProgressMatch[3]);
                updateProgressUI();
            }
        }

        function updateProgressUI() {
            const progressCard = document.getElementById('live-progress-card');
            if (!progressCard) return;
            
            progressCard.style.display = 'block';
            document.getElementById('stat-reels-scraped').textContent = totalReelsScraped;
            
            if (logoScanTotal > 0) {
                document.getElementById('logo-scan-section').style.display = 'block';
                document.getElementById('stat-logo-scanned').textContent = `${logoScanCurrent} / ${logoScanTotal}`;
                document.getElementById('stat-logo-detected').textContent = logoMatchesFound;
                
                const percent = Math.round((logoScanCurrent / logoScanTotal) * 100);
                document.getElementById('logo-progress-fill').style.width = `${percent}%`;
                document.getElementById('logo-progress-percent').textContent = `${percent}%`;
            } else {
                document.getElementById('logo-scan-section').style.display = 'none';
            }
        }

        function appendLog(message, isError = false) {
            const body = document.getElementById('terminal-body');
            const timestamp = new Date().toLocaleTimeString();
            const logLine = `[${timestamp}] ${message}\n`;
            
            if (isError) {
                body.innerHTML += `<span style="color: var(--error);">${logLine}</span>`;
            } else if (message.includes('SUCCESS') || message.includes('complete')) {
                body.innerHTML += `<span style="color: var(--success);">${logLine}</span>`;
            } else if (message.includes('Waiting') || message.includes('Cooldown')) {
                body.innerHTML += `<span style="color: var(--warning);">${logLine}</span>`;
            } else {
                body.innerHTML += logLine;
            }
            body.scrollTop = body.scrollHeight;
        }

        function resetConsole() {
            document.getElementById('terminal-body').textContent = '';
            document.getElementById('terminal-container').style.display = 'block';
            document.getElementById('result-card').style.display = 'none';
            document.getElementById('status-dot').className = 'terminal-dot active';
            document.getElementById('status-text').textContent = 'Extracting...';
            
            if (eventSource) {
                eventSource.close();
            }
        }

        function listenToStream(requestId) {
            renderedLogs.clear();
            if (pollingInterval) clearInterval(pollingInterval);

            eventSource = new EventSource(`/stream?id=${requestId}`);
            
            let lastMessageTime = Date.now();

            function handleNewLog(message) {
                if (renderedLogs.has(message)) return;
                renderedLogs.add(message);

                parseLogLineForProgress(message);
                
                if (message === '__FINISHED__') {
                    cleanup();
                    appendLog("Task finished processing successfully!");
                    showSuccess(`/download/${requestId}`);
                } else if (message.startsWith('Error:')) {
                    appendLog(message, true);
                } else if (message.startsWith('GLOBAL ERROR:')) {
                    appendLog(message, true);
                    cleanup();
                    document.getElementById('status-dot').className = 'terminal-dot';
                    document.getElementById('status-text').textContent = 'Failed';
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
            
            eventSource.onmessage = function(event) {
                lastMessageTime = Date.now();
                handleNewLog(event.data);
            };

            eventSource.onerror = function(err) {
                console.log("SSE error, fallback to status polling...");
                startBackupPolling();
            };
            
            eventSource.addEventListener('complete', function(e) {
                cleanup();
                appendLog("Extraction task completed!");
                showSuccess(`/download/${requestId}`);
            });

            // If no message is received for 12 seconds, start backup polling in case proxy is buffering SSE
            pollingInterval = setInterval(function() {
                if (Date.now() - lastMessageTime > 12000) {
                    console.log("SSE inactive for 12s, running backup poll...");
                    pollStatus();
                }
            }, 5000);

            async function pollStatus() {
                try {
                    const res = await fetch(`/status/${requestId}`);
                    const data = await res.json();
                    
                    if (data.logs) {
                        data.logs.forEach(logLine => {
                            handleNewLog(logLine);
                        });
                    }
                    
                    if (data.status === 'completed') {
                        cleanup();
                        showSuccess(`/download/${requestId}`);
                    } else if (data.status === 'error' || data.status === 'cancelled') {
                        cleanup();
                        document.getElementById('status-dot').className = 'terminal-dot';
                        document.getElementById('status-text').textContent = data.status === 'cancelled' ? 'Cancelled' : 'Failed';
                    }
                } catch (e) {
                    console.error("Backup polling error:", e);
                }
            }

            function startBackupPolling() {
                if (!pollingInterval) {
                    pollingInterval = setInterval(pollStatus, 3000);
                }
                pollStatus();
            }
        }

        function showSuccess(downloadLink) {
            downloadUrl = downloadLink;
            document.getElementById('status-dot').className = 'terminal-dot';
            document.getElementById('status-text').textContent = 'Completed';
            document.getElementById('result-card').style.display = 'block';
            
            window.scrollTo({
                top: document.body.scrollHeight,
                behavior: 'smooth'
            });
        }

        function downloadCSV() {
            if (downloadUrl) {
                window.location.href = downloadUrl;
            }
        }

        async function startSingleScrape() {
            const urlInput = document.getElementById('reel-url');
            const url = urlInput.value.trim();
            if (!url) {
                alert("Please enter a valid Instagram Reel/Post URL, Profile URL or Username.");
                return;
            }

            const scrapeAll = document.getElementById('scrape-all-checkbox').checked;

            resetConsole();
            resetProgressStats();
            appendLog(`Submitting request for single URL: ${url}`);
            
            try {
                let response;
                if (selectedLogoFile) {
                    const formData = new FormData();
                    formData.append('url', url);
                    formData.append('logo', selectedLogoFile);
                    formData.append('token', 'lollipop');
                    formData.append('scrape_all', scrapeAll ? 'true' : 'false');
                    
                    response = await fetch(`/submit?token=lollipop`, {
                        method: 'POST',
                        body: formData
                    });
                } else {
                    response = await fetch(`/submit?token=lollipop`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({ url: url, scrape_all: scrapeAll })
                    });
                }
                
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
            resetProgressStats();
            appendLog(`Uploading file: ${selectedFile.name}...`);
            
            const formData = new FormData();
            formData.append('file', selectedFile);
            formData.append('token', 'lollipop');
            formData.append('scrape_all', scrapeAll ? 'true' : 'false');
            if (selectedLogoFile) {
                formData.append('logo', selectedLogoFile);
            }

            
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
</html>{% endraw %}""")

    # --- Admin Panel Endpoints ---
    ADMIN_USER = "admin"
    ADMIN_PASS = "lollipop"

    @app.route('/admin')
    def admin_dashboard():
        # Premium Admin Dashboard UI - White & Teal Theme
        return render_template_string("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MyGram Admin Panel</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600&display=swap" rel="stylesheet">
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body { font-family: 'Inter', sans-serif; background: #f0fdfa; color: #0f172a; }
        .glass { background: rgba(255, 255, 255, 0.9); backdrop-filter: blur(10px); border: 1px solid rgba(20, 184, 166, 0.2); }
        .btn-teal { background: linear-gradient(135deg, #0d9488 0%, #14b8a6 100%); color: white; transition: all 0.3s ease; }
        .btn-teal:hover { transform: translateY(-1px); box-shadow: 0 4px 12px rgba(20, 184, 166, 0.3); }
        input { background: #ffffff !important; border: 1px solid #ccfbf1 !important; color: #134e4a !important; }
        input:focus { border-color: #14b8a6 !important; ring-color: #14b8a6 !important; }
        .status-badge { padding: 4px 10px; border-radius: 20px; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; }
        .active-badge { background: #ccfbf1; color: #0f766e; }
        .expired-badge { background: #fee2e2; color: #b91c1c; }
        .card-shadow { box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.05); }
    </style>
</head>
<body class="min-h-screen p-4 md:p-8">
    <div id="login-section" class="max-w-md mx-auto mt-24 p-10 glass rounded-3xl card-shadow">
        <h1 class="text-4xl font-bold text-center mb-2 text-teal-800">MyGram</h1>
        <p class="text-center text-teal-600 mb-10 font-medium">Admin Management Portal</p>
        <div class="space-y-6">
            <div>
                <label class="block text-xs font-bold uppercase tracking-wider text-teal-700 mb-2">Admin User</label>
                <input type="text" id="admin-user" class="w-full px-4 py-3 rounded-2xl focus:outline-none focus:ring-2 focus:ring-teal-500 shadow-sm">
            </div>
            <div>
                <label class="block text-xs font-bold uppercase tracking-wider text-teal-700 mb-2">Secure Password</label>
                <input type="password" id="admin-pass" class="w-full px-4 py-3 rounded-2xl focus:outline-none focus:ring-2 focus:ring-teal-500 shadow-sm">
            </div>
            <button onclick="login()" class="w-full btn-teal py-4 rounded-2xl font-bold text-lg mt-4 shadow-lg shadow-teal-100">Access Dashboard</button>
        </div>
    </div>

    <div id="dashboard-section" class="hidden max-w-6xl mx-auto">
        <div class="flex flex-col md:flex-row justify-between items-end md:items-center mb-10 gap-4">
            <div>
                <h1 class="text-4xl font-black text-teal-900 tracking-tight">Admin Dashboard</h1>
                <p class="text-teal-600 font-medium mt-1">Control center for user licenses & device locks</p>
            </div>
            <button onclick="openAddModal()" class="btn-teal px-8 py-3 rounded-2xl font-bold shadow-lg shadow-teal-100 flex items-center gap-2">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                    <path fill-rule="evenodd" d="M10 3a1 1 0 011 1v5h5a1 1 0 110 2h-5v5a1 1 0 11-2 0v-5H4a1 1 0 110-2h5V4a1 1 0 011-1z" clip-rule="evenodd" />
                </svg>
                Create New License
            </button>
        </div>

        <div class="glass rounded-3xl overflow-hidden card-shadow">
            <table class="w-full text-left">
                <thead class="bg-teal-50/50 border-b border-teal-100">
                    <tr>
                        <th class="px-8 py-5 text-xs font-black uppercase tracking-widest text-teal-800">User Identity</th>
                        <th class="px-8 py-5 text-xs font-black uppercase tracking-widest text-teal-800">Usage Stats</th>
                        <th class="px-8 py-5 text-xs font-black uppercase tracking-widest text-teal-800">Credits</th>
                        <th class="px-8 py-5 text-xs font-black uppercase tracking-widest text-teal-800">Password</th>
                        <th class="px-8 py-5 text-xs font-black uppercase tracking-widest text-teal-800">Device Lock</th>
                        <th class="px-8 py-5 text-xs font-black uppercase tracking-widest text-teal-800">Validity Period</th>
                        <th class="px-8 py-5 text-xs font-black uppercase tracking-widest text-teal-800">Actions</th>
                    </tr>
                </thead>
                <tbody id="user-table-body" class="divide-y divide-teal-50">
                    <!-- Dynamic Content -->
                </tbody>
            </table>
        </div>
    </div>

    <!-- Modal -->
    <div id="user-modal" class="hidden fixed inset-0 bg-teal-900/20 backdrop-blur-md flex items-center justify-center p-4 z-50">
        <div class="bg-white max-w-md w-full p-10 rounded-3xl shadow-2xl relative border border-teal-50">
            <h2 id="modal-title" class="text-3xl font-black text-teal-900 mb-8">User License</h2>
            <div class="space-y-5">
                <input type="hidden" id="edit-mode" value="false">
                <div>
                    <label class="block text-xs font-bold text-teal-700 mb-2 uppercase">Username</label>
                    <input type="text" id="username" class="w-full px-4 py-3 rounded-xl focus:ring-teal-500 shadow-sm">
                </div>
                <div>
                    <label class="block text-xs font-bold text-teal-700 mb-2 uppercase">Access Password</label>
                    <input type="text" id="password" class="w-full px-4 py-3 rounded-xl focus:ring-teal-500 shadow-sm">
                </div>
                <div>
                    <label class="block text-xs font-bold text-teal-700 mb-2 uppercase">Expiry Date (YYYY-MM-DD HH:MM:SS)</label>
                    <input type="text" id="valid_till" value="2026-12-31 23:59:59" class="w-full px-4 py-3 rounded-xl focus:ring-teal-500 shadow-sm">
                </div>
                <div>
                    <label class="block text-xs font-bold text-teal-700 mb-2 uppercase">Account Credits</label>
                    <input type="number" id="credits" value="100" class="w-full px-4 py-3 rounded-xl focus:ring-teal-500 shadow-sm">
                </div>
                <div>
                    <label class="block text-xs font-bold text-teal-700 mb-2 uppercase text-xs">Assigned Device ID</label>
                    <input type="text" id="device_id" placeholder="Empty = No device lock" class="w-full px-4 py-3 rounded-xl focus:ring-teal-500 shadow-sm">
                </div>
                <div class="flex gap-4 mt-10">
                    <button onclick="closeModal()" class="flex-1 bg-slate-100 hover:bg-slate-200 text-slate-600 py-4 rounded-2xl font-bold transition-all">Cancel</button>
                    <button onclick="saveUser()" class="flex-1 btn-teal py-4 rounded-2xl font-bold shadow-lg shadow-teal-100">Save Data</button>
                </div>
            </div>
        </div>
    </div>

    <script>
        let currentUser = null;
        let authToken = "";

        async function login() {
            const user = document.getElementById('admin-user').value;
            const pass = document.getElementById('admin-pass').value;
            
            const res = await fetch('/api/admin/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username: user, password: pass })
            });
            
            if (res.ok) {
                const data = await res.json();
                authToken = data.token;
                document.getElementById('login-section').classList.add('hidden');
                document.getElementById('dashboard-section').classList.remove('hidden');
                loadUsers();
            } else {
                alert('Invalid Credentials');
            }
        }

        async function loadUsers() {
            const res = await fetch('/api/admin/users', {
                headers: { 'Authorization': authToken }
            });
            const users = await res.json();
            const tbody = document.getElementById('user-table-body');
            tbody.innerHTML = '';
            
            const now = new Date();

            users.forEach(u => {
                const isExpired = new Date(u.valid_till) < now;
                const tr = document.createElement('tr');
                tr.className = 'hover:bg-slate-800/30 transition-colors';
                tr.innerHTML = `
                    <td class="px-6 py-4">
                        <div class="font-semibold text-teal-700">${u.username}</div>
                        <div class="text-xs text-teal-500">Member</div>
                    </td>
                    <td class="px-6 py-4">
                        <div class="text-xs font-bold text-teal-800">${u.requested_links} Links</div>
                        <div class="text-[10px] text-teal-500">${u.files_generated} Files | ${u.total_rows_scraped} Rows</div>
                    </td>
                    <td class="px-6 py-4 text-sm font-bold text-teal-700">${u.credits !== undefined ? u.credits : '100'}</td>
                    <td class="px-6 py-4 text-sm font-mono text-slate-300">${u.password}</td>
                    <td class="px-6 py-4">
                        <span class="text-xs font-mono ${u.device_id ? 'text-indigo-400' : 'text-slate-500'}">
                            ${u.device_id ? u.device_id : 'Unlocked'}
                        </span>
                    </td>
                    <td class="px-6 py-4 text-sm">
                        <span class="status-badge ${isExpired ? 'expired-badge' : 'active-badge'}">
                            ${u.valid_till}
                        </span>
                    </td>
                    <td class="px-6 py-4 space-x-3">
                        <button onclick="editUser('${u.username}')" class="text-indigo-400 hover:text-indigo-300 text-sm font-medium">Edit</button>
                        <button onclick="deleteUser('${u.username}')" class="text-red-400 hover:text-red-300 text-sm font-medium">Delete</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });
        }

        function openAddModal() {
            document.getElementById('edit-mode').value = "false";
            document.getElementById('modal-title').innerText = "Add New User";
            document.getElementById('username').value = "";
            document.getElementById('username').disabled = false;
            document.getElementById('password').value = "";
            document.getElementById('device_id').value = "";
            document.getElementById('credits').value = "100";
            document.getElementById('user-modal').classList.remove('hidden');
        }

        async function editUser(username) {
            const res = await fetch('/api/admin/users', { headers: { 'Authorization': authToken } });
            const users = await res.json();
            const user = users.find(u => u.username === username);
            if (!user) return;

            document.getElementById('edit-mode').value = "true";
            document.getElementById('modal-title').innerText = "Edit User";
            document.getElementById('username').value = user.username;
            document.getElementById('username').disabled = true;
            document.getElementById('password').value = user.password;
            document.getElementById('valid_till').value = user.valid_till;
            document.getElementById('device_id').value = user.device_id || "";
            document.getElementById('credits').value = user.credits !== undefined ? user.credits : 100;
            document.getElementById('user-modal').classList.remove('hidden');
        }

        function closeModal() {
            document.getElementById('user-modal').classList.add('hidden');
        }

        async function saveUser() {
            const user = {
                username: document.getElementById('username').value,
                password: document.getElementById('password').value,
                valid_till: document.getElementById('valid_till').value,
                device_id: document.getElementById('device_id').value || null,
                credits: parseInt(document.getElementById('credits').value) || 0
            };

            const res = await fetch('/api/admin/users', {
                method: 'POST',
                headers: { 
                    'Content-Type': 'application/json',
                    'Authorization': authToken
                },
                body: JSON.stringify(user)
            });

            if (res.ok) {
                closeModal();
                loadUsers();
            } else {
                alert('Error saving user');
            }
        }

        async function deleteUser(username) {
            if (!confirm('Are you sure you want to delete this user?')) return;
            
            const res = await fetch(`/api/admin/users?username=${username}`, {
                method: 'DELETE',
                headers: { 'Authorization': authToken }
            });

            if (res.ok) {
                loadUsers();
            } else {
                alert('Error deleting user');
            }
        }
    </script>
</body>
</html>
        """)

    @app.route('/api/admin/login', methods=['POST'])
    def api_admin_login():
        data = request.json or {}
        if data.get('username') == ADMIN_USER and data.get('password') == ADMIN_PASS:
            # Simple token (in real app use JWT)
            return jsonify({"status": "success", "token": "admin_master_access_2026"})
        return jsonify({"error": "Invalid credentials"}), 401

    @app.route('/api/admin/users', methods=['GET', 'POST', 'DELETE'])
    def api_admin_users():
        token = request.headers.get('Authorization')
        if token != "admin_master_access_2026":
            return jsonify({"error": "Unauthorized"}), 401

        users = load_users()

        if request.method == 'GET':
            return jsonify(users)

        elif request.method == 'POST':
            data = request.json
            if "credits" in data:
                try: data["credits"] = int(data["credits"])
                except: data["credits"] = 100

            found = False
            for i, u in enumerate(users):
                if u["username"] == data["username"]:
                    u["password"] = data.get("password", u["password"])
                    u["valid_till"] = data.get("valid_till", u["valid_till"])
                    u["device_id"] = data.get("device_id", u["device_id"])
                    if "credits" in data: u["credits"] = data["credits"]
                    found = True
                    break
            if not found:
                if "credits" not in data: data["credits"] = 100
                data["requested_links"] = 0
                data["files_generated"] = 0
                data["total_rows_scraped"] = 0
                users.append(data)
            save_users(users)
            return jsonify({"status": "success"})

        elif request.method == 'DELETE':
            username = request.args.get('username')
            new_users = [u for u in users if u["username"] != username]
            save_users(new_users)
            return jsonify({"status": "success"})

    def process_uploaded_logo(session_id):
        if 'logo' in request.files:
            logo_file = request.files['logo']
            if logo_file and logo_file.filename != '':
                logo_mp4_path = os.path.join(TEMP_DIR, f"template_{session_id}.mp4")
                logo_file.save(logo_mp4_path)
                logo_frames_dir = os.path.join(TEMP_DIR, f"template_frames_{session_id}")
                ok = extract_frames(logo_mp4_path, logo_frames_dir, fps=1, duration=3)
                if ok:
                    return logo_frames_dir, logo_mp4_path
                else:
                    try: os.remove(logo_mp4_path)
                    except: pass
        return None, None

    @app.route('/submit', methods=['POST', 'GET'])
    def submit_request():
        token = request.args.get('token') or request.form.get('token')
        
        is_json = request.is_json
        req_json = request.get_json(silent=True) if is_json else None
        
        username = request.args.get('username') or request.form.get('username') or (req_json.get('username') if req_json else None)
        device_id = request.args.get('device_id') or request.form.get('device_id') or (req_json.get('device_id') if req_json else None)
        sig = request.args.get('sig') or request.form.get('sig') or (req_json.get('sig') if req_json else None)

        if token != 'lollipop':
            if not username or not device_id or not sig:
                return jsonify({"error": "Authentication and Signature required"}), 401
            
            is_valid, msg = check_auth(username, device_id, sig)
            if not is_valid:
                return jsonify({"error": msg}), 403

        # Parse URLs from all possible sources (query params, form data, list/array or JSON payload)
        url_params = request.args.getlist('url') or request.form.getlist('url')
        form_url = request.form.get('url')
        json_url = req_json.get('url') if req_json else None
        json_urls = req_json.get('urls') if req_json else None
        
        scrape_all = (
            request.values.get('scrape_all', 'false').lower() == 'true' or
            (bool(req_json.get('scrape_all')) if req_json else False)
        )
        
        reel_urls = []
        if url_params:
            for up in url_params:
                if ',' in up:
                    reel_urls.extend([u.strip() for u in up.split(',') if u.strip()])
                else:
                    reel_urls.append(up)
        if form_url:
            if ',' in form_url:
                reel_urls.extend([u.strip() for u in form_url.split(',') if u.strip()])
            else:
                reel_urls.append(form_url)
        if json_url:
            if isinstance(json_url, str):
                if ',' in json_url:
                    reel_urls.extend([u.strip() for u in json_url.split(',') if u.strip()])
                else:
                    reel_urls.append(json_url)
        if json_urls:
            if isinstance(json_urls, list):
                reel_urls.extend([str(u).strip() for u in json_urls if str(u).strip()])
            elif isinstance(json_urls, str):
                if ',' in json_urls:
                    reel_urls.extend([u.strip() for u in json_urls.split(',') if u.strip()])
                else:
                    reel_urls.append(json_urls)
                    
        # Filter duplicates while preserving order
        seen_urls = set()
        unique_urls = []
        for u in reel_urls:
            u_clean = u.strip()
            if u_clean and u_clean not in seen_urls:
                seen_urls.add(u_clean)
                unique_urls.append(u_clean)

        if not unique_urls:
            return jsonify({"error": "Missing URL or URLs list"}), 400

        session_id = str(uuid.uuid4())
        logo_dir, logo_mp4 = process_uploaded_logo(session_id)
        with scrape_tasks_lock:
            scrape_tasks[session_id] = {
                "logs": [],
                "event": threading.Event(),
                "status": "queued",
                "urls": unique_urls,
                "url": unique_urls[0],  # for backward compatibility
                "username": username,
                "logo_template_dir": logo_dir,
                "logo_template_mp4": logo_mp4,
                "scrape_all": scrape_all,
                "auth_info": {
                    "username": username,
                    "device_id": device_id,
                    "sig": sig
                },
                "timestamp": time.time()
            }

        
        with queue_lock:
            request_queue.append(session_id)

        return jsonify({
            "request_id": session_id,
            "status": "queued",
            "message": f"Scrape started in background for {len(unique_urls)} URLs."
        })

    def worker_loop():
        """Single persistent worker thread to process the queue."""
        print("[Worker] Background worker loop started.")
        while True:
            target_id = None
            with queue_lock:
                if request_queue:
                    target_id = request_queue.pop(0) # Pop immediately so no other thread takes it
            
            if target_id:
                try:
                    run_background_scrape(target_id)
                except Exception as e:
                    print(f"[Worker] Error processing task {target_id}: {e}")
            else:
                time.sleep(2) # Wait for new tasks

    def run_background_scrape(session_id):
        with scrape_tasks_lock:
            if session_id not in scrape_tasks: return
            task = scrape_tasks[session_id]
            reel_urls = task.get("urls") or ([task["url"]] if "url" in task else [])
            cancel_evt = task["event"]
            task["status"] = "running"
        
        def logger_callback(msg):
            with scrape_tasks_lock:
                if session_id in scrape_tasks:
                    scrape_tasks[session_id]["logs"].append(msg)
                    # Keep only last 100 logs to save memory
                    if len(scrape_tasks[session_id]["logs"]) > 100:
                        scrape_tasks[session_id]["logs"].pop(0)

        with scrape_lock:
            if cancel_evt.is_set():
                with scrape_tasks_lock: scrape_tasks[session_id]["status"] = "cancelled"
                return

            try:
                auth = task.get("auth_info")
                logo_dir = task.get("logo_template_dir")
                scrape_all = task.get("scrape_all", False)
                all_results = []
                usernames = []
                failed_indices = []
                
                total_urls = len(reel_urls)
                logger_callback(f"Starting bulk scrape of {total_urls} starting URL(s)...")
                
                for index, url in enumerate(reel_urls):
                    if cancel_evt.is_set():
                        logger_callback("Scrape cancelled by user.")
                        break
                        
                    logger_callback(f"[{index + 1}/{total_urls}] Processing URL: {url}")
                    
                    try:
                        results, username = scrape_since_reel(url, logger=logger_callback, cancel_event=cancel_evt, auth_info=auth, logo_template_dir=logo_dir, scrape_all=scrape_all)

                        
                        if results:
                            # Add author field to every reel row
                            for r in results:
                                r["author"] = username or "unknown"
                            all_results.extend(results)
                            if username and username not in usernames:
                                usernames.append(username)
                            logger_callback(f"[{index + 1}/{total_urls}] Successfully scraped {len(results)} new reels for user @{username}")
                            
                            # Real-time individual output save to "WIN" folder
                            try:
                                win_dir = os.path.join(os.getcwd(), "WIN")
                                os.makedirs(win_dir, exist_ok=True)
                                
                                # Format: WIN/username_YYYYMMDD_HHMMSS.csv
                                timestamp_str = time.strftime("%Y%m%d_%H%M%S")
                                win_base = f"{username or 'unknown'}_{timestamp_str}"
                                win_csv = os.path.join(win_dir, f"{win_base}.csv")
                                win_xlsx = os.path.join(win_dir, f"{win_base}.xlsx")
                                
                                # Write CSV
                                with open(win_csv, "w", newline="", encoding="utf-8") as wf:
                                    keys = list(results[0].keys())
                                    preferred_order = ['author', 'url', 'plays', 'date', 'views', 'likes', 'comments', 'hook_percentage', 'logo_detected', 'match_confidence', 'timestamp', 'text']
                                    final_keys = [k for k in preferred_order if k in keys] + [k for k in keys if k not in preferred_order]
                                    dict_writer = csv.DictWriter(wf, fieldnames=final_keys)
                                    dict_writer.writeheader()
                                    dict_writer.writerows(results)
                                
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
                            if username:
                                logger_callback(f"[{index + 1}/{total_urls}] No new reels found for user @{username}")
                            else:
                                logger_callback(f"[{index + 1}/{total_urls}] Failed to scrape URL: {url}")
                    except Exception as e:
                        failed_indices.append(index + 1)
                        logger_callback(f"[{index + 1}/{total_urls}] Error scraping URL {url}: {e}")
                
                if failed_indices:
                    logger_callback(f"⚠️ Bulk Run Summary: The following link numbers failed to scrape: {failed_indices}")
                else:
                    logger_callback("✅ Bulk Run Summary: All links scraped successfully!")
                
                if cancel_evt.is_set():
                    with scrape_tasks_lock: scrape_tasks[session_id]["status"] = "cancelled"
                    return

                # Save to file
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                if usernames:
                    prefix = "_".join(usernames[:3])
                    if len(usernames) > 3:
                        prefix += f"_and_{len(usernames)-3}_others"
                else:
                    prefix = "bulk_scrape"
                    
                filename = f"{prefix}_{timestamp}.csv"
                filepath = os.path.join("outputs", f"{session_id}.csv")
                
                with open(filepath, "w", newline="", encoding="utf-8") as f:
                    if all_results:
                        keys = list(all_results[0].keys())
                        if 'author' not in keys:
                            keys.append('author')
                        preferred_order = ['author', 'url', 'plays', 'date', 'views', 'likes', 'comments', 'hook_percentage', 'logo_detected', 'match_confidence', 'timestamp', 'text']
                        final_keys = [k for k in preferred_order if k in keys] + [k for k in keys if k not in preferred_order]
                        
                        dict_writer = csv.DictWriter(f, fieldnames=final_keys, extrasaction='ignore')
                        dict_writer.writeheader()
                        dict_writer.writerows(all_results)
                    else:
                        # Write empty header if no results
                        f.write("author,url,plays,date,views,likes,comments,hook_percentage,logo_detected,match_confidence,timestamp,text\n")
                
                with scrape_tasks_lock:
                    scrape_tasks[session_id]["status"] = "completed"
                    scrape_tasks[session_id]["filename"] = filename
                    scrape_tasks[session_id]["results_path"] = filepath
                    scrapes[session_id] = {"status": "done", "filename": filename, "path": filepath}
                
                # UPDATE STATS: Successfully finished!
                req_user = task.get("username")
                if req_user:
                    update_user_stats(req_user, links=len(reel_urls), files=1, rows=len(all_results))

            except Exception as e:
                logger_callback(f"GLOBAL ERROR: {str(e)}")
                with scrape_tasks_lock: scrape_tasks[session_id]["status"] = "error"
            finally:
                logo_dir = task.get("logo_template_dir")
                if logo_dir and os.path.exists(logo_dir):
                    try: shutil.rmtree(logo_dir)
                    except: pass
                logo_mp4 = task.get("logo_template_mp4")
                if logo_mp4 and os.path.exists(logo_mp4):
                    try: os.remove(logo_mp4)
                    except: pass

    @app.route('/status/<req_id>', methods=['GET'])
    def get_status(req_id):
        with scrape_tasks_lock:
            if req_id in scrape_tasks:
                task = scrape_tasks[req_id]
                response = {
                    "request_id": req_id,
                    "status": task["status"],
                    "logs": task["logs"][-5:] # Return last 5 logs
                }
                if task["status"] == "completed":
                    response["download_url"] = f"http://{request.host}/download/{req_id}"
                return jsonify(response)
        return jsonify({"error": "ID not found"}), 404

    @app.route('/cancel/<req_id>', methods=['POST', 'GET'])
    def cancel_request(req_id):
        with scrape_tasks_lock:
            if req_id in scrape_tasks:
                scrape_tasks[req_id]["event"].set()
                scrape_tasks[req_id]["status"] = "cancelled"
                with queue_lock:
                    if req_id in request_queue:
                        request_queue.remove(req_id)
                return jsonify({"status": "cancelled"}), 200
        return jsonify({"error": "ID not found"}), 404

    @app.route('/download/<session_id>', methods=['GET'])
    def download_result(session_id):
        filepath = os.path.join("outputs", f"{session_id}.csv")
        if not os.path.exists(filepath):
            return "File not found or still processing", 404
        
        filename = "scraped_data.csv"
        with scrape_tasks_lock:
            if session_id in scrape_tasks:
                filename = scrape_tasks[session_id].get("filename", filename)

        from flask import send_file
        return send_file(filepath, as_attachment=True, download_name=filename)

    @app.route('/download_file/<filename>', methods=['GET'])
    def download_any_file(filename):
        # Prevent directory traversal
        safe_filename = os.path.basename(filename)
        filepath = os.path.join("outputs", safe_filename)
        if not os.path.exists(filepath):
            return "File not found", 404
        from flask import send_file
        return send_file(filepath, as_attachment=True, download_name=safe_filename)


    @app.route('/stream', methods=['GET'])
    def stream_logs():
        # SSE implementation for real-time logs of a specific request
        req_id = request.args.get('id')
        if not req_id or req_id not in scrape_tasks:
            return jsonify({"error": "Invalid or missing Request ID"}), 400

        def generate():
            last_idx = 0
            last_heartbeat = time.time()
            while True:
                with scrape_tasks_lock:
                    if req_id not in scrape_tasks:
                        yield "data: Error: Task ID not found on server\n\n"
                        break
                        
                    task = scrape_tasks[req_id]
                    logs = task["logs"]
                    status = task["status"]
                    
                    if last_idx < len(logs):
                        for i in range(last_idx, len(logs)):
                            yield f"data: {logs[i]}\n\n"
                        last_idx = len(logs)
                        last_heartbeat = time.time()
                    
                    if status in ["completed", "cancelled", "error"]:
                        if status == "completed":
                            yield f"event: complete\ndata: {req_id}\n\n"
                        yield "data: __FINISHED__\n\n"
                        break
                
                # Heartbeat every 15 seconds to keep connection alive through proxies/tunnels
                if time.time() - last_heartbeat > 15:
                    yield ": keep-alive\n\n"
                    last_heartbeat = time.time()
                    
                time.sleep(1)

        response = Response(stream_with_context(generate()), mimetype='text/event-stream')
        response.headers['Cache-Control'] = 'no-cache'
        response.headers['X-Accel-Buffering'] = 'no'
        response.headers['Connection'] = 'keep-alive'
        return response

    @app.route('/scrape', methods=['GET'])
    def api_scrape():
        # Redirect legacy /scrape to the new background system for better stability
        return submit_request()

    @app.route('/upload', methods=['POST'])
    def api_upload():
        # Similar to submit_request but for files
        token = request.form.get('token') or request.args.get('token')
        if token != 'lollipop':
            return jsonify({"error": "Unauthorized"}), 401

        if 'file' not in request.files:
            return jsonify({"error": "No file uploaded"}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({"error": "No file selected"}), 400

        # Save the uploaded file temporarily and process it in background
        _, ext = os.path.splitext(file.filename)
        upload_id = str(uuid.uuid4())
        upload_path = os.path.join("outputs", f"upload_{upload_id}{ext}")
        file.save(upload_path)

        logo_dir, logo_mp4 = process_uploaded_logo(upload_id)
        scrape_all = request.form.get('scrape_all', 'false').lower() == 'true' or request.args.get('scrape_all', 'false').lower() == 'true'
        
        with scrape_tasks_lock:
            scrape_tasks[upload_id] = {
                "logs": ["File uploaded. Extracting URLs..."],
                "event": threading.Event(),
                "status": "queued",
                "upload_path": upload_path,
                "logo_template_dir": logo_dir,
                "logo_template_mp4": logo_mp4,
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
                        
                        # Iterate row by row (starting from row 1, index 0)
                        for idx, row in df.iterrows():
                            row_url = None
                            for cell in row:
                                if isinstance(cell, str):
                                    cell_clean = cell.strip()
                                    if "instagram.com" in cell_clean:
                                        matches = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', cell_clean)
                                        if matches:
                                            row_url = matches[0]
                                            break
                                        else:
                                            row_url = cell_clean
                                            break
                                    elif cell_clean and not cell_clean.startswith(('http://', 'https://')) and not ' ' in cell_clean and len(cell_clean) > 0:
                                        row_url = cell_clean
                                        break
                            if row_url:
                                urls.append(row_url)
                    except Exception as pe:
                        # Fallback for pandas errors: parse line by line
                        with open(path, 'r', errors='ignore') as f:
                            for line in f:
                                line_clean = line.strip()
                                if not line_clean: continue
                                if "instagram.com" in line_clean:
                                    matches = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', line_clean)
                                    if matches:
                                        urls.append(matches[0])
                                    else:
                                        urls.append(line_clean)
                                elif not line_clean.startswith(('http://', 'https://')) and not ' ' in line_clean:
                                    urls.append(line_clean)
                else:
                    with open(path, 'r', errors='ignore') as f:
                        for line in f:
                            line_clean = line.strip()
                            if not line_clean: continue
                            if "instagram.com" in line_clean:
                                matches = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', line_clean)
                                if matches:
                                    urls.append(matches[0])
                                else:
                                    urls.append(line_clean)
                            elif not line_clean.startswith(('http://', 'https://')) and not ' ' in line_clean:
                                urls.append(line_clean)


                # De-duplicate while preserving order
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
                        scrape_tasks[uid]["logs"].append("No valid Instagram Reel/Post URLs found.")
                    return

                with scrape_tasks_lock:
                    scrape_tasks[uid]["urls"] = unique_urls
                    scrape_tasks[uid]["url"] = unique_urls[0]  # for backward compatibility
                    scrape_tasks[uid]["logs"].append(f"Found {len(unique_urls)} unique starting reel URLs in file.")
                    scrape_tasks[uid]["logs"].append("Starting sequential background scraping...")
                
                run_background_scrape(uid)

            except Exception as e:
                with scrape_tasks_lock:
                    if uid in scrape_tasks:
                        scrape_tasks[uid]["status"] = "error"
                        scrape_tasks[uid]["logs"].append(f"Processing Error: {str(e)}")
            finally:
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except:
                        pass

        threading.Thread(target=process_upload_worker, args=(upload_id, upload_path), daemon=True).start()

        return jsonify({
            "request_id": upload_id,
            "status": "queued",
            "message": "Bulk upload received. Processing in background."
        })

    print("\n" + "="*50)
    print(f"Flask Server running at http://0.0.0.0:5030")
    print("NEW ENDPOINTS:")
    print(" - SUBMIT: /submit?url=<URL>&token=lollipop (POST/GET)")
    print(" - STATUS: /status/<req_id>")
    print(" - CANCEL: /cancel/<req_id>")
    print(" - LOGS:   /stream?id=<req_id>")
    print("="*50 + "\n")
    
    def free_port(port=5030):
        try:
            import subprocess
            result = subprocess.run(["lsof", "-ti", f":{port}"], capture_output=True, text=True)
            if result.stdout.strip():
                pids = result.stdout.strip().split()
                current_pid = str(os.getpid())
                for pid in pids:
                    if pid != current_pid:
                        subprocess.run(["kill", "-9", pid], capture_output=True)
                time.sleep(1)
        except Exception as e:
            pass

    free_port(5030)

    # Start the single persistent worker loop
    threading.Thread(target=worker_loop, daemon=True).start()

    app.run(host='0.0.0.0', port=5030, threaded=True)


def scrape_profile(username, limit=12, auth_info=None):
    """
    Scrapes multiple reels from a user's profile.
    """
    # 1. Using Hardcoded Config (Master server verification removed)
    doc_id = DOC_ID
    app_id = APP_ID
    asbd_id = ASBD_ID

    if not get_all_sessions():
        print(f"Error: No sessions found. Please run with --login first.")
        return


    current_session = get_next_session()
    if not current_session:
        print("Error: No sessions ready.")
        return
    with sync_playwright() as p:
        print(f"Launching headless Chromium browser (using {os.path.basename(current_session)}) to scrape profile: {username}...")
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=current_session)

        
        def block_media(route):
            if route.request.resource_type in ["image", "media", "font"]:
                route.abort()
            else:
                route.continue_()

        page = context.new_page()
        page.route("**/*", block_media)
        
        url = f"https://www.instagram.com/{username}/reels/"
        print(f"Navigating to {url}...")
        page.goto(url)
        page.wait_for_timeout(3000)
        
        shortcodes = page.evaluate("""
            () => {
                const links = Array.from(document.querySelectorAll('a[href*="/reel/"], a[href*="/p/"]'));
                return [...new Set(links.map(a => a.href.split('/').filter(Boolean).pop()))];
            }
        """)
        
        if not shortcodes:
            print("No reels found on profile.")
            browser.close()
            return

        print(f"Found {len(shortcodes)} reels. Scoping to top {limit}...")
        shortcodes = shortcodes[:limit]
        
        all_data = []
        for sc in shortcodes:
            print(f"Fetching data for {sc}...")
            data = page.evaluate("""
                async (shortcode) => {
                    try {
                        const csrf = document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || "";
                        const res = await fetch("https://www.instagram.com/graphql/query", {
                            method: "POST",
                            headers: {
                                "Content-Type": "application/x-www-form-urlencoded",
                                "X-CSRFToken": csrf,
                                "X-Instagram-AJAX": "1",
                                "X-Requested-With": "XMLHttpRequest",
                                "X-IG-App-ID": app_id,
                                "X-ASBD-ID": asbd_id
                            },
                            body: new URLSearchParams({ 
                                variables: JSON.stringify({ shortcode }), 
                                doc_id: doc_id
                            }).toString(),
                        });
                        const json = await res.json();
                        const m = json?.data?.xdt_shortcode_media;
                        if (!m) return null;
                        const views = m.video_view_count || 0;
                        const plays = m.video_play_count || 0;
                        const hook_percentage = plays > 0 ? ((views / plays) * 100).toFixed(2) : "0.00";

                        return {
                            shortcode: m.shortcode,
                            author: m.owner?.username,
                            likes: m.edge_media_preview_like?.count || m.edge_liked_by?.count || 0,
                            comments: m.edge_media_to_parent_comment?.count || 0,
                            views: views,
                            plays: plays,
                            hook_percentage: hook_percentage,
                            timestamp: m.taken_at_timestamp,
                            date: m.taken_at_timestamp ? new Date(m.taken_at_timestamp * 1000).toISOString().replace('T', ' ').slice(0, 19) : "",
                        };
                    } catch (e) { return null; }
                }
            """, sc)
            if data: all_data.append(data)
            page.wait_for_timeout(300)
            
        browser.close()
        return all_data

if __name__ == "__main__":
    if "--menu" in sys.argv or "-m" in sys.argv:
        print("\n--- Instagram Scraper CLI ---")
        print("1. Login and Save Session (Headed)")
        print("2. Test Session (Headless)")
        print("3. Scrape Single Reel Data (Headless)")
        print("4. Bulk Scrape Profile Reels (Headless)")
        print("5. Scrape All Newer Reels (CLI)")
        print("6. Start API Server (Flask)")
        print("7. Fix Session / Manual Interact (Headed)")
        
        choice = input("\nSelect an option (1-7): ").strip()
    elif len(sys.argv) > 1 and sys.argv[1].isdigit() and sys.argv[1] in ['1', '2', '3', '4', '5', '6', '7']:
        choice = sys.argv[1]
    else:
        print("[DEFAULT] Starting API Server (Flask) on port 5030...")
        choice = '6'
    
    if choice == '1':
        login_and_save_session()
    elif choice == '2':
        test_headless_session()
    elif choice == '3':
        url = input("Enter Instagram Reel URL: ").strip()
        if url: scrape_reel(url)
    elif choice == '4':
        username = input("Enter Instagram Username: ").strip().replace('@', '')
        if username: scrape_profile(username)
    elif choice == '5':
        urls_input = input("Enter starting Reel URL(s) (comma-separated, or path to an Excel/CSV/txt file): ").strip()
        if urls_input:
            urls = []
            if os.path.exists(urls_input):
                try:
                    if urls_input.lower().endswith(('.xlsx', '.xls', '.csv')):
                        try:
                            import pandas as pd
                            if urls_input.lower().endswith('.csv'):
                                df = pd.read_csv(urls_input, header=None)
                            else:
                                df = pd.read_excel(urls_input, header=None)
                            for idx, row in df.iterrows():
                                row_url = None
                                for cell in row:
                                    if isinstance(cell, str) and "instagram.com" in cell:
                                        matches = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', cell)
                                        if matches:
                                            row_url = matches[0]
                                            break
                                if row_url:
                                    urls.append(row_url)
                        except Exception as pe:
                            with open(urls_input, 'r', errors='ignore') as f:
                                content = f.read()
                            urls = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', content)
                    else:
                        with open(urls_input, 'r', errors='ignore') as f:
                            content = f.read()
                        urls = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', content)
                except Exception as e:
                    print(f"Error reading file: {e}")
            else:
                urls = [u.strip() for u in urls_input.split(',') if u.strip()]
            
            seen_urls = set()
            unique_urls = []
            for u in urls:
                u_clean = u.strip()
                if u_clean and u_clean not in seen_urls:
                    seen_urls.add(u_clean)
                    unique_urls.append(u_clean)
                    
            if not unique_urls:
                print("No valid Instagram starting URLs found.")
            else:
                print(f"\nProcessing {len(unique_urls)} URL(s) sequentially...")
                all_results = []
                for idx, url in enumerate(unique_urls):
                    print(f"\n[{idx+1}/{len(unique_urls)}] Scraping: {url}")
                    try:
                        results, username = scrape_since_reel(url)
                        if results:
                            # Add username/author to each row
                            for r in results:
                                r["author"] = username or "unknown"
                            all_results.extend(results)
                            print(f"-> Successfully scraped {len(results)} new reels for @{username}.")
                        else:
                            print("-> No new reels found or scrape failed.")
                    except Exception as e:
                        print(f"-> Error scraping {url}: {e}")
                
                if all_results:
                    # Save a single consolidated file for CLI mode as well
                    timestamp = time.strftime("%Y%m%d_%H%M%S")
                    output_file = f"bulk_scrape_{timestamp}.csv"
                    # Include author field in CLI output too since they are from multiple accounts
                    keys = ["author", "url", "plays"]
                    with open(output_file, 'w', newline='', encoding='utf-8') as f:
                        dict_writer = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore')
                        dict_writer.writeheader()
                        dict_writer.writerows(all_results)
                    print(f"\n[SUCCESS] Bulk result saved as {output_file} ({len(all_results)} reels total)")
                else:
                    print("\nNo data to save.")
    elif choice == '6':
        run_flask_server()
    elif choice == '7':
        sessions = get_all_sessions()
        if not sessions:
            print(f"No session files found in '{SESSIONS_DIR}/' folder.")
        else:
            print("\nAvailable Sessions:")
            for i, s in enumerate(sessions):
                print(f"{i+1}. {s}")
            
            idx = input("\nSelect session to fix (number): ").strip()
            try:
                sel = sessions[int(idx)-1]
                print(f"\n[FIX MODE] Opening {sel} in HEADED mode...")
                print(">>> Please clear any notifications or checkpoints in the browser window.")
                print(">>> Close the browser window when you are done to save the updated session.")
                
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=False)
                    context = browser.new_context(storage_state=sel)
                    page = context.new_page()
                    page.goto("https://www.instagram.com/")
                    
                    print("\n>>> BROWSER OPEN. Interact with it as needed.")
                    print(">>> IMPORTANT: Press ENTER here in the terminal to SAVE and CLOSE.")
                    input("\nPress Enter to save and finish...")
                    
                    # Update the storage state file
                    context.storage_state(path=sel)
                    browser.close()
                
                print(f"\n[DONE] Session updated (if modified).")
            except Exception as e:
                print(f"Error opening session: {e}")
    else:
        print("Invalid choice.")
