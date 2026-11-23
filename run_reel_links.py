import os
import sys
import time
import csv
import re
import random
import json
import pandas as pd
from playwright.sync_api import sync_playwright

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from insta_session_manager_code import (
    get_all_sessions,
    get_next_session_with_status,
    mark_session_sleep,
    update_session_usage,
    DOC_ID,
    APP_ID,
    ASBD_ID
)

def extract_shortcode(url):
    """
    Extracts shortcode from an Instagram Reel or Post URL.
    """
    if not url:
        return None
    match = re.search(r'/(?:reels?|p)/([^/?#&]+)', url.strip())
    return match.group(1) if match else None

def extract_rows_from_file(file_path):
    """
    Reads the input file and extracts the Instagram URL and shortcode for each row.
    Returns a list of dicts: [{'index': i, 'url': url, 'shortcode': shortcode}]
    """
    rows_data = []
    try:
        if file_path.lower().endswith(('.xlsx', '.xls')):
            df = pd.read_excel(file_path, header=None)
        elif file_path.lower().endswith('.csv'):
            df = pd.read_csv(file_path, header=None)
        else:
            # Fallback to plain text line-by-line reading
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
            for idx, line in enumerate(lines):
                line_clean = line.strip()
                row_url = ""
                if "instagram.com" in line_clean:
                    matches = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', line_clean)
                    if matches:
                        row_url = matches[0]
                rows_data.append({
                    'index': idx,
                    'url': row_url,
                    'shortcode': extract_shortcode(row_url)
                })
            return rows_data

        for idx, row in df.iterrows():
            row_url = ""
            for cell in row:
                if isinstance(cell, str) and "instagram.com" in cell:
                    matches = re.findall(r'https?://(?:www\.)?instagram\.com/(?:[A-Za-z0-9_.-]+/)?(?:reels?|p)/[A-Za-z0-9_-]+', cell)
                    if matches:
                        row_url = matches[0]
                        break
            rows_data.append({
                'index': idx,
                'url': row_url,
                'shortcode': extract_shortcode(row_url)
            })
    except Exception as e:
        print(f"Error reading file {file_path}: {e}")
        
    return rows_data

def scrape_batch_in_browser(shortcodes, session_path):
    """
    Launches a browser context using the session, navigates to robots.txt to set cookies,
    and runs GraphQL requests for each shortcode with a small delay.
    Returns (results, rate_limited_detected)
    """
    results = []
    rate_limited = False
    
    with sync_playwright() as p:
        print(f"Launching Chromium headless browser (using {os.path.basename(session_path)})...")
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=session_path)
        
        # Abort images/media/fonts to make navigation fast and save bandwidth
        def block_media(route):
            if route.request.resource_type in ["image", "media", "font"]:
                route.abort()
            else:
                route.continue_()
                
        page = context.new_page()
        page.set_default_navigation_timeout(30000)
        page.set_default_timeout(30000)
        page.route("**/*", block_media)
        
        try:
            print("Navigating to robots.txt to activate session...")
            page.goto("https://www.instagram.com/robots.txt")
            page.wait_for_timeout(1000)
            
            print(f"Executing sequential fetch queries for {len(shortcodes)} unique shortcode(s)...")
            
            # Run the scraper in page context to use existing cookies
            # We do it sequentially with a small delay inside page.evaluate to mimic human activity
            # And also capture if we are hitting rate limits
            js_results = page.evaluate("""
                async (sc_list) => {
                    const csrf = document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || "";
                    const outputs = [];
                    const delay = ms => new Promise(res => setTimeout(res, ms));
                    
                    for (const sc of sc_list) {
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
                            
                            if (!res.ok) {
                                if (res.status === 429 || res.status === 403) {
                                    outputs.push({ shortcode: sc, error: "rate_limit", status: res.status });
                                    break;
                                }
                                outputs.push({ shortcode: sc, error: `HTTP_${res.status}` });
                                continue;
                            }
                            
                            const json = await res.json();
                            
                            // Check for feedback required / rate limit
                            if (json && (json.message === 'feedback_required' || json.spam || json.status === 'fail')) {
                                outputs.push({ shortcode: sc, error: "rate_limit", raw: json });
                                break; // Break loop so we switch session
                            }
                            
                            const m = json?.data?.xdt_shortcode_media;
                            if (!m) {
                                outputs.push({ shortcode: sc, error: "no_media_data", raw: json });
                            } else {
                                const plays = m.video_play_count || 0;
                                outputs.push({
                                    shortcode: m.shortcode,
                                    author: m.owner?.username || "unknown",
                                    plays: plays,
                                    status: "success"
                                });
                            }
                        } catch(e) {
                            outputs.push({ shortcode: sc, error: e.message });
                        }
                        // Random delay between fetches inside the browser (500ms - 1000ms)
                        await delay(500 + Math.random() * 500);
                    }
                    return outputs;
                }
            """, shortcodes)
            
            for item in js_results:
                if item.get("error") == "rate_limit":
                    rate_limited = True
                    print(f"[!] Session rate-limited on shortcode {item.get('shortcode')}.")
                else:
                    results.append(item)
                    
        except Exception as e:
            print(f"Browser execution error: {e}")
            rate_limited = True # Treat crash/timeout as potential session issue to be safe
            
        finally:
            browser.close()
            
    return results, rate_limited

