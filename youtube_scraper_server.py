import os
import csv
import time
import uuid
import sys
import threading
from flask import Flask, request, jsonify, Response, stream_with_context, make_response
from youtube_scraper import scrape_youtube_shorts

# Ensure outputs directory exists
os.makedirs("outputs", exist_ok=True)

app = Flask(__name__)

# Request tracking
request_queue = []
queue_lock = threading.Lock()
scrape_tasks = {}
scrape_tasks_lock = threading.Lock()
scrape_lock = threading.Lock()

# Premium UI Template specifically styled with YouTube red accent colors
UI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>TubeShorts - YouTube Shorts Scraper</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=Fira+Code:wght@400;500&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #0c0808;
            --card-bg: rgba(24, 15, 15, 0.7);
            --card-border: rgba(239, 68, 68, 0.15);
            --accent-primary: #ef4444;
            --accent-glow: rgba(239, 68, 68, 0.4);
            --text-main: #f9fafb;
            --text-muted: #9ca3af;
            --terminal-bg: #0d0707;
            --success: #10b981;
            --error: #f43f5e;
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
                radial-gradient(at 0% 0%, rgba(239, 68, 68, 0.15) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(139, 92, 246, 0.1) 0px, transparent 50%);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 2rem 1rem;
            overflow-x: hidden;
        }

        .container {
            width: 100%;
            max-width: 900px;
            z-index: 10;
        }

        header {
            text-align: center;
            margin-bottom: 3rem;
        }

        header h1 {
            font-size: 3rem;
            font-weight: 700;
            letter-spacing: -0.05em;
            background: linear-gradient(to right, #ffffff, #fca5a5, #ef4444);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 0.5rem;
        }

        header p {
            color: var(--text-muted);
            font-size: 1.1rem;
        }

        .card {
            background: var(--card-bg);
            backdrop-filter: blur(16px);
            border: 1px solid var(--card-border);
            border-radius: 24px;
            padding: 2.5rem;
            box-shadow: 0 20px 40px rgba(0, 0, 0, 0.3);
            margin-bottom: 2rem;
            transition: all 0.3s ease;
        }

        .form-group {
            margin-bottom: 1.5rem;
        }

        label {
            display: block;
            margin-bottom: 0.75rem;
            font-size: 0.95rem;
            font-weight: 500;
            color: var(--text-main);
        }

        input[type="text"] {
            width: 100%;
            padding: 1rem 1.25rem;
            border-radius: 12px;
            background: rgba(0, 0, 0, 0.5);
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: var(--text-main);
            font-size: 1rem;
            transition: all 0.3s ease;
            font-family: inherit;
        }

        input[type="text"]:focus {
            outline: none;
            border-color: var(--accent-primary);
            box-shadow: 0 0 15px var(--accent-glow);
        }

        .btn {
            width: 100%;
            padding: 1rem;
            border-radius: 12px;
            border: none;
            background: var(--accent-primary);
            color: white;
            font-size: 1.1rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            box-shadow: 0 4px 14px rgba(239, 68, 68, 0.3);
        }

        .btn:hover:not(:disabled) {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(239, 68, 68, 0.5);
        }

        .btn:active:not(:disabled) {
            transform: translateY(0);
        }

        .btn:disabled {
            opacity: 0.5;
            cursor: not-allowed;
        }

        .terminal-card {
            background: var(--terminal-bg);
            border-radius: 20px;
            padding: 1.5rem;
            border: 1px solid rgba(255, 255, 255, 0.05);
            box-shadow: inset 0 0 20px rgba(0, 0, 0, 0.8);
        }

        .terminal-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 1rem;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
            padding-bottom: 0.75rem;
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

        .dot-red { background: #f43f5e; }
        .dot-yellow { background: #fbbf24; }
        .dot-green { background: #10b981; }

        .status-badge {
            font-size: 0.85rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            display: flex;
            align-items: center;
            gap: 6px;
        }

        .terminal-body {
            font-family: 'Fira Code', monospace;
            font-size: 0.9rem;
            height: 320px;
            overflow-y: auto;
            color: #d1d5db;
            line-height: 1.6;
        }

        .log-entry {
            margin-bottom: 0.5rem;
        }

        .log-time { color: var(--text-muted); }
        .log-success { color: var(--success); }
        .log-error { color: var(--error); }
        .log-warning { color: var(--warning); }

        .download-box {
            display: flex;
            gap: 1rem;
            margin-top: 1.5rem;
            justify-content: center;
        }

        .download-btn {
            padding: 0.75rem 1.5rem;
            border-radius: 10px;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: var(--text-main);
            text-decoration: none;
            font-weight: 500;
            display: flex;
            align-items: center;
            gap: 8px;
            transition: all 0.3s ease;
        }

        .download-btn:hover {
            background: rgba(255, 255, 255, 0.1);
            border-color: var(--accent-primary);
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>TubeShorts Scraper</h1>
            <p>Incremental YouTube Shorts Views & Metadata Extractor</p>
        </header>

        <div class="card">
            <form id="scrape-form">
                <div class="form-group">
                    <label for="url">Starting YouTube Shorts URL</label>
                    <input type="text" id="url" name="url" placeholder="https://www.youtube.com/shorts/VIDEO_ID" required>
                </div>
                <button type="submit" id="submit-btn" class="btn">Start Extraction</button>
            </form>

            <div class="download-box" id="downloads" style="display: none;">
                <a href="#" id="dl-csv" class="download-btn" download>📥 Download CSV</a>
                <a href="#" id="dl-xlsx" class="download-btn" download>📊 Download Excel</a>
            </div>
        </div>

        <div class="terminal-card">
            <div class="terminal-header">
                <div class="terminal-dots">
                    <span class="dot dot-red"></span>
                    <span class="dot dot-yellow"></span>
                    <span class="dot dot-green"></span>
                </div>
                <div class="status-badge" id="status-display">
                    🟢 Ready
                </div>
            </div>
            <div class="terminal-body" id="logs">
                <div class="log-entry"><span class="log-time">[System]</span> Welcome to TubeShorts Scraper. Paste a Shorts link and click Start Extraction.</div>
            </div>
        </div>
    </div>

    <script>
        const form = document.getElementById('scrape-form');
        const submitBtn = document.getElementById('submit-btn');
        const logsDiv = document.getElementById('logs');
        const statusDisplay = document.getElementById('status-display');
        const downloadsDiv = document.getElementById('downloads');
        const dlCsv = document.getElementById('dl-csv');
        const dlXlsx = document.getElementById('dl-xlsx');

        let logStream = null;

        function addLog(message, type = 'system') {
            const time = new Date().toLocaleTimeString();
            const div = document.createElement('div');
            div.className = 'log-entry';
            
            let typeClass = '';
            if (type === 'success') typeClass = 'log-success';
            if (type === 'error') typeClass = 'log-error';
            if (type === 'warning') typeClass = 'log-warning';

            div.innerHTML = `<span class="log-time">[${time}]</span> <span class="${typeClass}">${message}</span>`;
            logsDiv.appendChild(div);
            logsDiv.scrollTop = logsDiv.scrollHeight;
        }

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const url = document.getElementById('url').value.trim();
            if (!url) return;

            submitBtn.disabled = true;
            downloadsDiv.style.display = 'none';
            logsDiv.innerHTML = '';
            statusDisplay.innerHTML = '🟡 Submitting...';
            addLog(`Submitting target: ${url}`);

            try {
                const response = await fetch('/submit?token=lollipop', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                    body: new URLSearchParams({ url: url })
                });
                
                const data = await response.json();
                if (data.error) {
                    addLog(data.error, 'error');
                    statusDisplay.innerHTML = '🔴 Failed';
                    submitBtn.disabled = false;
                    return;
                }

                const reqId = data.request_id;
                statusDisplay.innerHTML = '🟡 Extracting...';
                startLogStream(reqId);
                checkStatus(reqId);

            } catch (err) {
                addLog(`Network error: ${err.message}`, 'error');
                statusDisplay.innerHTML = '🔴 Failed';
                submitBtn.disabled = false;
            }
        });

        function startLogStream(reqId) {
            if (logStream) logStream.close();
            logStream = new EventSource(`/stream?id=${reqId}`);
            
            logStream.onmessage = (event) => {
                if (event.data.trim()) {
                    addLog(event.data);
                }
            };

            logStream.onerror = () => {
                logStream.close();
            };
        }

        async function checkStatus(reqId) {
            const timer = setInterval(async () => {
                try {
                    const res = await fetch(`/status/${reqId}`);
                    const data = await res.json();
                    
                    if (data.status === 'completed') {
                        clearInterval(timer);
                        if (logStream) logStream.close();
                        
                        statusDisplay.innerHTML = `🟢 Completed (${data.results_count} Shorts)`;
                        addLog(`Extraction complete! Scraped ${data.results_count} Shorts.`, 'success');
                        
                        // Set up downloads
                        dlCsv.href = `/download_file/${reqId}.csv`;
                        dlXlsx.href = `/download_file/${reqId}.xlsx`;
                        downloadsDiv.style.display = 'flex';
                        submitBtn.disabled = false;

                    } else if (data.status === 'failed' || data.status === 'cancelled') {
                        clearInterval(timer);
                        if (logStream) logStream.close();
                        statusDisplay.innerHTML = '🔴 Failed';
                        addLog('Extraction failed or cancelled.', 'error');
                        submitBtn.disabled = false;
                    }
                } catch (e) {
                    // Ignore errors during check
                }
            }, 1500);
        }
    </script>
</body>
</html>
"""

@app.route('/')
def dashboard():
    return UI_HTML

@app.route('/submit', methods=['POST', 'GET'])
def submit_request():
    token = request.args.get('token') or request.form.get('token')
    if token != 'lollipop':
        return jsonify({"error": "Unauthorized token"}), 401

    url = request.args.get('url') or request.form.get('url')
    if not url:
        return jsonify({"error": "Missing target URL"}), 400

    session_id = str(uuid.uuid4())
    
    with scrape_tasks_lock:
        scrape_tasks[session_id] = {
            "logs": [],
            "event": threading.Event(),
            "status": "queued",
            "url": url,
            "timestamp": time.time()
        }
        
    with queue_lock:
        request_queue.append(session_id)

    return jsonify({
        "request_id": session_id,
        "status": "queued"
    })

@app.route('/status/<req_id>')
def get_status(req_id):
    with scrape_tasks_lock:
        if req_id not in scrape_tasks:
            return jsonify({"status": "not_found"}), 404
        task = scrape_tasks[req_id]
        return jsonify({
            "status": task["status"],
            "results_count": task.get("results_count", 0)
        })

@app.route('/stream')
def stream_logs():
    req_id = request.args.get('id')
    def event_stream():
        last_idx = 0
        while True:
            time.sleep(0.5)
            with scrape_tasks_lock:
                if req_id not in scrape_tasks:
                    break
                task = scrape_tasks[req_id]
                logs = task["logs"]
                if last_idx < len(logs):
                    for i in range(last_idx, len(logs)):
                        yield f"data: {logs[i]}\n\n"
                    last_idx = len(logs)
                if task["status"] in ["completed", "failed", "cancelled"]:
                    break
    return Response(stream_with_context(event_stream()), content_type='text/event-stream')

@app.route('/download_file/<filename>')
def download_file(filename):
    filepath = os.path.join("outputs", filename)
    if not os.path.exists(filepath):
        return "File not found", 404
        
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
        
    response = make_response(content)
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    if filename.endswith(".csv"):
        response.headers["Content-Type"] = "text/csv"
    else:
        response.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return response


def run_background_scrape(session_id):
    with scrape_tasks_lock:
        if session_id not in scrape_tasks: return
        task = scrape_tasks[session_id]
        url = task["url"]
        task["status"] = "running"

    def logger_callback(msg):
        with scrape_tasks_lock:
            if session_id in scrape_tasks:
                scrape_tasks[session_id]["logs"].append(msg)

    with scrape_lock:
        try:
            logger_callback("Starting YouTube Shorts extraction...")
            results, creator = scrape_youtube_shorts(url, logger=logger_callback)
            
            if results:
                # Save CSV
                csv_path = os.path.join("outputs", f"{session_id}.csv")
                with open(csv_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=['author', 'url', 'plays', 'plays_text', 'title', 'shortcode'])
                    writer.writeheader()
                    writer.writerows(results)
                
                # Save Excel consolidated
                try:
                    import pandas as pd
                    df = pd.read_csv(csv_path)
                    excel_path = os.path.join("outputs", f"{session_id}.xlsx")
                    df.to_excel(excel_path, index=False)
                except Exception as ex:
                    logger_callback(f"Excel generation skipped: {ex}")

                with scrape_tasks_lock:
                    scrape_tasks[session_id]["status"] = "completed"
                    scrape_tasks[session_id]["results_count"] = len(results)
            else:
                with scrape_tasks_lock:
                    scrape_tasks[session_id]["status"] = "failed"
                    
        except Exception as e:
            logger_callback(f"Fatal error: {e}")
            with scrape_tasks_lock:
                scrape_tasks[session_id]["status"] = "failed"


def worker_loop():
    print("[Worker] YouTube background worker loop started.")
    while True:
        target_id = None
        with queue_lock:
            if request_queue:
                target_id = request_queue.pop(0)
        if target_id:
            try:
                run_background_scrape(target_id)
            except Exception as e:
                print(f"[Worker] Error: {e}")
        else:
            time.sleep(1)


if __name__ == '__main__':
    threading.Thread(target=worker_loop, daemon=True).start()
    print("TubeShorts Server running at http://localhost:5020")
    app.run(host='0.0.0.0', port=5020, threaded=True)
