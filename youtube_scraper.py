import os
import re
import time
import urllib.parse
from playwright.sync_api import sync_playwright

def parse_views_count(text):
    """Converts YouTube views text (e.g. '150K views', '1.2M views') to an integer."""
    if not text:
        return 0
    text = text.lower().replace('views', '').replace('view', '').replace('समीक्षाएं', '').strip()
    
    multiplier = 1
    if 'k' in text:
        multiplier = 1000
        text = text.replace('k', '')
    elif 'm' in text:
        multiplier = 1000000
        text = text.replace('m', '')
    elif 'b' in text:
        multiplier = 1000000000
        text = text.replace('b', '')
    elif 'हज़ार' in text or 'हजार' in text:
        multiplier = 1000
        text = text.replace('हज़ार', '').replace('हजार', '')
    elif 'लाख' in text:
        multiplier = 100000
        text = text.replace('लाख', '')
    elif 'करोड़' in text:
        multiplier = 10000000
        text = text.replace('करोड़', '')

    try:
        # Extract numeric part
        num_str = re.sub(r'[^\d.]', '', text)
        if not num_str:
            return 0
        return int(float(num_str) * multiplier)
    except Exception:
        return 0

def scrape_youtube_shorts(target_url, logger=None, cancel_event=None):
    """
    Scrapes YouTube Shorts uploaded after the given starting Shorts link.
    """
    def log(msg):
        if logger: logger(msg)
        print(f"[YouTube Scraper] {msg}")

    def is_cancelled():
        return cancel_event and cancel_event.is_set()

    # Parse target video ID
    url_clean = target_url.strip()
    match = re.search(r'/shorts/([A-Za-z0-9_-]+)', url_clean)
    if not match:
        log("Error: Invalid starting Shorts URL. Must contain '/shorts/VIDEO_ID'.")
        return [], None
    
    target_video_id = match.group(1)
    log(f"Starting Shorts ID: {target_video_id}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        # Step 1: Navigate to the target video to find the creator channel handle
        log(f"Loading Shorts video page: {url_clean}...")
        try:
            page.goto(url_clean, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000) # Let JavaScript run to populate channel links
            
            # Extract channel handle or profile link
            # YouTube desktop details section has channel link matching /@handle or /channel/
            channel_href = page.evaluate("""
                () => {
                    const links = Array.from(document.querySelectorAll('a[href*="/@"], a[href*="/channel/"]'));
                    for (const a of links) {
                        const href = a.getAttribute('href');
                        if (href && !href.includes('/shorts') && !href.includes('/video')) {
                            return href;
                        }
                    }
                    return "";
                }
            """)
            
            if not channel_href:
                # Try fallback: parse ytInitialPlayerResponse metadata
                channel_href = page.evaluate("""
                    () => {
                        try {
                            const handle = window.ytInitialPlayerResponse?.videoDetails?.author;
                            if (handle) return '/@' + handle.replace('@', '');
                        } catch(e) {}
                        return "";
                    }
                """)

            if not channel_href:
                log("Error: Could not identify creator channel handle from Shorts page.")
                browser.close()
                return [], None
            
            # Clean handle path
            parsed_url = urllib.parse.urlparse(channel_href)
            handle_path = parsed_url.path.strip('/')
            first_segment = handle_path.split('/')[0]
            
            creator_handle = first_segment if first_segment.startswith('@') else f"@{first_segment}"
            log(f"Creator identified: {creator_handle}")
            
        except Exception as e:
            log(f"Error resolving creator handle: {e}")
            browser.close()
            return [], None

        # Step 2: Navigate to the channel's Shorts tab
        shorts_tab_url = f"https://www.youtube.com/{creator_handle}/shorts"
        log(f"Navigating to channel Shorts tab: {shorts_tab_url}")
        
        try:
            page.goto(shorts_tab_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
        except Exception as e:
            log(f"Error navigating to Shorts feed: {e}")
            browser.close()
            return [], None

        # Step 3: Scroll and collect Shorts until the target video is reached
        all_shorts = []
        seen_ids = set()
        found_target = False
        scroll_count = 0
        last_new_short_time = time.time()

        while not found_target:
            if is_cancelled():
                log("Cancellation requested. Stopping scroll.")
                break

            # Extract shorts in view
            batch = page.evaluate(r"""
                () => {
                    const links = Array.from(document.querySelectorAll('a[href*="/shorts/"]'));
                    const seen = new Set();
                    const results = [];
                    
                    for (const a of links) {
                        const href = a.getAttribute('href') || "";
                        const match = href.match(/\/shorts\/([A-Za-z0-9_-]+)/);
                        if (!match) continue;
                        const shortcode = match[1];
                        if (seen.has(shortcode)) continue;
                        seen.add(shortcode);
                        
                        let parent = a.parentElement;
                        let title = "";
                        let viewsText = "";
                        
                        for (let i = 0; i < 6 && parent; i++) {
                            if (!title) {
                                const titleEl = parent.querySelector('#video-title-link, #video-title, .shorts-lockup-title, h3');
                                if (titleEl) title = titleEl.textContent?.trim() || "";
                            }
                            if (!viewsText) {
                                const viewsEl = parent.querySelector('#metadata-line span, .shortsLockupViewModelHostOutsideMetadataSubhead, .shortsLockupViewModelHostMetadataSubhead, .shorts-lockup-views, span[aria-label*="views"]');
                                if (viewsEl) viewsText = viewsEl.textContent?.trim() || "";
                            }
                            parent = parent.parentElement;
                        }
                        
                        results.push({
                            shortcode: shortcode,
                            url: 'https://www.youtube.com/shorts/' + shortcode,
                            title: title || a.getAttribute('title') || "",
                            plays_text: viewsText
                        });
                    }
                    return results;
                }
            """)

            new_found = False
            for item in batch:
                sid = item['shortcode']
                if sid not in seen_ids:
                    seen_ids.add(sid)
                    new_found = True
                    last_new_short_time = time.time()
                    
                    # Parse plays integer
                    item['plays'] = parse_views_count(item['plays_text'])
                    item['author'] = creator_handle
                    
                    # Check if this is our target short video
                    if sid == target_video_id:
                        found_target = True
                        log(f"Reached starting target Shorts ID: {sid}. Stopping.")
                        break
                        
                    all_shorts.append(item)

            if found_target:
                break

            if scroll_count > 100:
                log("Safety scroll limit reached. Stopping.")
                break

            if time.time() - last_new_short_time > 25:
                log("No new Shorts loaded. Reached bottom of page or blocked.")
                break

            # Scroll down
            page.mouse.wheel(0, 2000)
            page.wait_for_timeout(1500)
            scroll_count += 1
            log(f"Scrolled {scroll_count} times... Collected {len(all_shorts)} shorts.")

        browser.close()
        log(f"Finished scraping! Total new Shorts collected: {len(all_shorts)}")
        return all_shorts, creator_handle
