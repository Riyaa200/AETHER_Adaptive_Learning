import cv2
import time
import os
import json
import whisper
import sqlite3
import math
from collections import deque
from dotenv import load_dotenv

from flask import (
    Flask, render_template, Response, jsonify,
    request, session, redirect, url_for
)

from emotion_detector import detect_emotion
from boredom_detector import is_bored
from question_gen import process_adaptive_quiz
from adaptive_scoring import calculate_adaptive_score_from_watch_data
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

load_dotenv()

app = Flask(__name__)
app.secret_key = "aether_secret_key"

# =====================================================
# GLOBAL CONFIG
# =====================================================
FPS = 5
last_time = time.time()
last_log_time = time.time()

# TRACKING GLOBALS
boredom_history = deque(maxlen=50) 
focus_trend = [] 

# --- CAMERA GLOBAL SETUP (Stays ON like a proctored exam) ---
# This fixes the hardware delay by keeping the camera open constantly.
camera = cv2.VideoCapture(0) 

print("🔹 Loading Whisper model...")
whisper_model = whisper.load_model("base")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
WATCH_DIR = os.path.join(STATIC_DIR, "watch_data")
TRANSCRIPT_DIR = os.path.join(STATIC_DIR, "transcripts")

os.makedirs(WATCH_DIR, exist_ok=True)
os.makedirs(TRANSCRIPT_DIR, exist_ok=True)

