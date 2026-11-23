import os
import sys
import uuid
import shutil
import numpy as np
from PIL import Image
from skimage.feature import match_template

# Copy the core functions from the main script to ensure 100% alignment
from insta_session_manager_code import (
    download_partial_video,
    extract_frames,
    crop_to_logo,
    preprocess_template,
    masked_match_template,
    match_video_against_template,
    TEMP_DIR
)

def fetch_video_url_via_playwright(reel_url):
    """
    Launches headless playwright, loads the first session, and fetches the target Reel's direct video CDN URL.
    """
    from playwright.sync_api import sync_playwright
    import re
    
    # 1. Load active session
    sessions_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sessions")
    if not os.path.exists(sessions_dir):
        print("ERROR: 'sessions/' folder not found in workspace.")
        return None
    session_files = [os.path.join(sessions_dir, f) for f in os.listdir(sessions_dir) if f.endswith(".json")]
    if not session_files:
        print("ERROR: No session files found in 'sessions/' folder. Please run manual --login first.")
        return None
    selected_session = session_files[0]
    
    match = re.search(r'/(?:reels?|p)/([^/?#&]+)', reel_url)
    if not match:
        print("ERROR: Invalid Instagram Reel URL format.")
        return None
    shortcode = match.group(1)
    
    print(f"Using session: {os.path.basename(selected_session)}")
    print(f"Fetching Instagram metadata for Reel: {shortcode}...")
    
    from insta_session_manager_code import DOC_ID, APP_ID, ASBD_ID
    
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(storage_state=selected_session)
            page = context.new_page()
            
            # Abort images/fonts to save bandwidth
            def block_media(route):
                if route.request.resource_type in ["image", "media", "font"]:
                    route.abort()
                else:
                    route.continue_()
            page.route("**/*", block_media)
            
            page.goto("https://www.instagram.com/")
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
                            video_url: m.video_url || ""
                        };
                    } catch (e) {
                        return { error: e.message };
                    }
                }
            """, {"shortcode": shortcode, "app_id": APP_ID, "asbd_id": ASBD_ID, "doc_id": DOC_ID})
            
            browser.close()
            
            if not target_data or "error" in target_data:
                print(f"ERROR: Failed to fetch Reel metadata: {target_data.get('error', 'Unknown error')}")
                return None
                
            video_url = target_data.get("video_url")
            if not video_url:
                print("ERROR: No video URL found in Instagram response (is the video deleted or page private?)")
                return None
                
            return video_url
        except Exception as e:
            print(f"Playwright Error: {e}")
            return None

def run_manual_test(video_input, logo_path):
    print("="*60)
    print("MANUAL LOGO DETECTION DIAGNOSTIC TOOL")
    print("="*60)
    
    # 1. Prepare output folder for visual inspection
    output_inspect_dir = os.path.join(os.getcwd(), "logo_test_debug")
    if os.path.exists(output_inspect_dir):
        shutil.rmtree(output_inspect_dir)
    os.makedirs(output_inspect_dir, exist_ok=True)
    
    # 2. Handle video input (local file vs URL)
    video_path = video_input
    is_url = video_input.startswith("http://") or video_input.startswith("https://")
    if is_url:
        if "instagram.com" in video_input and ("/reels/" in video_input or "/reel/" in video_input or "/p/" in video_input):
            print(f"[1/5] Fetching video CDN link for Instagram Reel webpage URL...")
            cdn_url = fetch_video_url_via_playwright(video_input)
            if not cdn_url:
                print("ERROR: Failed to resolve direct video CDN link from Instagram webpage URL.")
                sys.exit(1)
            video_input = cdn_url
            
        print(f"[1/5] Input is a URL. Downloading first 1.5MB of Reel video...")
        temp_video_path = os.path.join(TEMP_DIR, f"diag_reel_{uuid.uuid4()}.mp4")
        ok = download_partial_video(video_input, temp_video_path)
        if not ok:
            print("ERROR: Failed to download partial Reel video.")
            sys.exit(1)
        video_path = temp_video_path
    else:
        print(f"[1/5] Using local Reel video file: {video_path}")
        if not os.path.exists(video_path):
            print(f"ERROR: Video file '{video_path}' does not exist.")
            sys.exit(1)
            
    # 3. Process logo video template
    print(f"[2/5] Processing Logo Template: {logo_path}")
    if not os.path.exists(logo_path):
        print(f"ERROR: Logo file '{logo_path}' does not exist.")
        sys.exit(1)
        
    logo_frames_dir = os.path.join(TEMP_DIR, f"diag_logo_frames_{uuid.uuid4()}")
    ok = extract_frames(logo_path, logo_frames_dir, fps=1, duration=3)
    if not ok:
        print("ERROR: Failed to extract frames from Logo video.")
        sys.exit(1)
        
    # 4. Process target Reel video
    print(f"[3/5] Extracting target frames from Reel video...")
    reel_frames_dir = os.path.join(TEMP_DIR, f"diag_reel_frames_{uuid.uuid4()}")
    ok = extract_frames(video_path, reel_frames_dir, fps=1, duration=3)
    if not ok:
        print("ERROR: Failed to extract frames from Reel video.")
        sys.exit(1)
        
    # 5. Diagnostic Crop & Template Matching Analysis
    template_files = sorted([os.path.join(logo_frames_dir, f) for f in os.listdir(logo_frames_dir) if f.endswith(".png")])
    target_files = sorted([os.path.join(reel_frames_dir, f) for f in os.listdir(reel_frames_dir) if f.endswith(".png")])
    
    print("\n[4/5] Running diagnostic logo cropping & template matching:")
    print("-" * 60)
    
    max_overall_score = 0.0
    match_found = False
    
    # Save cropped templates for visual verification
    for idx, t_path in enumerate(template_files):
        # Save original template frame to debug folder
        t_img_orig = Image.open(t_path)
        t_img_orig.save(os.path.join(output_inspect_dir, f"template_frame_{idx+1}_original.png"))
        
        # Use preprocess_template which crops and blackens background pixels
        cropped_t_img, cropped_m_img, bbox = preprocess_template(t_path)
        
        if bbox:
            ymin, ymax, xmin, xmax = bbox
            # Save cropped logo template to debug folder
            cropped_t_img.save(os.path.join(output_inspect_dir, f"template_frame_{idx+1}_cropped_logo.png"))
            print(f"Template Frame {idx+1}: Bounding Box Detected: y=[{ymin}:{ymax}], x=[{xmin}:{xmax}] (Saved crop to logo_test_debug/)")
        else:
            # Save fallback crop to debug folder
            cropped_t_img.save(os.path.join(output_inspect_dir, f"template_frame_{idx+1}_cropped_logo.png"))
            print(f"Template Frame {idx+1}: No solid background detected. Fallback 80% crop used.")
            
        # Compare with Reel target frames
        for t_idx, r_path in enumerate(target_files):
            r_img = Image.open(r_path)
            r_img.save(os.path.join(output_inspect_dir, f"reel_frame_{t_idx+1}.png"))
            target_arr = np.array(r_img.convert('L'))
            
            best_pair_score = 0.0
            best_pair_width = 0
            
            h_to_w_ratio = cropped_t_img.size[1] / cropped_t_img.size[0]
            # Match at multiple scale widths (60 to 150 pixels)
            widths = range(60, 150, 6)
            
            for w in widths:
                h_sz = int(w * h_to_w_ratio)
                if h_sz <= 0 or w <= 0 or h_sz >= target_arr.shape[0] or w >= target_arr.shape[1]:
                    continue
                    
                resized_t = cropped_t_img.resize((w, h_sz), Image.Resampling.BILINEAR)
                resized_m = cropped_m_img.resize((w, h_sz), Image.Resampling.NEAREST)
                
                t_arr = np.array(resized_t)
                m_arr = np.array(resized_m) > 127
                
                try:
                    res = masked_match_template(target_arr, t_arr, m_arr)
                    score = float(np.max(res))
                    if score > best_pair_score:
                        best_pair_score = score
                        best_pair_width = w
                except Exception as ex:
                    pass
            
            status_str = "MATCH!" if best_pair_score >= 0.70 else "no match"
            print(f"  -> Comparing with Reel Frame {t_idx+1}: Score = {best_pair_score * 100:.2f}% (optimal width={best_pair_width}px) [{status_str}]")
            
            if best_pair_score > max_overall_score:
                max_overall_score = best_pair_score
            if best_pair_score >= 0.70:
                match_found = True

    # 6. Conclusion
    print("-" * 60)
    print("[5/5] Diagnostic Summary:")
    print(f"  - Max Match Confidence Detected: {max_overall_score * 100:.2f}%")
    print(f"  - Matching Decision (Threshold >= 70.0%): {'YES (Detected)' if match_found else 'NO (Not Detected)'}")
    print(f"  - Debug Images Saved at: {output_inspect_dir}/")
    print("    (Inspect 'template_frame_*_cropped_logo.png' to check if background was correctly removed!)")
    print("="*60)
    
    # Cleanup temp dirs
    for d in [logo_frames_dir, reel_frames_dir]:
        if os.path.exists(d):
            try: shutil.rmtree(d)
            except: pass
    if is_url and os.path.exists(video_path):
        try: os.remove(video_path)
        except: pass

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 manual_logo_test.py <video_file_or_url> <logo_template_mp4>")
        sys.exit(1)
        
    run_manual_test(sys.argv[1], sys.argv[2])
