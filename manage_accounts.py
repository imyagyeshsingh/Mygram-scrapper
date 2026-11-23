import os
import sys
import json
import base64
import time
from playwright.sync_api import sync_playwright

IG_SESSIONS_DIR = "sessions"
FB_SESSIONS_DIR = "facebook_sessions"
WORKER_FILE = "views_counter_worker_v2.js"

os.makedirs(IG_SESSIONS_DIR, exist_ok=True)
os.makedirs(FB_SESSIONS_DIR, exist_ok=True)

def get_ig_pool_data():
    pool = []
    for f in sorted(os.listdir(IG_SESSIONS_DIR)):
        if f.endswith(".json"):
            path = os.path.join(IG_SESSIONS_DIR, f)
            try:
                with open(path, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                    cookies = {c["name"]: c["value"] for c in data.get("cookies", [])}
                    if "sessionid" in cookies:
                        pool.append({
                            "id": f.replace(".json", ""),
                            "user_id": cookies.get("ds_user_id", ""),
                            "sessionid": cookies.get("sessionid", ""),
                            "csrftoken": cookies.get("csrftoken", "")
                        })
            except Exception as e:
                print(f"⚠️ Error reading {f}: {e}")
    return pool

def get_fb_pool_data():
    pool = []
    for f in sorted(os.listdir(FB_SESSIONS_DIR)):
        if f.endswith(".json"):
            path = os.path.join(FB_SESSIONS_DIR, f)
            try:
                with open(path, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                    fb_cookies = [
                        {"name": c["name"], "value": c["value"], "domain": ".facebook.com", "path": "/"}
                        for c in data.get("cookies", [])
                        if c["name"] in ["datr", "sb", "c_user", "fr", "xs"]
                    ]
                    if any(c["name"] == "c_user" for c in fb_cookies):
                        pool.append({
                            "id": f.replace(".json", ""),
                            "cookies": fb_cookies
                        })
            except Exception as e:
                print(f"⚠️ Error reading {f}: {e}")
    return pool

def generate_b64(data):
    return base64.b64encode(json.dumps(data).encode("utf-8")).decode("utf-8")

def update_worker_file(ig_b64, fb_b64):
    target_files = [WORKER_FILE, "delivered_py.py", "live_worker_code.py", "current_worker_payload.py"]
    updated_any = False
    import re
    for target in target_files:
        if os.path.exists(target):
            try:
                with open(target, "r", encoding="utf-8") as f:
                    content = f.read()
                content = re.sub(r'_IG_POOL = "[^"]+"', f'_IG_POOL = "{ig_b64}"', content)
                content = re.sub(r'_FB_POOL = "[^"]+"', f'_FB_POOL = "{fb_b64}"', content)
                with open(target, "w", encoding="utf-8") as f:
                    f.write(content)
                updated_any = True
            except Exception as e:
                print(f"⚠️ Error updating {target}: {e}")
    return updated_any

def list_accounts():
    ig_pool = get_ig_pool_data()
    fb_pool = get_fb_pool_data()

    print("\n" + "="*50)
    print("📸 INSTAGRAM ACTIVE ACCOUNTS (" + str(len(ig_pool)) + "):")
    print("="*50)
    if not ig_pool:
        print("  (No active Instagram accounts)")
    for acc in ig_pool:
        print(f"  • ID: {acc['id']} | User ID: {acc['user_id']} | SessionID: {acc['sessionid'][:18]}...")

    print("\n" + "="*50)
    print("📘 FACEBOOK ACTIVE ACCOUNTS (" + str(len(fb_pool)) + "):")
    print("="*50)
    if not fb_pool:
        print("  (No active Facebook accounts)")
    for acc in fb_pool:
        c_user = next((c['value'] for c in acc['cookies'] if c['name'] == 'c_user'), 'Unknown')
        print(f"  • ID: {acc['id']} | c_user (FB ID): {c_user} | Cookies: {len(acc['cookies'])}")
    print("\n")

def add_ig(target_name=None):
    if not target_name:
        existing = [f for f in os.listdir(IG_SESSIONS_DIR) if f.endswith(".json")]
        target_name = f"acc{len(existing) + 1}"
    relogin_ig(target_name)

def relogin_ig(target_name="acc1"):
    if not target_name.endswith(".json"):
        target_name += ".json"
    save_path = os.path.join(IG_SESSIONS_DIR, target_name)
    
    print("\n" + "="*60)
    print(f"🚀 OPENING CHROME FOR INSTAGRAM LOGIN ({target_name})")
    print("="*60)
    print("👉 Log into your Instagram account in the opened browser window.")
    print("👉 Complete any 2FA/security checkpoint if prompted.")
    print("👉 Once logged in, the session will be AUTO-DETECTED and saved!")
    print("="*60 + "\n")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        try:
            page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded", timeout=60000)
        except Exception:
            pass

        start_time = time.time()
        max_wait = 600  # 10 minutes
        logged_in = False

        feed_stable_ticks = 0
        while time.time() - start_time < max_wait:
            time.sleep(2)
            try:
                alive_pages = [pg for pg in context.pages if not pg.is_closed()]
                if not alive_pages:
                    # User closed the entire browser window
                    break
                page = alive_pages[-1]
                curr_url = page.url.lower()

                cookies = context.cookies()
                cookie_names = {c['name']: c['value'] for c in cookies}
                has_sessionid = bool(cookie_names.get('sessionid'))
                has_user_id = bool(cookie_names.get('ds_user_id'))

                # As soon as session cookies exist, continuously persist storage_state so progress is never lost
                if has_sessionid and has_user_id:
                    try:
                        context.storage_state(path=save_path)
                    except Exception:
                        pass

                    # Inject friendly helper banner on page if not already injected
                    try:
                        page.evaluate("""
                            () => {
                                if (!document.getElementById('agy-login-helper')) {
                                    const banner = document.createElement('div');
                                    banner.id = 'agy-login-helper';
                                    banner.style.cssText = 'position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:9999999;background:#059669;color:#ffffff;padding:10px 20px;border-radius:30px;box-shadow:0 8px 30px rgba(0,0,0,0.4);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:14px;font-weight:600;display:flex;align-items:center;gap:15px;border:2px solid #34d399;';
                                    banner.innerHTML = '<span>✅ Session Active! Finish prompts, then click:</span><button id="agy-finish-btn" style="background:#ffffff;color:#065f46;border:none;padding:6px 16px;border-radius:20px;font-weight:700;cursor:pointer;font-size:13px;box-shadow:0 2px 8px rgba(0,0,0,0.2);">Finish & Save Session</button>';
                                    document.body.appendChild(banner);
                                    document.getElementById('agy-finish-btn').onclick = (e) => {
                                        e.stopPropagation();
                                        window.__AGY_FINISHED = true;
                                    };
                                }
                            }
                        """)
                    except Exception:
                        pass

                # Check if user clicked the finish button in the browser banner
                user_clicked_finish = False
                try:
                    user_clicked_finish = page.evaluate("() => !!window.__AGY_FINISHED")
                except Exception:
                    pass

                if user_clicked_finish:
                    print(f"\n🎉 User clicked 'Finish & Save Session'!")
                    print("⏳ Finalizing session cookies and storage state...")
                    page.wait_for_timeout(2000)
                    context.storage_state(path=save_path)
                    print(f"✅ Saved Instagram session to {save_path}!")
                    logged_in = True
                    break

                # Check for intermediate/auth stages where browser should NOT close automatically
                is_auth_stage = any(sub in curr_url for sub in [
                    "login", "emailsignup", "onetap", "challenge", "checkpoint", 
                    "two_factor", "update_risky_contactpoint", "auth_platform", "consent"
                ])

                # Check if UI has reached home/feed/app
                is_on_feed = False
                has_active_dialog = False
                try:
                    is_on_feed = page.evaluate("""
                        () => {
                            const nav = document.querySelector('svg[aria-label="Home"], svg[aria-label="Direct"], svg[aria-label="Search"], svg[aria-label="Messages"], a[href*="/direct/inbox"], a[href*="/explore/"]');
                            const profile = document.querySelector('a[href^="/"][role="link"] img, a[href*="/accounts/edit/"]');
                            return !!(nav || profile);
                        }
                    """)
                    has_active_dialog = page.evaluate("""
                        () => {
                            const dialogs = document.querySelectorAll('div[role="dialog"]');
                            for (let d of dialogs) {
                                if (d.innerText && (d.innerText.includes("Save your login") || d.innerText.includes("Turn on Notifications") || d.innerText.includes("Security") || d.innerText.includes("Confirm"))) {
                                    return true;
                                }
                            }
                            return false;
                        }
                    """)
                except Exception:
                    pass

                # Only count feed stability if NOT in auth stage and NO modal dialog is blocking
                if has_sessionid and has_user_id and is_on_feed and not is_auth_stage and not has_active_dialog:
                    feed_stable_ticks += 1
                    # Require 8 consecutive checks (16 seconds) on stable feed
                    if feed_stable_ticks >= 8:
                        print(f"\n🎉 Instagram feed fully loaded & stable (User ID: {cookie_names.get('ds_user_id')})!")
                        print("⏳ Finalizing session cookies and storage state...")
                        page.wait_for_timeout(2000)
                        context.storage_state(path=save_path)
                        print(f"✅ Saved Instagram session to {save_path}!")
                        logged_in = True
                        break
                else:
                    feed_stable_ticks = 0

            except Exception as e:
                if "Target page, context or browser has been closed" in str(e):
                    break
                continue

        if not logged_in:
            try:
                cookies = context.cookies()
                cookie_names = {c['name']: c['value'] for c in cookies}
                if cookie_names.get('sessionid') and cookie_names.get('ds_user_id'):
                    context.storage_state(path=save_path)
                    print(f"\n✅ Session saved successfully to {save_path} (detected upon window close)!")
                    logged_in = True
            except Exception:
                pass

        if not logged_in:
            # Check if file was saved during the loop
            if os.path.exists(save_path) and os.path.getsize(save_path) > 100:
                try:
                    with open(save_path, "r", encoding="utf-8") as fp:
                        d = json.load(fp)
                        ck = {c["name"]: c["value"] for c in d.get("cookies", [])}
                        if ck.get("sessionid") and ck.get("ds_user_id"):
                            print(f"\n✅ Session file verified on disk: {save_path}!")
                            logged_in = True
                except Exception:
                    pass

        if not logged_in:
            print("\n❌ Login was not completed or browser was closed before login.")
            try:
                browser.close()
            except Exception:
                pass
            return False

        try:
            browser.close()
        except Exception:
            pass

    rebuild()
    return True

def batch_relogin_ig(count=9):
    print(f"\n🚀 Starting sequential Instagram login for {count} account(s) (acc1 to acc{count})...")
    for i in range(1, count + 1):
        target = f"acc{i}"
        print(f"\n" + "="*60)
        print(f"👉 Account {i} of {count}: Logging into {target}")
        print("="*60)
        success = relogin_ig(target)
        if not success:
            print(f"\n⚠️ Login for {target} was cancelled or closed.")
            break
        print(f"\n✅ {target} successfully logged in and saved!")
        if i < count:
            print("⏳ Opening next login in 2 seconds...")
            time.sleep(2)

def add_fb(target_name=None):
    if not target_name:
        existing = [f for f in os.listdir(FB_SESSIONS_DIR) if f.endswith(".json")]
        next_id = f"account{len(existing) + 1}"
        target_name = next_id
    relogin_fb(target_name)

def relogin_fb(target_name="account1"):
    if not target_name.endswith(".json"):
        target_name += ".json"
    save_path = os.path.join(FB_SESSIONS_DIR, target_name)
    
    print("\n" + "="*60)
    print(f"🚀 OPENING CHROME FOR FACEBOOK LOGIN ({target_name})")
    print("="*60)
    print("👉 Log into your Facebook account in the opened browser window.")
    print("👉 Once logged in, the session will be AUTO-DETECTED and saved!")
    print("="*60 + "\n")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0"
        )
        page = context.new_page()
        try:
            page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=60000)
        except Exception:
            pass

        start_time = time.time()
        max_wait = 600  # 10 minutes
        logged_in = False
        feed_stable_ticks = 0

        while time.time() - start_time < max_wait:
            time.sleep(2)
            try:
                alive_pages = [pg for pg in context.pages if not pg.is_closed()]
                if not alive_pages:
                    break
                page = alive_pages[-1]

                cookies = context.cookies()
                cookie_names = {c['name'] for c in cookies}
                has_c_user = 'c_user' in cookie_names
                has_xs = 'xs' in cookie_names

                curr_url = page.url.lower()
                is_checkpoint = any(kw in curr_url for kw in ["checkpoint", "two_step_verification", "login", "recover"])

                # As soon as session cookies exist, continuously persist storage_state so progress is never lost
                if has_c_user and has_xs:
                    try:
                        context.storage_state(path=save_path)
                    except Exception:
                        pass

                    # Inject friendly helper banner on page if not already injected
                    try:
                        banner_msg = "⚠️ Checkpoint/Verification Detected! Complete prompts, then click:" if is_checkpoint else "✅ Facebook Login Active! When ready, click:"
                        banner_bg = "#d97706" if is_checkpoint else "#1877f2"
                        banner_border = "#f59e0b" if is_checkpoint else "#60a5fa"
                        page.evaluate(f"""
                            () => {{
                                let banner = document.getElementById('agy-login-helper');
                                if (!banner) {{
                                    banner = document.createElement('div');
                                    banner.id = 'agy-login-helper';
                                    banner.style.cssText = 'position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:9999999;background:{banner_bg};color:#ffffff;padding:10px 20px;border-radius:30px;box-shadow:0 8px 30px rgba(0,0,0,0.4);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:14px;font-weight:600;display:flex;align-items:center;gap:15px;border:2px solid {banner_border};';
                                    banner.innerHTML = '<span>{banner_msg}</span><button id="agy-finish-btn" style="background:#ffffff;color:{banner_bg};border:none;padding:6px 16px;border-radius:20px;font-weight:700;cursor:pointer;font-size:13px;box-shadow:0 2px 8px rgba(0,0,0,0.2);">Finish & Save Session</button>';
                                    document.body.appendChild(banner);
                                    document.getElementById('agy-finish-btn').onclick = (e) => {{
                                        e.stopPropagation();
                                        window.__AGY_FINISHED = true;
                                    }};
                                }}
                            }}
                        """)
                    except Exception:
                        pass

                # Check if user clicked the finish button in the browser banner
                user_clicked_finish = False
                try:
                    user_clicked_finish = page.evaluate("() => !!window.__AGY_FINISHED")
                except Exception:
                    pass

                if user_clicked_finish:
                    print(f"\n🎉 User clicked 'Finish & Save Session'!")
                    print("⏳ Finalizing session cookies and storage state...")
                    page.wait_for_timeout(2000)
                    context.storage_state(path=save_path)
                    print(f"✅ Saved Facebook session to {save_path}!")
                    logged_in = True
                    break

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

                if (has_c_user and has_xs and is_on_feed and not is_checkpoint):
                    feed_stable_ticks += 1
                    if feed_stable_ticks >= 4:
                        print("\n🎉 Facebook feed fully loaded & stable!")
                        print("⏳ Finalizing cookies...")
                        page.wait_for_timeout(2000)
                        context.storage_state(path=save_path)
                        print(f"✅ Saved Facebook session to {save_path}!")
                        logged_in = True
                        break
                else:
                    feed_stable_ticks = 0
            except Exception as e:
                if "Target page, context or browser has been closed" in str(e):
                    break
                continue

        if not logged_in:
            try:
                cookies = context.cookies()
                if 'c_user' in {c['name'] for c in cookies}:
                    context.storage_state(path=save_path)
                    print(f"\n✅ Session saved successfully to {save_path} (detected upon window close)!")
                    logged_in = True
            except Exception:
                pass

        if not logged_in:
            if os.path.exists(save_path) and os.path.getsize(save_path) > 100:
                try:
                    with open(save_path, "r", encoding="utf-8") as fp:
                        d = json.load(fp)
                        ck = {c["name"]: c["value"] for c in d.get("cookies", [])}
                        if ck.get("c_user"):
                            print(f"\n✅ Session file verified on disk: {save_path}!")
                            logged_in = True
                except Exception:
                    pass

        if not logged_in:
            print("\n❌ Login was not completed or browser was closed before login.")
            try:
                browser.close()
            except Exception:
                pass
            return False

        try:
            browser.close()
        except Exception:
            pass

    rebuild()
    return True