# =====================================================
# DATABASE
# =====================================================
DB_PATH = "users.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_performance_label(adaptive_score):
    """Get performance label based on adaptive score range."""
    if adaptive_score >= 80:
        return "High"
    elif adaptive_score >= 50:
        return "Average"
    elif adaptive_score >= 25:
        return "Need Improvement"
    else:
        return "Watch it again"

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        video_name TEXT,
        score INTEGER,
        total INTEGER,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS adaptive_scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        video_name TEXT,
        adaptive_score REAL,
        score_breakdown TEXT,
        engagement_level TEXT,
        explanation TEXT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, video_name)
    )
    """)
    conn.commit()
    conn.close()

init_db()

# =====================================================
# ROUTES
# =====================================================
@app.route("/")
def home():
    if "user_id" not in session: return redirect("/login")
    return redirect("/dashboard")

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session: return redirect("/login")

    video_files = [f for f in os.listdir(STATIC_DIR) if f.endswith(".mp4")]
    course_list = []
    
    # Fetch adaptive scores for this user
    conn = get_db()
    adaptive_scores_dict = {}
    adaptive_scores_rows = conn.execute(
        "SELECT video_name, adaptive_score, engagement_level, explanation FROM adaptive_scores WHERE user_id=?",
        (session["user_id"],)
    ).fetchall()
    
    for row in adaptive_scores_rows:
        # Recalculate label from score to ensure consistency (handles old records)
        performance_label = get_performance_label(row["adaptive_score"])
        adaptive_scores_dict[row["video_name"]] = {
            "score": row["adaptive_score"],
            "engagement_level": performance_label,
            "explanation": row["explanation"]
        }
    
    for v_file in video_files:
        json_path = os.path.join(WATCH_DIR, f"{v_file}_watch.json")
        progress = 0
        if os.path.exists(json_path):
            try:
                with open(json_path) as f:
                    d = json.load(f)
                    progress = min(100, int((len(d.get("events",[]))/10)))
            except: pass
            
        display_title = v_file.replace(".mp4", "").replace("_", " ").title()
        
        # Get adaptive score for this video if it exists
        adaptive_score_data = adaptive_scores_dict.get(v_file)
        if adaptive_score_data:
            # Format score for display
            adaptive_score_data["score_formatted"] = f"{adaptive_score_data['score']:.1f}"
        
        course_list.append({
            "filename": v_file, "title": display_title, "progress": progress,
            "status": "Completed" if progress > 90 else "In Progress",
            "adaptive_score": adaptive_score_data
        })

    scores = conn.execute("SELECT * FROM scores WHERE user_id=? ORDER BY timestamp DESC LIMIT 10", (session["user_id"],)).fetchall()
    conn.close()

    return render_template("dashboard.html", username=session["username"], videos=course_list, scores=scores, insight="Ready to learn.")

@app.route("/play/<filename>")
def play_video(filename):
    if "user_id" not in session: return redirect("/login")
    
    # RESET TRACKING FOR NEW SESSION
    global focus_trend, boredom_history
    focus_trend = [] 
    boredom_history.clear()
    
    session["current_video"] = filename
    return render_template("video.html", page="learn", filename=filename)

@app.route("/quiz_page")
def quiz_page():
    if "user_id" not in session: return redirect("/login")
    filename = session.get("current_video", "v.mp4")
    return render_template("video.html", page="quiz", filename=filename)

# =====================================================
# API ROUTES
# =====================================================
@app.route("/transcribe")
def transcribe_video():
    filename = session.get("current_video", "v.mp4")
    vid_path = os.path.join(STATIC_DIR, filename)
    trans_path = os.path.join(TRANSCRIPT_DIR, f"{filename}.json")

    if os.path.exists(trans_path):
        with open(trans_path, "r", encoding="utf-8") as f: return jsonify({"segments": json.load(f)})
    
    if not os.path.exists(vid_path): return jsonify({"segments": []})

    try:
        result = whisper_model.transcribe(vid_path, fp16=False)
        segments = [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in result["segments"]]
        with open(trans_path, "w", encoding="utf-8") as f: json.dump(segments, f, indent=4)
        return jsonify({"segments": segments})
    except:
        return jsonify({"segments": [{"start":0, "end":1, "text": "Transcript unavailable."}]})

@app.route("/save_watch_data", methods=["POST"])
def save_watch_data():
    filename = session.get("current_video", "v.mp4")
    
    # 1. Get existing watch data from frontend
    data = request.get_json()
    
    # 2. Add the Camera Boredom Data
    # We look at the global 'focus_trend' list. If score > 0.3, mark that second.
    bored_seconds = []
    if focus_trend:
        for i, score in enumerate(focus_trend):
            if score > 0.3: 
                bored_seconds.append(i) # 'i' is the second
    
    data["bored_segments"] = bored_seconds # Save to JSON

    # 3. Save to file
    save_path = os.path.join(WATCH_DIR, f"{filename}_watch.json")
    try:
        with open(save_path, "w", encoding="utf-8") as f: 
            json.dump(data, f, indent=4)
        return jsonify({"status": "saved"})
    except: 
        return jsonify({"status": "error"})

@app.route("/generate_quiz")
def generate_quiz():
    filename = session.get("current_video", "v.mp4")
    trans_path = os.path.join(TRANSCRIPT_DIR, f"{filename}.json")
    watch_path = os.path.join(WATCH_DIR, f"{filename}_watch.json")
    
    if not os.path.exists(trans_path): return jsonify({"questions": []})
    
    with open(trans_path) as f: transcript = json.load(f)
    
    events = []
    bored_segments = [] 
    duration = 100
    
    if os.path.exists(watch_path):
        with open(watch_path) as f:
            d = json.load(f)
            events = d.get("events", [])
            duration = d.get("duration", 100)
            bored_segments = d.get("bored_segments", []) # Load the list

    avg_boredom = 0.0
    if focus_trend:
        avg_boredom = sum(focus_trend) / len(focus_trend)

    # Pass 'bored_segments' to the generator function
    return jsonify(process_adaptive_quiz(
        transcript_data=transcript, 
        events=events, 
        duration=duration, 
        boredom_ratio=avg_boredom, 
        bored_segments=bored_segments
    ))

# --- UPDATED: DETAILED FEEDBACK (HTML OUTPUT) WITH ADAPTIVE SCORING ---
@app.route("/save_score", methods=["POST"])
def save_score():
    data = request.json
    filename = session.get("current_video", "Unknown Video")
    score = data["score"]
    total = data["total"]
    
    # 1. READ REAL WATCH DATA
    json_path = os.path.join(WATCH_DIR, f"{filename}_watch.json")
    is_speed = False
    is_skip = False
    wdata = {}
    adaptive_score_result = None
    
    if os.path.exists(json_path):
        try:
            with open(json_path) as f:
                wdata = json.load(f)
                for e in wdata.get("events", []):
                    if e["type"] == "speed" and e.get("rate", 1) > 1.5: is_speed = True
                
                duration = wdata.get("duration", 1)
                watched = set()
                for e in wdata.get("events", []):
                    if e["type"] == "timeupdate":
                        t = int(e["time"])
                        for i in range(t, t+5): watched.add(i)
                if (len([s for s in watched if s < duration]) / duration) < 0.85: is_skip = True
                
                # Calculate adaptive score
                adaptive_score_result = calculate_adaptive_score_from_watch_data(
                    wdata, score, total
                )
        except Exception as e:
            print(f"Error processing watch data: {e}")
            pass

    # 2. SAVE DB (save both raw quiz score and adaptive score)
    conn = get_db()
    conn.execute("INSERT INTO scores (user_id, video_name, score, total) VALUES (?, ?, ?, ?)", 
                 (session["user_id"], filename, score, total))
    
    # 3. SAVE ADAPTIVE SCORE (only if better than previous or doesn't exist)
    score_updated = False
    engagement_level = None
    
    if adaptive_score_result:
        user_id = session["user_id"]
        new_adaptive_score = adaptive_score_result["score"]
        
        # Check if adaptive score already exists for this user+video
        existing = conn.execute(
            "SELECT adaptive_score FROM adaptive_scores WHERE user_id=? AND video_name=?",
            (user_id, filename)
        ).fetchone()
        
        # Determine performance label based on adaptive score range
        engagement_level = get_performance_label(new_adaptive_score)
        
        should_update = True
        if existing:
            previous_score = existing["adaptive_score"]
            # Only update if new score is better (higher)
            if new_adaptive_score <= previous_score:
                should_update = False
        
        if should_update:
            score_breakdown = json.dumps(adaptive_score_result["components"])
            explanation = adaptive_score_result["explanation"]
            
            conn.execute("""
                INSERT OR REPLACE INTO adaptive_scores 
                (user_id, video_name, adaptive_score, score_breakdown, engagement_level, explanation)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (user_id, filename, new_adaptive_score, score_breakdown, engagement_level, explanation))
            score_updated = True
    
    conn.commit()
    conn.close()

    # 3. DETAILED AI FEEDBACK GENERATION (HTML FORMAT)
    avg_boredom = sum(focus_trend)/len(focus_trend) if focus_trend else 0.0
    
    # Include adaptive score in feedback prompt
    adaptive_score_text = ""
    if adaptive_score_result:
        adaptive_score_text = f"\n- Adaptive Score: {adaptive_score_result['score']}/100\n- Score Explanation: {adaptive_score_result['explanation']}"
    
    try:
        # Using 8b-instant for speed
        llm = ChatGroq(groq_api_key=os.getenv("GROQ_API_KEY"), model_name="llama-3.1-8b-instant")
        
        # New Prompt requesting HTML Cards
        prompt = f"""
        Role: You are an expert Academic Mentor.
        Task: Analyze the student's session and provide specific feedback.
        
        Data:
        - Quiz Score: {score}/{total}
        - High Speed Watch: {is_speed}
        - Content Skipped: {is_skip}
        - Boredom Level: {avg_boredom:.2f} (High > 0.3){adaptive_score_text}
        
        OUTPUT RULES:
        1. Output ONLY Raw HTML code. Do NOT use Markdown (no ```html).
        2. Do NOT write "Student Name" or introductions. Start directly with the div cards.
        3. Use this EXACT structure with 4 separate cards:
        
        <div class="feedback-card performance">
            <h4>📊 Performance Analysis</h4>
            <p>[Your analysis of their score here]</p>
        </div>
        
        <div class="feedback-card behavior">
            <h4>👁️ Behavioral Insight</h4>
            <p>[Comment on whether they skipped or were bored]</p>
        </div>
        
        <div class="feedback-card advice">
            <h4>💡 Actionable Advice</h4>
            <p>[A specific tip to improve]</p>
        </div>
        
        <div class="feedback-card motivation">
            <h4>🚀 Motivation</h4>
            <p>[A short inspiring closing message]</p>
        </div>
        """
        
        feedback = llm.invoke(prompt).content.replace('```html', '').replace('```', '')
    except: 
        feedback = "<div class='feedback-card'><h4>Analysis</h4><p>Good effort! Keep focusing on the details.</p></div>"

    response_data = {
        "status": "saved",
        "feedback": feedback,
        "is_speed": is_speed,
        "is_skip": is_skip,
        "boredom_trend": focus_trend 
    }
    
    # Add adaptive score to response
    if adaptive_score_result:
        response_data["adaptive_score"] = adaptive_score_result["score"]
        response_data["adaptive_score_explanation"] = adaptive_score_result["explanation"]
        response_data["adaptive_score_components"] = adaptive_score_result["components"]
        response_data["engagement_level"] = engagement_level
        response_data["video_name"] = filename
        response_data["score_updated"] = score_updated
    
    return jsonify(response_data)

