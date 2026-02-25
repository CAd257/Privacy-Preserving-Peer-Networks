from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import random
import base64
import time
from google import genai
import os

# Set static_folder to '.' so Flask can serve index.html from the same folder
app = Flask(__name__, static_folder='.')
CORS(app) 

# ==========================================
# 🤖 AI CONFIGURATION (NEW SDK)
# ==========================================
# IMPORTANT: Replace with your actual API key
client = genai.Client(api_key="AIzaSyCm3rfIUZIKlJLnHe7-ajkbAsO2b6Mn46w")

# ==========================================
# 🔒 CRYPTOGRAPHIC UTILITIES
# ==========================================
PRIME = 10**12 + 39 
P = 23   
G = 5

def generate_shares(secret, n=3, k=2):
    coefficients = [secret] + [random.randint(0, PRIME - 1) for _ in range(k - 1)]
    return [(x, sum(c * (x ** i) for i, c in enumerate(coefficients)) % PRIME) for x in range(1, n + 1)]

def recover_secret(shares):
    if len(shares) < 2: return None
    x_s, y_s = zip(*shares)
    secret = 0
    for j in range(len(shares)):
        num, den = 1, 1
        for m in range(len(shares)):
            if j == m: continue
            num = (num * (-x_s[m])) % PRIME
            den = (den * (x_s[j] - x_s[m])) % PRIME
        secret = (secret + y_s[j] * num * pow(den, -1, PRIME)) % PRIME
    return secret

def string_to_int(text): 
    return int.from_bytes(text.encode(), 'big')

def encrypt_decrypt(text, key): 
    return "".join([chr(ord(c) ^ key) for c in text])

# ==========================================
# 🌐 GLOBAL STATE FOR PEER NETWORK
# ==========================================
waiting_room = {"shares": None, "match_found": False}
shared_chat_log = []

# ==========================================
# 🚀 API ENDPOINTS
# ==========================================

@app.route('/')
def serve_dashboard():
    """Serves the frontend dashboard directly from Flask"""
    return send_from_directory('.', 'index.html')

@app.route('/api/match', methods=['POST'])
def match_peer():
    global waiting_room, shared_chat_log
    data = request.json
    user_condition = data.get('condition', '').lower()
    my_shares = generate_shares(string_to_int(user_condition))
    
    # 1. First person arrives
    if waiting_room["shares"] is None:
        waiting_room["shares"] = my_shares
        waiting_room["match_found"] = False
        shared_chat_log = [] # Clear old chat history
        return jsonify({"status": "waiting", "message": "Waiting for peer..."})
    
    # 2. Second person arrives: Do the SMPC math!
    else:
        waiting_shares = waiting_room["shares"]
        diff_shares = [(my_shares[i][0], (my_shares[i][1] - waiting_shares[i][1]) % PRIME) for i in range(len(my_shares))]
        
        if recover_secret(diff_shares) == 0:
            waiting_room["match_found"] = True 
            waiting_room["shares"] = None # Clear room
            return jsonify({"status": "success", "message": "Match Confirmed!"})
        else:
            waiting_room["shares"] = None # Kick them out if no match to protect privacy
            return jsonify({"status": "failed", "message": "No Match Found."})

@app.route('/api/check_waiting', methods=['GET'])
def check_waiting():
    """Endpoint for Device A to check if Device B arrived"""
    if waiting_room["match_found"]:
        return jsonify({"status": "matched"})
    return jsonify({"status": "waiting"})

@app.route('/api/handshake', methods=['GET'])
def handshake():
    # Simulated DH Handshake for the prototype
    mock_shared_key = 16 
    return jsonify({"status": "tunnel_open", "shared_key": mock_shared_key})

@app.route('/api/peer_chat', methods=['POST', 'GET'])
def peer_chat():
    global shared_chat_log
    if request.method == 'POST':
        data = request.json
        shared_chat_log.append({
            "ciphertext": data.get('message'),
            "sender_id": data.get('sender_id') 
        })
        return jsonify({"status": "sent"})
    
    if request.method == 'GET':
        return jsonify({"messages": shared_chat_log})

@app.route('/api/ai_chat', methods=['POST'])
def ai_chat():
    data = request.json
    encrypted_msg = data.get('message')
    key = data.get('key')
    
    decrypted_msg = encrypt_decrypt(encrypted_msg, key)
    
    try:
        prompt = f"""You are an empathetic, professional, and comforting AI mental health mentor. 
        A user on a secure platform just said: "{decrypted_msg}"
        Respond to them in a supportive, conversational, and realistic way. Do not be overly robotic. Keep your response to 1-3 sentences."""
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt
        )
        reply = response.text.strip()
    except Exception as e:
        print(f"AI Error: {e}")
        reply = "I'm having a little trouble connecting to my network right now, but please know I am here and listening."
    
    encrypted_reply = encrypt_decrypt(reply, key)
    network_ciphertext = base64.b64encode(encrypted_reply.encode()).decode()
    
    return jsonify({
        "network_layer_sees": network_ciphertext,
        "encrypted_reply": encrypted_reply
    })

if __name__ == '__main__':
    # Host 0.0.0.0 allows other devices on your Wi-Fi to connect!
    app.run(host='0.0.0.0', port=5000, debug=True)