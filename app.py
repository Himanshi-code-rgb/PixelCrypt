from flask import Flask, render_template, request, send_file, jsonify
from PIL import Image, ImageDraw, ImageFont
from stegano import lsb
from cryptography.fernet import Fernet
from flasgger import Swagger
import hashlib
import base64
import io
import random
import secrets
import string
import urllib.request
import json

app = Flask(__name__)

# Initialize Swagger documentation
swagger = Swagger(app)

# --- DYNAMIC MEME FETCHING HELPER ---

def fetch_external_meme(category: str) -> Image.Image:
    """
    Queries a public meme API (meme-api.com) to fetch a random meme based on the category.
    Downloads the image bytes in-memory and converts it to a PIL Image.
    If the API fails, rate-limits, or times out, it falls back to the local vector Smiley meme.
    """
    subreddits = {
        "funny": "funny",
        "dank": "dankmemes",
        "cats": "cats",
        "gaming": "gamingmemes",
        "anime": "animemes",
        "random": ""
    }
    
    sub = subreddits.get(category, "")
    api_url = f"https://meme-api.com/gimme/{sub}" if sub else "https://meme-api.com/gimme"
    
    try:
        # Step 1: Query the API JSON info. We set a timeout of 5 seconds to prevent hangs.
        req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode())
            img_url = data.get("url", "")
            
        if not img_url:
            raise ValueError("No image URL returned from API")
            
        # Step 2: Fetch the actual image binary bytes
        img_req = urllib.request.Request(img_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(img_req, timeout=5) as img_response:
            img_bytes = img_response.read()
            
        # Step 3: Load the binary data into Pillow in-memory using BytesIO
        img = Image.open(io.BytesIO(img_bytes))
        
        # Step 4: Format conversion and sizing
        # Convert image to RGB mode. This strips transparency (alpha channels) and color palettes,
        # ensuring we have clean, standard Red, Green, and Blue channels for LSB steganography.
        img = img.convert("RGB")
        
        # Resize to standard size (300x300) to keep pixel payload capacities consistent
        # and ensure fast network performance.
        img = img.resize((300, 300))
        return img
        
    except Exception as e:
        # Resiliency Fallback: Log the error and return a locally generated vector meme instead
        print(f"Error fetching external meme: {str(e)}. Falling back to local template.")
        return generate_meme_base()


# --- LOCAL VECTOR MEME TEMPLATE GENERATOR ---

MEME_CAPTIONS = [
    ("ONE DOES NOT SIMPLY", "DECRYPT THIS MEME"),
    ("I DON'T ALWAYS HIDE SECRET MESSAGES", "BUT WHEN I DO, I USE PIXELS"),
    ("WHAT IF I TOLD YOU", "THERE IS AES CIPHERTEXT IN THIS IMAGE"),
    ("ME ENCRYPTING MY CHATS", "STILL LOOKS LIKE A NORMAL MEME"),
    ("NOBODY SUSPECTS A THING", "IT'S JUST A MEME"),
    ("AGENT 007:", "SENDS MEME INSTANTLY"),
    ("HACKER THINKS HE SPYING", "BUT IT IS JUST DRAKE MEME")
]

def generate_meme_base():
    """
    Generates a simple, lightweight, hackathon-friendly meme template programmatically.
    To avoid dependencies on external file downloads, it uses Pillow to draw
    vector shapes representing recognizable meme layouts.
    """
    width, height = 300, 300
    
    # Try to load Arial font; fall back to the default system bitmap font if not found.
    try:
        font = ImageFont.truetype("arial.ttf", 12)
        bold_font = ImageFont.truetype("arial.ttf", 14)
    except IOError:
        font = ImageFont.load_default()
        bold_font = ImageFont.load_default()

    # Randomly select one of three simple meme template designs
    template_type = random.choice(["smiley", "drake", "gradient"])

    if template_type == "smiley":
        img = Image.new("RGB", (width, height), color=(30, 41, 59)) # Slate-800
        draw = ImageDraw.Draw(img)

        # Draw yellow smiley face
        draw.ellipse([80, 80, 220, 220], fill=(255, 200, 0), outline=(255, 255, 255), width=2)
        draw.ellipse([115, 120, 130, 135], fill=(0, 0, 0))
        draw.ellipse([170, 120, 185, 135], fill=(0, 0, 0))
        draw.arc([115, 135, 185, 185], start=0, end=180, fill=(0, 0, 0), width=4)

        top_txt, bottom_txt = random.choice(MEME_CAPTIONS)
        draw.text((width // 2, 25), top_txt, fill=(255, 255, 255), font=bold_font, anchor="mm")
        draw.text((width // 2, height - 25), bottom_txt, fill=(255, 255, 255), font=bold_font, anchor="mm")

    elif template_type == "drake":
        img = Image.new("RGB", (width, height), color=(20, 30, 40))
        draw = ImageDraw.Draw(img)

        # Left Column panels
        draw.rectangle([0, 0, 100, 150], fill=(239, 108, 0))
        draw.rectangle([0, 150, 100, 300], fill=(46, 125, 50))

        # Left Column icons
        draw.line([30, 55, 70, 95], fill=(255, 255, 255), width=5)
        draw.line([70, 55, 30, 95], fill=(255, 255, 255), width=5)
        draw.line([30, 225, 45, 245], fill=(255, 255, 255), width=5)
        draw.line([45, 245, 75, 205], fill=(255, 255, 255), width=5)

        draw.line([100, 0, 100, 300], fill=(255, 255, 255), width=2)
        draw.line([0, 150, 300, 150], fill=(255, 255, 255), width=2)

        draw.text((200, 75), "PLAINTEXT CHATS", fill=(255, 200, 200), font=font, anchor="mm")
        draw.text((200, 225), "ENCRYPTED PIXELS", fill=(200, 255, 200), font=font, anchor="mm")

    else:
        img = Image.new("RGB", (width, height), color=(15, 23, 42)) # Slate-900
        draw = ImageDraw.Draw(img)

        for i in range(10):
            draw.line([0, i * 30, i * 30, 300], fill=(59, 130, 246, 50), width=1)

        draw.rectangle([30, 100, 270, 200], outline=(99, 102, 241), width=2)
        draw.text((width // 2, 130), "WARNING: CLASSIFIED DATA", fill=(239, 68, 68), font=bold_font, anchor="mm")
        draw.text((width // 2, 170), "DO NOT DECRYPT", fill=(255, 255, 255), font=font, anchor="mm")

        draw.text((width // 2, 25), "TOP SECRET CHAT LOGS", fill=(148, 163, 184), font=font, anchor="mm")
        draw.text((width // 2, height - 25), "PIXELCRYPT SYSTEM v1.0", fill=(148, 163, 184), font=font, anchor="mm")

    return img


# --- PASSWORD GENERATION ---

PASSWORD_CHARS = string.ascii_uppercase + string.digits
PASSWORD_LENGTH = 6


def generate_password() -> str:
    """Generate a random 6-character uppercase alphanumeric password."""
    return "".join(secrets.choice(PASSWORD_CHARS) for _ in range(PASSWORD_LENGTH))


# --- CRYPTOGRAPHY HELPER FUNCTIONS ---

def derive_key(password: str) -> bytes:
    """
    Derives a 32-byte key from a text password using SHA-256,
    then base64-encodes it.
    """
    password_bytes = password.encode('utf-8')
    sha256_hash = hashlib.sha256(password_bytes).digest()
    fernet_key = base64.urlsafe_b64encode(sha256_hash)
    return fernet_key


def encrypt_message(message: str, password: str) -> str:
    """
    Encrypts a text message using the derived key and Fernet (AES-128 in CBC mode).
    """
    key = derive_key(password)
    fernet = Fernet(key)
    encrypted_bytes = fernet.encrypt(message.encode('utf-8'))
    return encrypted_bytes.decode('utf-8')


def decrypt_message(encrypted_token: str, password: str) -> str:
    """
    Decrypts the ciphertext token using the derived key.
    """
    key = derive_key(password)
    fernet = Fernet(key)
    decrypted_bytes = fernet.decrypt(encrypted_token.encode('utf-8'))
    return decrypted_bytes.decode('utf-8')


# --- TESTING UI CLIENT ROUTE ---
@app.route('/')
def home():
    """
    Serves the templates/index.html web page.
    This UI acts strictly as a test client to verify and interact with the backend APIs.
    """
    return render_template('index.html')


# --- API ENDPOINT 1: ENCODE AND GENERATE IMAGE ---
@app.route('/api/encode', methods=['POST'])
def api_encode():
    """
    Encode message inside a dynamically fetched or generated image.
    ---
    tags:
      - Steganography API
    summary: Encrypts text using AES and hides it inside a PNG image.
    description: Accepts a secret message and optional category. Generates a random 6-character uppercase alphanumeric password, encrypts the message with AES, fetches a random meme image from the internet based on the category, hides the ciphertext in the LSB of pixels, and returns the binary PNG image file. The generated password is returned in the X-Generated-Password response header.
    consumes:
      - application/x-www-form-urlencoded
      - multipart/form-data
    parameters:
      - name: message
        in: formData
        type: string
        required: true
        description: The secret plaintext message to encrypt and hide.
      - name: category
        in: formData
        type: string
        required: false
        enum: [random, funny, dank, cats, gaming, anime]
        description: The category of cover meme/image to fetch from the internet.
    responses:
      200:
        description: The generated PNG image with the hidden message. Response includes X-Generated-Password header.
        schema:
          type: file
        headers:
          X-Generated-Password:
            type: string
            description: Auto-generated 6-character uppercase alphanumeric decryption code.
      400:
        description: Missing required parameters.
      500:
        description: Internal encoding error.
    """
    message = request.form.get('message', '')
    category = request.form.get('category', 'random')

    if not message:
        return jsonify({"error": "Message parameter is required"}), 400

    try:
        password = generate_password()
        ciphertext = encrypt_message(message, password)
        
        # Evolved: Fetch a real image dynamically from the Reddit Meme-API based on category!
        base_image = fetch_external_meme(category)

        # Embed ciphertext in the image pixels
        encoded_image = lsb.hide(base_image, ciphertext)

        # Save to memory buffer
        img_io = io.BytesIO()
        encoded_image.save(img_io, 'PNG')
        img_io.seek(0)

        response = send_file(
            img_io,
            mimetype='image/png',
            as_attachment=True,
            download_name='encoded_image.png'
        )
        response.headers['X-Generated-Password'] = password
        return response
    except Exception as e:
        return jsonify({"error": f"Encoding failed: {str(e)}"}), 500


# --- API ENDPOINT 2: DECODE IMAGE ---
@app.route('/api/decode', methods=['POST'])
def api_decode():
    """
    Decode steganography image to extract and decrypt the secret message.
    ---
    tags:
      - Steganography API
    summary: Extracts and decrypts hidden messages from PNG images.
    description: Accepts an encoded PNG file and password, extracts the hidden steganographic bits, decrypts the extracted ciphertext using the password, and returns the plaintext as JSON.
    consumes:
      - multipart/form-data
    parameters:
      - name: file
        in: formData
        type: file
        required: true
        description: The encoded stego-image PNG file.
      - name: password
        in: formData
        type: string
        required: true
        description: The password key used to decrypt the hidden message.
    responses:
      200:
        description: The decrypted plaintext message.
        schema:
          type: object
          properties:
            message:
              type: string
              description: The decrypted secret plaintext text.
      400:
        description: Decryption failed, incorrect password, or invalid upload parameters.
      500:
        description: Internal decoding error.
    """
    password = request.form.get('password', '').strip().upper()
    if not password:
        return jsonify({"error": "Decryption code is required"}), 400
        
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400

    try:
        # Open uploaded image stream directly using Pillow
        uploaded_image = Image.open(file.stream)
        
        # Extract ciphertext
        extracted_ciphertext = lsb.reveal(uploaded_image)
        
        if not extracted_ciphertext:
            return jsonify({"error": "No hidden data found in this image."}), 400
            
        # Decrypt ciphertext
        try:
            decrypted_message = decrypt_message(extracted_ciphertext, password)
            # Return JSON response back to the client
            return jsonify({"message": decrypted_message})
        except Exception:
            return jsonify({"error": "Decryption failed! Incorrect password or corrupted image data."}), 400
            
    except Exception as e:
        return jsonify({"error": f"Failed to parse image file: {str(e)}"}), 400


if __name__ == '__main__':
    app.run(debug=True)
