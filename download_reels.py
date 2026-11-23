"""
Instagram Profile Reel Downloader
==================================
Give a profile link → scrape ALL reels → download every video as MP4.

Usage:
    python3 download_reels.py                              # Interactive: paste profile link
    python3 download_reels.py https://instagram.com/user   # Profile URL
    python3 download_reels.py username                     # Just the username
    python3 download_reels.py https://instagram.com/reels/ABC123/  # Reel URL (scrapes since that reel)

Downloads are saved to:  downloaded_reels/{username}/{shortcode}.mp4
A metadata CSV is saved: downloaded_reels/{username}/{username}_metadata.csv
"""

import os
import sys
import time
import re
import json
import csv
import random
import requests
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# Ensure local imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ──────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────
OUTPUT_DIR = "downloaded_reels"
MAX_WORKERS = 4          # Parallel download threads
REQUEST_TIMEOUT = 120    # seconds per video download


# ──────────────────────────────────────────────────────────────
# State Management (resume support)
# ──────────────────────────────────────────────────────────────
def load_state(state_file):
    if os.path.exists(state_file):
        try:
            with open(state_file, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_state(state_file, state):
    os.makedirs(os.path.dirname(state_file) or ".", exist_ok=True)
    with open(state_file, "w") as f:
        json.dump(state, f, indent=2)


# ──────────────────────────────────────────────────────────────
# Video Download
# ──────────────────────────────────────────────────────────────
def download_video(video_url, output_path):
    """Downloads a full reel MP4. Returns (success, file_size)."""
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.instagram.com/",
        }
        r = requests.get(video_url, headers=headers, stream=True, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()

        tmp_path = output_path + ".tmp"
        with open(tmp_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)

        os.replace(tmp_path, output_path)
        return True, os.path.getsize(output_path)

    except Exception as e:
        tmp_path = output_path + ".tmp"
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return False, 0


def format_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.1f} MB"


# ──────────────────────────────────────────────────────────────
# Step 1: Scrape profile reels (uses existing scraper)
# ──────────────────────────────────────────────────────────────
def scrape_profile(profile_input):
    """
    Uses the existing insta_session_manager_code scraper to get all reels
    from a profile. Each reel includes video_url.
    Returns (reels_list, username).
    """
    from insta_session_manager_code import scrape_since_reel

    print(f"\n{'=' * 60}")
    print(f"  Scraping profile: {profile_input}")
    print(f"{'=' * 60}")
    print(f"  This will scroll through the entire profile and collect")
    print(f"  all reels with their video download URLs...")
    print(f"{'=' * 60}\n")

    # The scraper's logger prints to console + log file
    def log(msg):
        print(f"  [Scraper] {msg}")

    reels, username = scrape_since_reel(
        reel_url=profile_input,
        logger=log,
        scrape_all=True,   # Scrape ALL reels regardless
    )

    if not reels:
        print(f"\n  [!] No reels found for: {profile_input}")
        return [], None

    # Count how many have video_url
    with_url = sum(1 for r in reels if r.get("video_url"))
    print(f"\n  Collected {len(reels)} reels ({with_url} with video URLs)")
    return reels, username


