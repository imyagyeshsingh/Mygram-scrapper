# Mygram & FaceGram Scraper Suite

A comprehensive, production-ready multi-platform scraping suite for Instagram and Facebook Reels, featuring interactive session management, anti-detection mechanisms, and Cloudflare Worker / Google Colab integration.

---

## 🌟 Key Features

### 📸 Instagram Scraper
- **Reel & Profile Extraction**: Scrapes play counts, views, likes, comments, and publish timestamps.
- **Incremental Scraping**: Automatically identifies target starting reels and extracts all newer reels up to and including the target.
- **Multi-Account Session Pool**: Automatic session rotation, anti-checkpoint protection, and checkpoint recovery via SMS/WhatsApp 2FA code entry.
- **Dashboard & API Server**: Built-in Flask server on port `5030` (`insta_session_manager_code.py`).

### 📘 FaceGram (Facebook Scraper)
- **Profile Reels Tab Crawler**: Dual input support (profile URL + stop reel link) or direct reel input.
- **Intelligent Auto-Scroll & Nudge**: Detects feed buffering and loading spinners; automatically nudges scroll position to re-trigger Facebook's IntersectionObserver.
- **Headed Interactive Login**: Auto-captures session cookies (`c_user`, `xs`, `datr`, `fr`, `sb`) directly into `facebook_sessions/`.
- **Web UI & Export**: Dashboard on port `5040` (`facebook_session_manager.py`) with real-time SSE console monitor, individual Excel exports, and auto-generated merged summary sheets.

### ⚡ Cloudflare Worker & Colab Integration
- **`views_counter_worker_v2.js`**: Cloudflare Worker script that compiles and securely delivers the Python scraping payload to Google Colab environments.
- **Base64 Pool Synchronization**: Automatically compiles active Instagram and Facebook sessions into base64 pools for zero-configuration remote scraping.

---

## 🚀 Getting Started

### 1. Installation
Ensure Python 3.10+ and Node.js are installed:
```bash
pip install playwright flask requests pandas openpyxl beautifulsoup4
playwright install chromium
```

### 2. Manage Accounts & Sessions
Use `manage_accounts.py` to add or update your sessions:
```bash
# List all active sessions
python3 manage_accounts.py list

# Log into Instagram accounts interactively
python3 manage_accounts.py batch-relogin-ig 2

# Log into Facebook accounts interactively
python3 manage_accounts.py batch-relogin-fb 2

# Rebuild base64 session pools
python3 manage_accounts.py build
```

### 3. Running Scraper Servers
- **Instagram Scraper Server**:
  ```bash
  python3 insta_session_manager_code.py 6
  ```
- **Facebook Scraper Web UI & Server**:
  ```bash
  python3 facebook_session_manager.py --server
  # Open http://localhost:5040 in your browser
  ```

---

## 🔒 Security & Privacy Notice
Session credentials, cookies, and scraped dataset spreadsheets are excluded from this repository via `.gitignore` to maintain account security and prevent token leakage.