@app.route("/get_adaptive_score/<video_name>")
def get_adaptive_score(video_name):
    """Get adaptive score for a specific video for the current user."""
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    conn = get_db()
    row = conn.execute(
        "SELECT adaptive_score, engagement_level, explanation FROM adaptive_scores WHERE user_id=? AND video_name=?",
        (session["user_id"], video_name)
    ).fetchone()
    conn.close()
    
    if row:
        # Recalculate label from score to ensure consistency
        performance_label = get_performance_label(row["adaptive_score"])
        return jsonify({
            "adaptive_score": row["adaptive_score"],
            "engagement_level": performance_label,
            "explanation": row["explanation"],
            "exists": True
        })
    else:
        return jsonify({"exists": False})

@app.route("/chat", methods=["POST"])
def chat():
    user_q = request.json.get("question", "")
    filename = session.get("current_video", "v.mp4")
    trans_path = os.path.join(TRANSCRIPT_DIR, f"{filename}.json")
    if not os.path.exists(trans_path): return jsonify({"answer": "No context."})
    
    with open(trans_path) as f: trans = json.load(f)
    # Optimized: Limit context to 10k chars for speed
    context = " ".join([s["text"] for s in trans])[:10000]
    
    # Optimized: Using 8b-instant for fast chat response
    llm = ChatGroq(groq_api_key=os.getenv("GROQ_API_KEY"), model_name="llama-3.1-8b-instant")
    chain = ChatPromptTemplate.from_template("Context: {context}\nQ: {question}") | llm
    return jsonify({"answer": chain.invoke({"context": context, "question": user_q}).content})

