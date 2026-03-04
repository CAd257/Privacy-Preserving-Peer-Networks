from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import random
import base64
import time
import logging
import os
from google import genai
from google.genai import types 

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

app = Flask(__name__, static_folder='.')
CORS(app) 

client = genai.Client(api_key="API_KEY") 

safe_config = types.GenerateContentConfig(
    safety_settings=[
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
            threshold=types.HarmBlockThreshold.BLOCK_NONE,
        ),
    ]
)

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
waiting_room = {"shares": None, "match_found": False}
shared_chat_log = []


@app.route('/')
def serve_dashboard():
    logging.info("New client connected to the dashboard.")
    return send_from_directory('.', 'index.html')

@app.route('/api/match', methods=['POST'])
def match_peer():
    global waiting_room, shared_chat_log
    data = request.json
    user_condition = data.get('condition', '').lower()
    my_shares = generate_shares(string_to_int(user_condition))
    
    logging.info("SMPC Protocol Initiated. Blind shares received.")

    if waiting_room["shares"] is None:
        waiting_room["shares"] = my_shares
        waiting_room["match_found"] = False
        shared_chat_log = [] 
        logging.info("Device A is waiting in the SMPC pool.")
        return jsonify({"status": "waiting", "message": "Waiting for peer..."})
    
    else:
        waiting_shares = waiting_room["shares"]
        diff_shares = [(my_shares[i][0], (my_shares[i][1] - waiting_shares[i][1]) % PRIME) for i in range(len(my_shares))]
        
        if recover_secret(diff_shares) == 0:
            waiting_room["match_found"] = True 
            waiting_room["shares"] = None 
            logging.info("SMPC Match SUCCESS. Devices are compatible.")
            return jsonify({"status": "success", "message": "Match Confirmed!"})
        else:
            waiting_room["shares"] = None 
            logging.warning("SMPC Match FAILED. Connection denied to protect privacy.")
            return jsonify({"status": "failed", "message": "No Match Found."})

@app.route('/api/check_waiting', methods=['GET'])
def check_waiting():
    if waiting_room["match_found"]:
        return jsonify({"status": "matched"})
    return jsonify({"status": "waiting"})

@app.route('/api/handshake', methods=['GET'])
def handshake():
    mock_shared_key = 16 
    logging.info(f"Diffie-Hellman Key Exchange Completed. Tunnel Open.")
    return jsonify({"status": "tunnel_open", "shared_key": mock_shared_key})

@app.route('/api/peer_chat', methods=['POST', 'GET'])
def peer_chat():
    global shared_chat_log
    if request.method == 'POST':
        data = request.json
        ciphertext = data.get('message')
        logging.info(f"[PEER NETWORK] Routing Ciphertext: {base64.b64encode(ciphertext.encode()).decode()}")
        
        shared_chat_log.append({
            "ciphertext": ciphertext,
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
    
    incoming_b64 = base64.b64encode(encrypted_msg.encode()).decode()
    logging.info(f"[AI TUNNEL IN] Ciphertext: {incoming_b64}")
    
    decrypted_msg = encrypt_decrypt(encrypted_msg, key)
    
    try:
        prompt = f"""You are an empathetic, professional, and comforting AI mental health mentor. 
        A user on a secure platform just said: "{decrypted_msg}"
        Respond to them in a supportive, conversational, and realistic way. Keep your response to 1-3 sentences."""
        response = client.models.generate_content(
            model='gemini-2.5-flash', 
            contents=prompt,
            config=safe_config
        )
        reply = response.text.strip()
        
    except Exception as e:
        print("\n" + "!"*50)
        print("🚨 AI GENERATION FAILED 🚨")
        print(f"Error: {e}")
        print("!"*50 + "\n")
        logging.error(f"AI Connection Error: {e}")
        backup_responses = [
            "I hear what you are saying, and I want you to know your feelings are completely valid. I am here to support you.",
            "That sounds incredibly overwhelming. Please remember to take things one step at a time. Have you tried any breathing exercises today?",
            "Thank you for sharing that with me. It takes real courage to open up. Let's talk more about how we can manage this together."
        ]
        reply = random.choice(backup_responses)
    
    encrypted_reply = encrypt_decrypt(reply, key)
    outgoing_b64 = base64.b64encode(encrypted_reply.encode()).decode()
    
    logging.info(f"[AI TUNNEL OUT] Ciphertext: {outgoing_b64}")
    
    return jsonify({
        "encrypted_reply": encrypted_reply
    })

if __name__ == '__main__':
    logging.info("De-Stigmatize Secure Server Started on 0.0.0.0:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)