# ──────────────────────────────────────────────────────────────
# Step 2: Download all reel videos
# ──────────────────────────────────────────────────────────────
def download_all_reels(reels, username):
    """Downloads all reel videos for the given profile data."""

    # Setup output directory for this profile
    author_dir = os.path.join(OUTPUT_DIR, username)
    os.makedirs(author_dir, exist_ok=True)

    state_file = os.path.join(author_dir, "_download_state.json")
    state = load_state(state_file)

    # Save metadata CSV alongside
    meta_file = os.path.join(author_dir, f"{username}_metadata.csv")

    # Filter reels that have video_url
    downloadable = [r for r in reels if r.get("video_url")]
    no_url = [r for r in reels if not r.get("video_url")]

    if no_url:
        print(f"\n  [!] {len(no_url)} reels have no video_url (will be skipped for download)")

    if not downloadable:
        print(f"\n  No downloadable reels found.")
        return

    # Separate into: already downloaded vs pending
    pending = []
    skipped = 0

    for reel in downloadable:
        sc = reel["shortcode"]
        video_path = os.path.join(author_dir, f"{sc}.mp4")
        state_key = sc

        # Already downloaded and file exists?
        if state_key in state and state[state_key].get("status") == "downloaded":
            if os.path.exists(video_path) and os.path.getsize(video_path) > 0:
                skipped += 1
                continue

        # File exists but not in state?
        if os.path.exists(video_path) and os.path.getsize(video_path) > 0:
            state[state_key] = {
                "status": "downloaded",
                "size": os.path.getsize(video_path),
            }
            skipped += 1
            continue

        pending.append(reel)

    save_state(state_file, state)

    print(f"\n{'─' * 60}")
    print(f"  @{username} - Download Summary")
    print(f"{'─' * 60}")
    print(f"  Total reels scraped:    {len(reels)}")
    print(f"  Already downloaded:     {skipped}")
    print(f"  To download now:        {len(pending)}")
    print(f"  No video_url (skip):    {len(no_url)}")
    print(f"  Save location:          {os.path.abspath(author_dir)}/")
    print(f"{'─' * 60}")

    if not pending:
        print(f"\n  All reels already downloaded!")
        # Still save metadata
        _save_metadata(meta_file, reels)
        return

    # ── Download in parallel ──
    print(f"\n  Starting download ({MAX_WORKERS} threads)...\n")

    downloaded = 0
    failed = 0
    total_size = 0

    def do_download(reel):
        video_path = os.path.join(author_dir, f"{reel['shortcode']}.mp4")
        if os.path.exists(video_path) and os.path.getsize(video_path) > 0:
            return reel, True, os.path.getsize(video_path)
        ok, size = download_video(reel["video_url"], video_path)
        return reel, ok, size

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(do_download, r): r for r in pending}

        for i, future in enumerate(as_completed(futures), 1):
            reel, ok, size = future.result()
            state_key = reel["shortcode"]
            video_path = os.path.join(author_dir, f"{reel['shortcode']}.mp4")

            if ok:
                downloaded += 1
                total_size += size
                state[state_key] = {"status": "downloaded", "size": size}
                icon = "OK"
                size_str = format_size(size)
            else:
                failed += 1
                state[state_key] = {"status": "failed"}
                icon = "FAIL"
                size_str = "---"

            plays = reel.get("plays", 0)
            print(
                f"  [{i}/{len(pending)}] {icon}  "
                f"{reel['shortcode']}.mp4  "
                f"({size_str})  "
                f"plays: {plays}"
            )

            # Save state every 10 downloads
            if i % 10 == 0:
                save_state(state_file, state)

    save_state(state_file, state)

    # Save metadata CSV
    _save_metadata(meta_file, reels)

    # ── Final Summary ──
    print(f"\n{'=' * 60}")
    print(f"            Download Complete!")
    print(f"{'=' * 60}")
    print(f"  Profile:       @{username}")
    print(f"  Downloaded:    {downloaded} new")
    print(f"  Already had:   {skipped}")
    print(f"  Failed:        {failed}")
    print(f"  Total size:    {format_size(total_size)} (this session)")
    print(f"  Saved to:      {os.path.abspath(author_dir)}/")
    print(f"  Metadata:      {meta_file}")
    print(f"{'=' * 60}\n")


def _save_metadata(meta_file, reels):
    """Save reel metadata as CSV alongside the videos."""
    if not reels:
        return
    fieldnames = [
        "shortcode", "url", "plays", "views", "likes", "comments",
        "hook_percentage", "date", "text", "video_url", "downloaded",
    ]
    try:
        with open(meta_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for r in reels:
                row = {k: r.get(k, "") for k in fieldnames}
                row["downloaded"] = "yes" if r.get("video_url") else "no"
                writer.writerow(row)
    except Exception as e:
        print(f"  [!] Could not save metadata CSV: {e}")


# ──────────────────────────────────────────────────────────────
# Input Parsing
# ──────────────────────────────────────────────────────────────
def parse_input(user_input):
    """
    Normalizes user input into a form the scraper accepts.
    Accepts:
        - Full profile URL: https://www.instagram.com/username/
        - Reel URL: https://www.instagram.com/reels/ABC123/
        - Just a username: username or @username
    """
    text = user_input.strip().rstrip("/").split("?")[0].split("#")[0]

    # Already a valid URL
    if "instagram.com" in text:
        return text

    # Looks like a username (no spaces, no slashes)
    if text and " " not in text and "/" not in text:
        username = text.lstrip("@")
        return f"https://www.instagram.com/{username}/"

    return text


# ──────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────
def main():
    print()
    print("=" * 60)
    print("   Instagram Reel Downloader - Offline Saver")
    print("=" * 60)
    print()

    # Get profile input
    if len(sys.argv) > 1:
        profile_input = " ".join(sys.argv[1:])
    else:
        print("  Paste an Instagram profile link, username, or reel URL:")
        print("  Examples:")
        print("    https://www.instagram.com/username/")
        print("    username")
        print("    @username")
        print("    https://www.instagram.com/reels/ABC123/")
        print()
        profile_input = input("  > ").strip()

    if not profile_input:
        print("  No input provided. Exiting.")
        sys.exit(0)

    profile_input = parse_input(profile_input)
    print(f"\n  Input: {profile_input}")

    # Step 1: Scrape the profile
    reels, username = scrape_profile(profile_input)

    if not reels or not username:
        print("\n  Could not scrape any reels. Check the link and your sessions.")
        sys.exit(1)

    # Step 2: Download all videos
    download_all_reels(reels, username)

    print("Done! Your reels are ready for offline viewing.")


if __name__ == "__main__":
    main()