def batch_relogin_fb(count=2, start=1):
    end = start + count - 1
    print(f"\n🚀 Starting sequential Facebook login for {count} account(s) (account{start} to account{end})...")
    for i in range(start, end + 1):
        target = f"account{i}"
        print(f"\n" + "="*60)
        print(f"👉 Account {i} (target: {target})")
        print("="*60)
        success = relogin_fb(target)
        if not success:
            print(f"\n⚠️ Login for {target} was cancelled or closed.")
            break
        print(f"\n✅ {target} successfully logged in and saved!")
        if i < end:
            print("⏳ Opening next login in 2 seconds...")
            time.sleep(2)

def add_more_fb(count=1):
    existing = [f for f in os.listdir(FB_SESSIONS_DIR) if f.endswith(".json")]
    start = len(existing) + 1
    batch_relogin_fb(count=count, start=start)

def delete_all_ig(backup=True):
    existing = [f for f in sorted(os.listdir(IG_SESSIONS_DIR)) if f.endswith(".json")]
    if not existing:
        print("\nℹ️ No Instagram session files found in sessions/ folder.")
    else:
        if backup:
            backup_dir = f"sessions_flagged_backup_{time.strftime('%Y%m%d_%H%M%S')}"
            os.makedirs(backup_dir, exist_ok=True)
            import shutil
            for f in existing:
                shutil.copy2(os.path.join(IG_SESSIONS_DIR, f), os.path.join(backup_dir, f))
            print(f"\n📦 Backed up {len(existing)} flagged Instagram sessions to '{backup_dir}/'")

        for f in existing:
            p = os.path.join(IG_SESSIONS_DIR, f)
            os.remove(p)
            print(f"🗑️ Deleted Instagram session file: {p}")

    if os.path.exists("session_status.json"):
        try:
            os.remove("session_status.json")
            print("🗑️ Removed session_status.json")
        except Exception:
            pass

    rebuild()

