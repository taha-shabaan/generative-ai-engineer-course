from flask import Flask, render_template, request, jsonify
import random
from datetime import datetime

app = Flask(__name__)

# Sample predefined greetings in multiple languages / tones
DEFAULT_GREETINGS = [
    {"text": "Hello", "lang": "English", "flag": "🇺🇸"},
    {"text": "Hola", "lang": "Spanish", "flag": "🇪🇸"},
    {"text": "Bonjour", "lang": "French", "flag": "🇫🇷"},
    {"text": "Ciao", "lang": "Italian", "flag": "🇮🇹"},
    {"text": "Konnichiwa", "lang": "Japanese", "flag": "🇯🇵"},
    {"text": "Namaste", "lang": "Hindi", "flag": "🇮🇳"},
    {"text": "Guten Tag", "lang": "German", "flag": "🇩🇪"},
    {"text": "Olá", "lang": "Portuguese", "flag": "🇧🇷"},
    {"text": "Annyeong", "lang": "Korean", "flag": "🇰🇷"},
    {"text": "Privet", "lang": "Russian", "flag": "🇷🇺"},
]

@app.route("/", methods=["GET", "POST"])
def index():
    greeting_result = None
    user_name = ""
    selected_lang = "English"
    custom_message = ""
    vibe = "friendly"
    
    if request.method == "POST":
        user_name = request.form.get("name", "").strip() or "Friend"
        selected_lang = request.form.get("language", "Hello")
        vibe = request.form.get("vibe", "friendly")
        
        # Craft personalized messages based on vibe
        vibe_phrases = {
            "friendly": f"It's wonderful to meet you! Hope you're having an extraordinary day.",
            "professional": f"Welcome to the portal. We trust this application meets your highest expectations.",
            "enthusiastic": f"BOOM! 🚀 So thrilled you're here! Let's build something legendary today!",
            "poetic": f"Like a gentle whisper on the morning breeze, your arrival brings quiet joy.",
            "pirate": f"Ahoy, {user_name}! Anchor aweigh and welcome aboard this digital vessel, arrr!"
        }
        
        phrase = vibe_phrases.get(vibe, vibe_phrases["friendly"])
        
        # If language is custom or one of the defaults
        greeting_result = {
            "salutation": selected_lang,
            "name": user_name,
            "message": phrase,
            "vibe": vibe,
            "timestamp": datetime.now().strftime("%B %d, %Y at %I:%M %p")
        }
    
    return render_template(
        "index.html", 
        greetings=DEFAULT_GREETINGS,
        result=greeting_result,
        user_name=user_name,
        selected_lang=selected_lang,
        vibe=vibe
    )

@app.route("/api/greet", methods=["POST"])
def api_greet():
    data = request.get_json() or {}
    name = data.get("name", "World").strip() or "World"
    lang = data.get("language", "Hello")
    
    return jsonify({
        "status": "success",
        "greeting": f"{lang}, {name}!",
        "server_time": datetime.now().isoformat()
    })

if __name__ == "__main__":
    app.run(debug=True, port=5000)
