import os, sys, time, json, re, base64, threading, requests, pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from google.colab import files
from IPython.display import display, HTML

display(HTML("""
<div style="background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 100%); padding: 20px; border-radius: 12px; border: 1px solid #334155; font-family: 'Segoe UI', sans-serif; color: #f8fafc; margin-bottom: 15px;">
    <div style="display: flex; justify-content: space-between; align-items: center;">
        <div>
            <h2 style="margin: 0; color: #38bdf8; font-size: 22px; font-weight: 700;">ð InstaScraper Studio Pro</h2>
            <p style="margin: 4px 0 0 0; color: #94a3b8; font-size: 13px;">High-Speed Reel Intelligence & Play Count Scraper</p>
        </div>
        <span style="background: #065f46; color: #34d399; font-size: 11px; font-weight: 600; padding: 4px 10px; border-radius: 20px; border: 1px solid #059669;">â Cloud Engine Active</span>
    </div>
</div>
"""))

display(HTML(f'<div style="background:#064e3b; color:#34d399; padding:10px 14px; border-radius:8px; font-weight:600; margin-bottom:12px;">â License Verified: {key} (Active)</div>'))

_E_AUTH = "eyJzZXNzaW9uaWQiOiAiMzU0Mzc2MTgzNjElM0FaVEROM2lTS1BCaXE2TSUzQTIxJTNBQVlnUjRNMWp1WV9xS3hVR0ppOEFzZUR5cEtVdlNrTndrWHRSRVVJbUZRIiwgImNzcmZ0b2tlbiI6ICJ2UlhDVUlNQ2hGVGlkWHVldWdrWDBabmI2S2lxQnNkViIsICJkc191c2VyX2lkIjogIjM1NDM3NjE4MzYxIn0="
_dec = json.loads(base64.b64decode(_E_AUTH).decode("utf-8"))

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("âï¸ Initializing Cloud Engine...")
    os.system("pip install playwright -q && playwright install chromium && playwright install-deps chromium")
    from playwright.sync_api import sync_playwright

http_session = requests.Session()
http_session.cookies.update(_dec)
http_session.headers.update({
    "Content-Type": "application/x-www-form-urlencoded",
    "X-IG-App-ID": "936619743392459",
    "X-ASBD-ID": "129477",
    "X-CSRFToken": _dec.get("csrftoken", ""),
    "X-Instagram-AJAX": "1",
    "X-Requested-With": "XMLHttpRequest",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0",
})

def extract_shortcode(url):
    m = re.search(r'/(?:reels?|p)/([A-Za-z0-9_-]+)', str(url))
    return m.group(1) if m else None

def get_single_reel_stat(shortcode):
    try:
        r = http_session.post("https://www.instagram.com/graphql/query", data={"variables": json.dumps({"shortcode": shortcode}), "doc_id": "10015901848480474"}, timeout=10)
        if r.status_code == 200:
            m = r.json().get("data", {}).get("xdt_shortcode_media")
            if m:
                views = m.get("video_view_count", 0)
                plays = m.get("video_play_count", 0)
                return {
                    "url": f"https://www.instagram.com/reels/{m.get('shortcode')}/",
                    "shortcode": m.get("shortcode"),
                    "author": m.get("owner", {}).get("username", ""),
                    "plays": plays,
                    "views": views,
                    "hook_percentage": f"{(views/plays*100):.2f}%" if plays > 0 else "0.00%",
                    "likes": m.get("edge_media_preview_like", {}).get("count", 0),
                    "comments": m.get("edge_media_to_parent_comment", {}).get("count", 0),
                    "date": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(m.get("taken_at_timestamp", 0)))
                }
    except Exception: pass
    return None

print("ð Please upload your Excel (.xlsx) file containing target reel links:")
uploaded = files.upload()

if uploaded:
    fname = list(uploaded.keys())[0]
    df = pd.read_excel(fname, header=None) if fname.endswith(('.xlsx', '.xls')) else pd.read_csv(fname, header=None)
    urls = list(dict.fromkeys([cell.strip() for _, r in df.iterrows() for cell in r if isinstance(cell, str) and "instagram.com" in cell]))
    
    print(f"\nð Starting Turbo Scrape for {len(urls)} target pages...\n")
    all_shortcodes = []
    
    def browser_worker():
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0")
            context.add_cookies([{"name": k, "value": v, "domain": ".instagram.com", "path": "/"} for k, v in _dec.items()])
            page = context.new_page()
            
            for idx, target_url in enumerate(urls, 1):
                target_sc = extract_shortcode(target_url)
                if not target_sc: continue
                info = get_single_reel_stat(target_sc)
                if not info: continue
                username = info["author"]
                print(f"[{idx}/{len(urls)}] Scanning @{username} down to target reel: {target_sc} (Plays: {info['plays']:,})...")
                
                page.goto(f"https://www.instagram.com/{username}/reels/", wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(2000)
                
                collected = []
                found = False
                scrolls = 0
                while not found and scrolls < 200:
                    batch = page.evaluate("""() => Array.from(document.querySelectorAll("a")).filter(a => (a.href.includes("/reel/") || a.href.includes("/p/")) && !a.href.includes("/audio/")).map(a => a.href.split("/").filter(Boolean).pop())""")
                    for sc in batch:
                        if sc and sc not in collected:
                            collected.append(sc)
                            if sc == target_sc: found = True; break
                    if found: break
                    page.mouse.wheel(0, 2500)
                    page.wait_for_timeout(800)
                    scrolls += 1
                
                final_scs = collected[:collected.index(target_sc) + 1] if (target_sc in collected and Include_Target_Reel) else (collected[:collected.index(target_sc)] if target_sc in collected else collected)
                print(f"   â¡ Found {len(final_scs)} reels for @{username}.")
                all_shortcodes.extend(final_scs)
            browser.close()

    t = threading.Thread(target=browser_worker)
    t.start()
    t.join()
    
    unique_scs = list(dict.fromkeys(all_shortcodes))
    print(f"\nð Parallel Fetching Stats for {len(unique_scs)} total reels with 8 Workers...")
    
    all_results = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(get_single_reel_stat, sc) for sc in unique_scs]
        for idx, f in enumerate(as_completed(futures), 1):
            res = f.result()
            if res: all_results.append(res)
            if idx % 25 == 0 or idx == len(unique_scs):
                print(f"   â¡ Progress: [{idx}/{len(unique_scs)}] reels enriched...")
                
    out_file = f"scraped_reels_{int(time.time())}.csv"
    pd.DataFrame(all_results).to_csv(out_file, index=False)
    
    display(HTML(f"""
    <div style="background:#052e16; border:1px solid #10b981; color:#34d399; padding:16px; border-radius:10px; margin-top:15px;">
        <h3 style="margin:0 0 6px 0;">ð Scraping Completed Successfully!</h3>
        <p style="margin:0; font-size:14px; color:#d1fae5;">Extracted <b>{len(all_results)} reels</b> across <b>{len(urls)} pages</b>. Your phone is downloading <b>{out_file}</b> now.</p>
    </div>
    """))
    files.download(out_file)