@app.route("/register", methods=["POST"])
def register():
    try:
        conn = get_db()
        conn.execute("INSERT INTO users (username, password) VALUES (?, ?)", (request.form["username"], request.form["password"]))
        conn.commit()
        return redirect("/login")
    except: return "Username taken."

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (request.form["username"], request.form["password"])).fetchone()
        if user:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect("/dashboard")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

@app.route("/download_notes")
def download_notes():
    filename = session.get("current_video", "v.mp4")
    trans_path = os.path.join(TRANSCRIPT_DIR, f"{filename}.json")
    
    if not os.path.exists(trans_path):
        return jsonify({"error": "No transcript found. Watch the video first."})

    # 1. Load Transcript
    with open(trans_path) as f:
        transcript = json.load(f)
    
    full_text = " ".join([t["text"] for t in transcript])[:15000] # Limit length

    # 2. Ask AI to Summarize
    try:
        llm = ChatGroq(
            groq_api_key=os.getenv("GROQ_API_KEY"),
            model_name="llama-3.1-8b-instant",
            temperature=0.3
        )
        
        prompt = f"""
        Create a structured study guide based on this lecture content:
        "{full_text}"

        Format it nicely with:
        1. 📌 Lecture Summary (3-4 sentences)
        2. 🔑 Key Definitions (Bullet points)
        3. 🧠 Core Concepts Explained
        4. ❓ Potential Exam Questions
        
        Do not use markdown symbols like ** or ##. Just clean text.
        """
        
        response = llm.invoke(prompt)
        notes_content = response.content
        
        return jsonify({"notes": notes_content, "filename": f"{filename}_Notes.txt"})

    except Exception as e:
        print(f"Notes Error: {e}")
        return jsonify({"error": "AI could not generate notes."})

# =====================================================
# CAMERA GENERATOR (GLOBAL LOGIC)
# =====================================================
def gen_frames():
    global last_time, last_log_time
    
    # Camera is already open globally! No startup delay.
    while True:
        success, frame = camera.read()
        if not success:
            break
        
        current_time = time.time()
        results = []

        if current_time - last_time >= 1 / FPS:
            try: results = detect_emotion(frame)
            except: pass
            last_time = current_time

        frame_bored_val = 0
        for res in results:
            if "box" in res:
                x, y, w, h = res["box"]
                emotion = res["emotion"]
                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 255), 2)
                cv2.putText(frame, f"{emotion}", (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                if emotion in ["Sad", "Neutral", "Fear", "Disgust"]:
                    frame_bored_val = 1
        
        boredom_history.append(frame_bored_val)
        current_bored_score = sum(boredom_history) / len(boredom_history) if boredom_history else 0.0

        if current_time - last_log_time >= 1.0:
            focus_trend.append(current_bored_score)
            last_log_time = current_time

        status_text = "Status: Active" if current_bored_score < 0.3 else "Status: Bored"
        color = (0, 255, 0) if current_bored_score < 0.3 else (0, 0, 255)
        cv2.putText(frame, f"{status_text} ({current_bored_score:.2f})", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        
        try:
            _, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        except GeneratorExit:
            # Client disconnected
            break

@app.route("/video_feed")
def video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == "__main__":
    app.run(debug=True)