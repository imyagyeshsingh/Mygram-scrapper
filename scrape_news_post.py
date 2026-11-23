import os
import sys
import time
import csv
import pandas as pd

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from insta_session_manager_code import scrape_since_reel

def main():
    print("--- Scraping news_post2.0 manually ---")
    url = "https://www.instagram.com/news_post2.0/reel/DZe2oPiPDTj"
    final_csv = "bulk_scrape_aaa_final.csv"
    
    print(f"Scraping starting URL: {url}")
    try:
        # We try up to 3 times to navigate to the profile reels list since timeouts can be transient
        results = None
        username = None
        for attempt in range(1, 4):
            print(f"Attempt {attempt}/3...")
            try:
                results, username = scrape_since_reel(url)
                if results:
                    break
            except Exception as ex:
                print(f"Attempt {attempt} failed: {ex}")
            time.sleep(5)
            
        if results:
            print(f"-> Successfully scraped {len(results)} new reels for @{username}.")
            # Add username/author to each row
            for r in results:
                r["author"] = username or "news_post2.0"
                
            # Load final CSV if exists
            if os.path.exists(final_csv):
                print(f"Loading existing final results from {final_csv}...")
                df_old = pd.read_csv(final_csv)
            else:
                df_old = pd.DataFrame(columns=["author", "url", "plays"])
                
            df_new = pd.DataFrame(results)
            df_combined = pd.concat([df_old, df_new], ignore_index=True)
            
            # Deduplicate by URL
            before_count = len(df_combined)
            df_combined = df_combined.drop_duplicates(subset=["url"])
            after_count = len(df_combined)
            print(f"Total rows before deduplication: {before_count}, after deduplication: {after_count}")
            
            df_combined.to_csv(final_csv, index=False)
            print(f"[SUCCESS] Updated consolidated file saved as: {final_csv}")
        else:
            print("-> Failed to scrape news_post2.0 after 3 attempts.")
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