def get_session_robust():
    """
    Gets the next available session, handling wait/sleep logs automatically.
    """
    last_wait_log = 0
    while True:
        s, wait, all_sleeping = get_next_session_with_status()
        if s:
            return s
            
        now = time.time()
        if all_sleeping:
            h, m = int(wait // 3600), int((wait % 3600) // 60)
            msg = f"[Session Manager] All sessions are sleeping due to rate limits. Next session wakes up in {h}h {m}m."
            if now - last_wait_log > 60:
                print(msg)
                last_wait_log = now
            time.sleep(30)
            continue
            
        # Cooldown wait
        msg = f"[Session Manager] All sessions on cooldown. Waiting {int(wait)} seconds..."
        if now - last_wait_log > 15:
            print(msg)
            last_wait_log = now
        time.sleep(min(5, wait))

def write_current_output(rows, state, final_csv, final_xlsx):
    """
    Re-constructs output file keeping exactly the input order, with columns:
    author, url, plays, date
    """
    output_rows = []
    for r in rows:
        idx_str = str(r['index'])
        if idx_str in state:
            st = state[idx_str]
            output_rows.append({
                'author': st.get('author', 'failed'),
                'url': r['url'] if r['url'] else "",
                'plays': st.get('plays', 'failed'),
                'date': st.get('date', '')
            })
        else:
            output_rows.append({
                'author': '',
                'url': r['url'] if r['url'] else "",
                'plays': '',
                'date': ''
            })
            
    df = pd.DataFrame(output_rows, columns=['author', 'url', 'plays', 'date'])
    df.to_csv(final_csv, index=False)
    df.to_excel(final_xlsx, index=False)

def main():
    print("====================================================")
    print("      Instagram Reels Sheet Scraper (Meta Only)     ")
    print("====================================================\n")
    
    # 1. Ask for input file
    input_file = ""
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
    else:
        # Scan current folder for potential files
        files = [f for f in os.listdir('.') if f.lower().endswith(('.xlsx', '.xls', '.csv')) and not f.startswith(('bulk_scrape', 'scraped_reels'))]
        if files:
            print("Found these potential input spreadsheets:")
            for idx, f in enumerate(files):
                print(f"  {idx + 1}. {f}")
            choice = input(f"\nSelect a file number (1-{len(files)}) or type file path: ").strip()
            try:
                val = int(choice)
                if 1 <= val <= len(files):
                    input_file = files[val - 1]
            except ValueError:
                input_file = choice
        else:
            input_file = input("Enter Excel or CSV file path: ").strip()
            
    if not input_file or not os.path.exists(input_file):
        print(f"Error: File '{input_file}' not found.")
        sys.exit(1)
        
    print(f"\nProcessing input file: {input_file}...")
    rows = extract_rows_from_file(input_file)
    if not rows:
        print("No rows could be read from the file.")
        sys.exit(0)
        
    print(f"Found {len(rows)} total rows in the input file.")
    
    # Check if sessions exist
    if not get_all_sessions():
        print("Error: No session files found in the 'sessions/' folder. Please run standard scraper --login first.")
        sys.exit(1)
        
    # Setup state tracking filenames
    base_name = os.path.splitext(os.path.basename(input_file))[0]
    state_file = f"run_{base_name}_state.json"
    final_csv = f"scraped_reels_{base_name}_final.csv"
    final_xlsx = f"scraped_reels_{base_name}_final.xlsx"
    
    state = {}
    if os.path.exists(state_file):
        try:
            with open(state_file, 'r') as sf:
                state = json.load(sf)
            print(f"Resuming from previous run. Already completed: {len(state)} / {len(rows)} rows.")
        except Exception as se:
            print(f"Could not load state file {state_file}, starting fresh: {se}")
            
    # Mark rows that have no valid instagram reel URLs as immediately failed (status: failed)
    newly_marked_failed = 0
    for r in rows:
        idx_str = str(r['index'])
        if idx_str not in state:
            if not r['url'] or not r['shortcode']:
                state[idx_str] = {
                    "author": "failed",
                    "plays": "failed",
                    "status": "failed"
                }
                newly_marked_failed += 1
                
    if newly_marked_failed > 0:
        print(f"Automatically marked {newly_marked_failed} rows with empty or invalid URLs as 'failed'.")
        # Save initial state and output files
        with open(state_file, 'w') as sf:
            json.dump(state, sf)
        write_current_output(rows, state, final_csv, final_xlsx)

    # Filter out rows that are still pending
    pending_rows = [r for r in rows if str(r['index']) not in state]
    
    if not pending_rows:
        print("All rows in this sheet have already been processed!")
        write_current_output(rows, state, final_csv, final_xlsx)
    else:
        # Cache of scraped results in this session to avoid fetching duplicate URLs multiple times
        shortcode_cache = {}
        
        # Build map of shortcode to list of row indices
        sc_to_indices = {}
        for r in pending_rows:
            sc_to_indices.setdefault(r['shortcode'], []).append(r['index'])
            
        unique_pending_scs = list(sc_to_indices.keys())
        print(f"Remaining rows to scrape: {len(pending_rows)} (mapped to {len(unique_pending_scs)} unique pending shortcode(s)).")
        
        batch_size = 15 # Scrape in batches of 15 unique shortcodes per session context
        idx = 0
        
        while idx < len(unique_pending_scs):
            chunk = unique_pending_scs[idx:idx + batch_size]
            print(f"\n--- Batch {idx // batch_size + 1} / {-(len(unique_pending_scs) // -batch_size)} ---")
            
            # Robustly get an active session
            session_path = get_session_robust()
            print(f"Using active session: {os.path.basename(session_path)}")
            
            start_time = time.time()
            results, rate_limited = scrape_batch_in_browser(chunk, session_path)
            elapsed = time.time() - start_time
            
            print(f"Processed {len(results)} of {len(chunk)} unique shortcode(s) in {elapsed:.1f}s.")
            
            # Record completed items in state
            completed_scs_in_this_chunk = []
            for r in results:
                sc = r['shortcode']
                completed_scs_in_this_chunk.append(sc)
                
                # Retrieve matching indices for this shortcode
                indices = sc_to_indices.get(sc, [])
                if "error" in r:
                    # Treat unreachable/private/missing as failed
                    for index in indices:
                        state[str(index)] = {
                            "author": "failed",
                            "plays": "failed",
                            "status": "failed"
                        }
                else:
                    # Successful scrape
                    for index in indices:
                        state[str(index)] = {
                            "author": r['author'],
                            "plays": r['plays'],
                            "status": "success"
                        }
            
            # If any shortcode was NOT returned in results (due to rate limit break) and we are rate limited:
            # We will retry those pending shortcodes with the next session (do not advance their indices)
            if rate_limited:
                mark_session_sleep(session_path)
                # Save current progress
                with open(state_file, 'w') as sf:
                    json.dump(state, sf)
                write_current_output(rows, state, final_csv, final_xlsx)
                
                # Calculate how many of the chunk were completed
                completed_count_in_chunk = sum(1 for sc in chunk if sc in completed_scs_in_this_chunk)
                idx += completed_count_in_chunk
                print(f"Session sleep registered. Resuming remaining {len(chunk) - completed_count_in_chunk} items of this batch in next session rotation...")
            else:
                # Scrape completed successfully for the entire chunk
                # For any item in chunk that didn't return a result but there was no rate limit (meaning it just failed/threw in page)
                for sc in chunk:
                    if sc not in completed_scs_in_this_chunk:
                        indices = sc_to_indices.get(sc, [])
                        for index in indices:
                            state[str(index)] = {
                                "author": "failed",
                                "plays": "failed",
                                "status": "failed"
                            }
                
                update_session_usage(session_path)
                idx += len(chunk)
                
                # Save current progress and rewrite outputs
                with open(state_file, 'w') as sf:
                    json.dump(state, sf)
                write_current_output(rows, state, final_csv, final_xlsx)
                
            # Small cooldown sleep between browser launches
            if idx < len(unique_pending_scs):
                sleep_time = random.uniform(3, 7)
                print(f"Batch completed. Waiting {sleep_time:.1f}s before next batch...")
                time.sleep(sleep_time)

    # 3. Final consolidation verification
    print("\n====================================================")
    print("              Consolidating Results                 ")
    print("====================================================")
    
    write_current_output(rows, state, final_csv, final_xlsx)
    print(f"[SUCCESS] Saved final CSV: {final_csv}")
    print(f"[SUCCESS] Saved final Excel: {final_xlsx}")
    
    # If all indices are in state, we clean up the state JSON file
    final_completed = all(str(r['index']) in state for r in rows)
    if final_completed:
        print("\nAll rows successfully completed. Cleaning up state file...")
        try:
            if os.path.exists(state_file):
                os.remove(state_file)
                print("Cleanup complete.")
        except Exception as ex:
            print(f"Error during cleanup: {ex}")
    else:
        pending_count = len(rows) - len(state)
        print(f"\nWarning: {pending_count} rows are still pending. Keeping state file for resume.")
        
    print("\nProcess finished!")

if __name__ == "__main__":
    main()
