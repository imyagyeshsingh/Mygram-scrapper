import os
import sys
import time
import csv
import re
import pandas as pd

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from insta_session_manager_code import scrape_since_reel

def main():
    print("--- Starting Resume Scrape for 1111.xlsx ---")
    
    excel_file = "remaining_1111.xlsx"
    previous_csv = "bulk_scrape_20260624_204216.csv"
    progress_csv = "bulk_scrape_remaining_progress.csv"
    final_csv = "bulk_scrape_1111_final.csv"
    
    if not os.path.exists(excel_file):
        print(f"Error: {excel_file} not found!")
        return

    # 1. Parse Excel URLs
    print(f"Reading {excel_file}...")
    df = pd.read_excel(excel_file, header=None)
    urls = []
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

    seen_urls = set()
    unique_urls = []
    for u in urls:
        u_clean = u.strip()
        if u_clean and u_clean not in seen_urls:
            seen_urls.add(u_clean)
            unique_urls.append(u_clean)
            
    if not unique_urls:
        print("No valid Instagram starting URLs found in excel.")
        return
        
    print(f"Found {len(unique_urls)} unique URLs to scrape.")

    # 2. Check if progress CSV already exists to resume from intermediate interruption
    completed_urls = set()
    if os.path.exists(progress_csv):
        try:
            df_prog = pd.read_csv(progress_csv)
            # Find which URLs from unique_urls might have already been processed
            # Wait, since the results contain reel URLs from the profile, we can't easily map them back to the starting URL unless we keep track of which starting URLs we completed.
            # Let's save a log of completed starting URLs to avoid duplicate scraping if this script itself gets restarted.
            pass
        except:
            pass

    # Let's keep a state file for completed starting URLs
    state_file = "run_remaining_state.json"
    import json
    if os.path.exists(state_file):
        try:
            with open(state_file, "r") as f:
                completed_urls = set(json.load(f))
        except:
            completed_urls = set()
            
    print(f"Already completed in this session: {len(completed_urls)} URLs.")

    # Open progress CSV in append mode
    file_exists = os.path.exists(progress_csv)
    fieldnames = ["author", "url", "plays", "date"]
    
    with open(progress_csv, "a", newline="", encoding="utf-8") as f_out:
        writer = csv.DictWriter(f_out, fieldnames=fieldnames, extrasaction="ignore")
        if not file_exists:
            writer.writeheader()

        for idx, url in enumerate(unique_urls):
            if url in completed_urls:
                print(f"[{idx+1}/{len(unique_urls)}] Skipping (already completed): {url}")
                continue
                
            print(f"\n[{idx+1}/{len(unique_urls)}] Scraping starting URL: {url}")
            try:
                results, username = scrape_since_reel(url)
                if results:
                    # Add username/author to each row
                    for r in results:
                        r["author"] = username or "unknown"
                    writer.writerows(results)
                    f_out.flush() # Flush to disk
                    print(f"-> Successfully scraped {len(results)} new reels for @{username}.")
                else:
                    print("-> No new reels found or scrape failed.")
                
                # Mark as completed
                completed_urls.add(url)
                with open(state_file, "w") as sf:
                    json.dump(list(completed_urls), sf)
                    
            except Exception as e:
                print(f"-> Error scraping {url}: {e}")
                print("Skipping to next URL...")
                # We can retry once if it was a transient error
                time.sleep(5)

    # 3. Merge files
    print("\n--- Scrape finished. Merging results ---")
    all_dfs = []
    if os.path.exists(previous_csv):
        print(f"Loading previous results from {previous_csv}...")
        all_dfs.append(pd.read_csv(previous_csv))
    else:
        print(f"Warning: Previous CSV {previous_csv} not found.")

    if os.path.exists(progress_csv):
        print(f"Loading new results from {progress_csv}...")
        df_prog = pd.read_csv(progress_csv)
        if not df_prog.empty:
            all_dfs.append(df_prog)

    if all_dfs:
        df_final = pd.concat(all_dfs, ignore_index=True)
        # Deduplicate final reels by URL (or keep all if they are separate)
        # Normally each reel is unique
        before_count = len(df_final)
        df_final = df_final.drop_duplicates(subset=["url"])
        after_count = len(df_final)
        print(f"Total rows before deduplication: {before_count}, after deduplication: {after_count}")
        
        df_final.to_csv(final_csv, index=False)
        print(f"[SUCCESS] Final consolidated file saved as: {final_csv}")
        
        # Clean up temporary state and progress file if completely finished
        if len(completed_urls) == len(unique_urls):
            if os.path.exists(state_file):
                os.remove(state_file)
            if os.path.exists(progress_csv):
                os.remove(progress_csv)
            print("Temporary state and progress files cleaned up.")
    else:
        print("No data found to merge.")

if __name__ == "__main__":
    main()