def delete_ig(acc_id):
    if not acc_id.endswith(".json"):
        acc_id += ".json"
    path = os.path.join(IG_SESSIONS_DIR, acc_id)
    if os.path.exists(path):
        os.remove(path)
        print(f"🗑️ Deleted Instagram account file: {path}")
        rebuild()
    else:
        print(f"❌ Account file not found: {path}")

def delete_fb(acc_id):
    if not acc_id.endswith(".json"):
        acc_id += ".json"
    path = os.path.join(FB_SESSIONS_DIR, acc_id)
    if os.path.exists(path):
        os.remove(path)
        print(f"🗑️ Deleted Facebook account file: {path}")
        rebuild()
    else:
        print(f"❌ Account file not found: {path}")

def delete_all_fb(backup=True):
    existing = [f for f in sorted(os.listdir(FB_SESSIONS_DIR)) if f.endswith(".json")]
    if not existing:
        print("\nℹ️ No Facebook session files found in facebook_sessions/ folder.")
    else:
        if backup:
            backup_dir = f"facebook_sessions_backup_{time.strftime('%Y%m%d_%H%M%S')}"
            os.makedirs(backup_dir, exist_ok=True)
            import shutil
            for f in existing:
                shutil.copy2(os.path.join(FB_SESSIONS_DIR, f), os.path.join(backup_dir, f))
            print(f"\n📦 Backed up {len(existing)} flagged Facebook sessions to '{backup_dir}/'")

        for f in existing:
            p = os.path.join(FB_SESSIONS_DIR, f)
            os.remove(p)
            print(f"🗑️ Deleted Facebook session file: {p}")

    rebuild()

