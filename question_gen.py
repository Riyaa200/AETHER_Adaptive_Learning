import os
import json
import random
import time
import re
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

load_dotenv()

# =====================================================
# LLM SETUP
# =====================================================
def get_llm():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key: raise ValueError("GROQ_API_KEY missing")
    return ChatGroq(groq_api_key=api_key, model_name="llama-3.1-8b-instant", temperature=0.3)

# =====================================================
# PROMPTS (FIXED)
# =====================================================
# FIX: The example options now say "Option Text" so the AI doesn't just write "A, B, C, D"
quiz_prompt = ChatPromptTemplate.from_template("""
Text: "{text}"

Generate {num_questions} multiple-choice questions based on the text above.
Output ONLY a raw JSON list. No markdown, no explanations.

Format:
[
  {{
    "question": "The actual question text?",
    "options": ["Detailed Option 1", "Detailed Option 2", "Detailed Option 3", "Detailed Option 4"],
    "correct_answer": "Detailed Option 1"
  }}
]
""")

# Topic Summarizer Prompt
topic_prompt = ChatPromptTemplate.from_template("""
Identify the key technical topics in this text.
TEXT: "{text}"
Output ONLY a comma-separated list of the top 3-4 topics (e.g. "Recursion, Time Complexity").
If the text is empty or meaningless, output "None".
""")

# =====================================================
# HELPER FUNCTIONS
# =====================================================
def generate_questions_with_groq(text, num_questions, retries=1):
    if num_questions <= 0: return []
    llm = get_llm()
    
    for attempt in range(retries + 1):
        try:
            response = (quiz_prompt | llm).invoke({"text": text, "num_questions": num_questions})
            content = response.content.strip()
            
            # Robust JSON extraction
            match = re.search(r'\[.*\]', content, re.DOTALL)
            if match: content = match.group(0)
            
            data = json.loads(content)
            
            questions = []
            for q in data:
                original_options = q["options"]
                if len(original_options) < 4: continue
                
                # Copy and Shuffle
                shuffled = original_options.copy()
                random.shuffle(shuffled)
                
                correct = q["correct_answer"]
                correct_index = 0
                
                # --- ROBUST MAPPING LOGIC (Restored from your old code) ---
                # 1. Handle if AI gave "A", "B", "C", "D" as the answer
                if correct in ["A", "B", "C", "D"]:
                    letter_idx = ["A", "B", "C", "D"].index(correct)
                    if letter_idx < len(original_options):
                        correct_text = original_options[letter_idx]
                        if correct_text in shuffled:
                            correct_index = shuffled.index(correct_text)
                # 2. Handle if AI gave the full text as the answer
                elif correct in shuffled:
                    correct_index = shuffled.index(correct)
                
                questions.append({
                    "question": q["question"], 
                    "options": shuffled, 
                    "correct_index": correct_index
                })
            
            return questions # Success
            
        except Exception as e:
            print(f"⚠️ Gen Attempt {attempt+1} Failed: {e}")
            if attempt < retries: time.sleep(1)
            else: return []

def summarize_topics(text):
    """Summarizes a block of text into a short list of topics."""
    if len(text) < 50: return "None"
    llm = get_llm()
    try:
        return (topic_prompt | llm).invoke({"text": text[:5000]}).content.replace('"', '').strip()
    except: return "Various Concepts"

def analyze_video_player_data(events, duration):
    """Identifies segments where user physically SKIPPED or sped up video."""
    timeline = [0] * int(duration + 5)
    for e in events:
        t = int(e["time"])
        if e["type"] == "timeupdate":
            for i in range(t, t+5): 
                if i < len(timeline): timeline[i] = 1
        elif e["type"] == "speed" and e.get("rate", 1) > 1.5:
            for i in range(t, t+10): 
                if i < len(timeline): timeline[i] = 2
    return [i for i, v in enumerate(timeline) if v in (0, 2)]

def get_text_from_seconds(transcript, seconds):
    sec_set = set(seconds)
    text = []
    seen = set()
    for seg in transcript:
        if any(s in sec_set for s in range(int(seg["start"]), int(seg["end"])+1)):
            if seg["text"] not in seen:
                text.append(seg["text"])
                seen.add(seg["text"])
    return " ".join(text)

# =====================================================
# MAIN PROCESS
# =====================================================
def process_adaptive_quiz(transcript_data, events, duration, boredom_ratio=0.0, bored_segments=[]):
    
    # 1. ANALYZE SOURCES
    skipped_indices = analyze_video_player_data(events, duration)
    
    missed_text = get_text_from_seconds(transcript_data, skipped_indices)
    bored_text = get_text_from_seconds(transcript_data, bored_segments)
    full_text = " ".join(t["text"] for t in transcript_data)

    # 2. SUMMARIZE TOPICS (SEPARATELY)
    print("⚡ Summarizing Skipped Topics...")
    topics_skipped = summarize_topics(missed_text)
    
    print("⚡ Summarizing Bored Topics...")
    topics_bored = summarize_topics(bored_text)

    # 3. GENERATE QUESTIONS
    final_questions = []

    # A. Missed Concepts (Red) - From Skips
    if len(missed_text) > 50:
        print("⚡ Generating 'Missed Concepts'...")
        qs = generate_questions_with_groq(missed_text[:10000], 4)
        for q in qs: q.update({'type': "Missed Concept", 'color': "#ef4444"})
        final_questions += qs

    # B. Attention Checks (Orange) - From Camera Boredom
    if len(bored_text) > 50:
        print("⚡ Generating 'Attention Checks'...")
        qs = generate_questions_with_groq(bored_text[:10000], 3)
        for q in qs: q.update({'type': "Attention Check", 'color': "#f59e0b"})
        final_questions += qs

    # C. Review Questions (Blue)
    rem = 10 - len(final_questions)
    if rem > 0:
        print(f"⚡ Generating {rem} 'Review Questions'...")
        # Retry logic guarantees we get questions even if AI hiccups
        qs = generate_questions_with_groq(full_text[:10000], rem, retries=2) 
        for q in qs: q.update({'type': "Review Question", 'color': "#3b82f6"})
        final_questions += qs

    print(f"🏁 Total Questions Generated: {len(final_questions)}")

    return {
        "questions": final_questions[:10],
        "boredom_ratio": boredom_ratio,
        "topics_skipped": topics_skipped, # Sent separately
        "topics_bored": topics_bored      # Sent separately
    }