def rebuild():
    ig_pool = get_ig_pool_data()
    fb_pool = get_fb_pool_data()
    
    ig_b64 = generate_b64(ig_pool)
    fb_b64 = generate_b64(fb_pool)
    
    with open("pool_5accs_b64.txt", "w") as f:
        f.write(ig_b64)
    with open("fb_pool_b64.txt", "w") as f:
        f.write(fb_b64)
        
    updated = update_worker_file(ig_b64, fb_b64)
    
    print("\n" + "="*60)
    print(f"🎉 POOLS REBUILT SUCCESSFULLY!")
    print(f"• Active Instagram Accounts : {len(ig_pool)}")
    print(f"• Active Facebook Accounts  : {len(fb_pool)}")
    if updated:
        print(f"• Updated Worker File      : {WORKER_FILE} (Ready to deploy!)")
    print("="*60 + "\n")
    print("📋 Here are the new base64 strings if you want to paste them manually:")
    print(f"\n_IG_POOL = \"{ig_b64}\"\n")
    print(f"\n_FB_POOL = \"{fb_b64}\"\n")

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] == "list":
        list_accounts()
    elif args[0] == "add-ig":
        target = args[1] if len(args) > 1 else None
        add_ig(target)
    elif args[0] in ["relogin-ig", "login-ig"]:
        target = args[1] if len(args) > 1 else "acc1"
        relogin_ig(target)
    elif args[0] in ["batch-relogin-ig", "relogin-all-ig"]:
        count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 9
        batch_relogin_ig(count)
    elif args[0] in ["delete-all-ig", "clear-ig"]:
        delete_all_ig()
    elif args[0] in ["delete-all-fb", "clear-fb"]:
        delete_all_fb()
    elif args[0] in ["delete-all"]:
        delete_all_ig()
        delete_all_fb()
    elif args[0] == "add-fb":
        target = args[1] if len(args) > 1 else None
        add_fb(target)
    elif args[0] in ["add-more-fb", "add-fb-batch"]:
        count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
        add_more_fb(count)
    elif args[0] in ["relogin-fb", "login-fb"]:
        target = args[1] if len(args) > 1 else "account1"
        relogin_fb(target)
    elif args[0] in ["batch-relogin-fb", "relogin-all-fb"]:
        count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 2
        batch_relogin_fb(count)
    elif args[0] == "delete-ig" and len(args) > 1:
        delete_ig(args[1])
    elif args[0] == "delete-fb" and len(args) > 1:
        delete_fb(args[1])
    elif args[0] == "build":
        rebuild()
    else:
        print("Usage:")
        print("  python3 manage_accounts.py list                     (List active accounts)")
        print("  python3 manage_accounts.py relogin-ig [name]        (Log into Instagram, default: acc1)")
        print("  python3 manage_accounts.py batch-relogin-ig [count] (Sequential IG login, default: 9 accounts)")
        print("  python3 manage_accounts.py add-ig [name]            (Add new Instagram account)")
        print("  python3 manage_accounts.py delete-all-ig            (Delete all flagged IG accounts & backup)")
        print("  python3 manage_accounts.py delete-ig <id>           (Delete an IG account, e.g. acc2)")
        print("  python3 manage_accounts.py relogin-fb [name]        (Log into Facebook, default: account1)")
        print("  python3 manage_accounts.py batch-relogin-fb [count] (Sequential FB login, default: 2 accounts)")
        print("  python3 manage_accounts.py add-fb [name]            (Add new Facebook account)")
        print("  python3 manage_accounts.py delete-all-fb            (Delete all flagged FB accounts & backup)")
        print("  python3 manage_accounts.py delete-fb <id>           (Delete a FB account, e.g. account1)")
        print("  python3 manage_accounts.py build                    (Recompile base64 pools from sessions/)")

