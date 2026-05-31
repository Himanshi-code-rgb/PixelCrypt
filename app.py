from flask import Flask, render_template, request, send_file, jsonify, session, redirect, url_for
from PIL import Image, ImageDraw, ImageFont
from stegano import lsb
from cryptography.fernet import Fernet
from flasgger import Swagger
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import hashlib
import base64
import io
import random
import secrets
import string
import urllib.request
import json
import os
import sqlite3

app = Flask(__name__)
app.secret_key = 'pixelcrypt_secure_session_secret_key_9281'

# Initialize Swagger documentation
swagger = Swagger(app)

# --- SQLITE USER AUTHENTICATION DATABASE SETUP ---
DB_PATH = 'database.db'
UPLOAD_FOLDER = os.path.join('static', 'uploads', 'profile_pics')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def init_db():
    """Initializes local SQLite database, creates the users table, and migrates schema dynamically."""
    # Ensure static uploads directories exist
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    os.makedirs(os.path.join('static', 'uploads', 'messages'), exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Schema Migration: verify if profile_pic column exists
    cursor.execute("PRAGMA table_info(users)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'profile_pic' not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN profile_pic TEXT")
        print("Migrated database: added profile_pic column to users table.")

    # Create messaging tables
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS conversation_members (
            conversation_id INTEGER,
            user_id INTEGER,
            PRIMARY KEY (conversation_id, user_id),
            FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER,
            sender_id INTEGER,
            message_type TEXT NOT NULL,
            content TEXT NOT NULL,
            stego_password TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE,
            FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE
        )
    ''')
    # Create indexes for optimized startup querying
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversation_members_user_id ON conversation_members(user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id)")
        
    conn.commit()
    conn.close()

# Run database initialization at startup
init_db()

# --- ROUTE PROTECTION DECORATOR ---
def login_required(f):
    """Decorator to protect private views and API calls."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.path.startswith('/api/'):
                return jsonify({"error": "Unauthorized. Please log in."}), 401
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- COVERT-MEDIA CARRIER SYSTEM HELPER ---
CARRIERS_DIR = os.path.join(app.static_folder, 'carriers') if app.static_folder else 'static/carriers'
CATEGORIES = ['funny', 'gaming', 'anime', 'cats', 'travel', 'nature', 'food', 'lifestyle', 'business']

def generate_themed_cover(category: str, seed_idx: int) -> Image.Image:
    """
    Generates a visually appealing, category-themed cover image dynamically using Pillow.
    Uses linear/diagonal gradients, custom shapes, textures, and modern typography
    to look like a realistic digital card or wallpaper.
    """
    width, height = 600, 600
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    
    # Fonts
    try:
        title_font = ImageFont.truetype("arial.ttf", 22)
        sub_font = ImageFont.truetype("arial.ttf", 13)
        code_font = ImageFont.truetype("arial.ttf", 11)
    except IOError:
        title_font = ImageFont.load_default()
        sub_font = ImageFont.load_default()
        code_font = ImageFont.load_default()
        
    # Define palettes (start_color, end_color)
    palettes = {
        "funny": ((253, 224, 71), (249, 115, 22)),      # Yellow -> Orange
        "gaming": ((88, 28, 135), (219, 39, 119)),      # Indigo-Purple -> Neon Magenta
        "anime": ((251, 207, 232), (109, 40, 217)),     # Sakura Pink -> Deep Violet
        "cats": ((251, 191, 36), (120, 53, 4)),         # Amber -> Espresso
        "travel": ((56, 189, 248), (29, 78, 216)),      # Light Blue -> Royal Blue
        "nature": ((52, 211, 153), (6, 95, 70)),        # Mint Green -> Forest Green
        "food": ((254, 215, 170), (194, 65, 12)),       # Peach -> Rich Terracotta
        "lifestyle": ((253, 164, 186), (20, 184, 166)),  # Pink -> Calm Teal
        "business": ((71, 85, 105), (15, 23, 42)),      # Slate Gray -> Dark Slate-900
    }
    
    # Fallback palette
    start_color, end_color = palettes.get(category, ((30, 41, 59), (15, 23, 42)))
    
    # Make gradients unique based on seed_idx
    if seed_idx == 2:
        start_color, end_color = end_color, start_color
        grad_dir = "diagonal"
    elif seed_idx == 3:
        start_color = (
            (start_color[0] + end_color[0]) // 2,
            (start_color[1] + end_color[1]) // 2,
            (start_color[2] + end_color[2]) // 2
        )
        grad_dir = "vertical"
    else:
        grad_dir = "vertical"
        
    # Draw gradient
    if grad_dir == "vertical":
        for y in range(height):
            factor = y / height
            r = int(start_color[0] + (end_color[0] - start_color[0]) * factor)
            g = int(start_color[1] + (end_color[1] - start_color[1]) * factor)
            b = int(start_color[2] + (end_color[2] - start_color[2]) * factor)
            draw.line([(0, y), (width, y)], fill=(r, g, b))
    else:
        steps = width + height
        for d in range(steps):
            factor = d / steps
            r = int(start_color[0] + (end_color[0] - start_color[0]) * factor)
            g = int(start_color[1] + (end_color[1] - start_color[1]) * factor)
            b = int(start_color[2] + (end_color[2] - start_color[2]) * factor)
            x1 = max(0, d - height)
            y1 = min(d, height)
            x2 = min(d, width)
            y2 = max(0, d - width)
            draw.line([(x1, y1), (x2, y2)], fill=(r, g, b), width=2)
            
    # Add subtle background patterns
    if seed_idx == 1:
        grid_spacing = 40
        for x in range(0, width, grid_spacing):
            draw.line([(x, 0), (x, height)], fill=(255, 255, 255, 20), width=1)
        for y in range(0, height, grid_spacing):
            draw.line([(0, y), (width, y)], fill=(255, 255, 255, 20), width=1)
    elif seed_idx == 2:
        stripe_spacing = 50
        for d in range(-height, width, stripe_spacing):
            draw.line([(d, 0), (d + height, height)], fill=(255, 255, 255, 15), width=2)
    elif seed_idx == 3:
        for r in range(100, 500, 80):
            draw.ellipse([width//2 - r, height//2 - r, width//2 + r, height//2 + r], outline=(255, 255, 255, 15), width=2)
            
    # Draw themed vector graphics depending on category and seed_idx
    if category == "funny":
        if seed_idx == 1:
            draw.ellipse([180, 150, 420, 390], fill=(253, 224, 71), outline=(251, 191, 36), width=4)
            draw.ellipse([230, 210, 260, 240], fill=(30, 41, 59))
            draw.ellipse([340, 210, 370, 240], fill=(30, 41, 59))
            draw.arc([230, 230, 370, 330], start=0, end=180, fill=(30, 41, 59), width=8)
        elif seed_idx == 2:
            draw.polygon([(150, 180), (450, 180), (450, 340), (280, 340), (200, 400), (230, 340), (150, 340)], fill=(255, 255, 255), outline=(249, 115, 22), width=4)
            draw.ellipse([280, 240, 300, 265], fill=(249, 115, 22))
            draw.rectangle([285, 210, 295, 235], fill=(249, 115, 22))
        else:
            draw.ellipse([150, 150, 450, 450], outline=(255, 255, 255), width=10)
            draw.ellipse([200, 200, 400, 400], fill=(249, 115, 22))
            draw.ellipse([250, 250, 350, 350], fill=(253, 224, 71))
            
    elif category == "gaming":
        if seed_idx == 1:
            draw.ellipse([150, 200, 280, 400], fill=(30, 41, 59), outline=(6, 182, 212), width=4)
            draw.ellipse([320, 200, 450, 400], fill=(30, 41, 59), outline=(6, 182, 212), width=4)
            draw.rectangle([210, 220, 390, 360], fill=(30, 41, 59))
            draw.line([(210, 220), (390, 220)], fill=(6, 182, 212), width=4)
            draw.line([(210, 360), (390, 360)], fill=(6, 182, 212), width=4)
            draw.rectangle([190, 270, 230, 290], fill=(6, 182, 212))
            draw.rectangle([200, 260, 220, 300], fill=(6, 182, 212))
            draw.ellipse([360, 270, 380, 290], fill=(219, 39, 119))
            draw.ellipse([385, 290, 405, 310], fill=(219, 39, 119))
            draw.ellipse([385, 250, 405, 270], fill=(219, 39, 119))
            draw.ellipse([410, 270, 430, 290], fill=(219, 39, 119))
        elif seed_idx == 2:
            center_x, center_y = 300, 300
            draw.ellipse([center_x - 120, center_y - 120, center_x + 120, center_y + 120], outline=(6, 182, 212), width=3)
            draw.ellipse([center_x - 60, center_y - 60, center_x + 60, center_y + 60], outline=(219, 39, 119), width=2)
            draw.ellipse([center_x - 10, center_y - 10, center_x + 10, center_y + 10], fill=(6, 182, 212))
            draw.line([(center_x - 160, center_y), (center_x - 70, center_y)], fill=(6, 182, 212), width=3)
            draw.line([(center_x + 70, center_y), (center_x + 160, center_y)], fill=(6, 182, 212), width=3)
            draw.line([(center_x, center_y - 160), (center_x, center_y - 70)], fill=(6, 182, 212), width=3)
            draw.line([(center_x, center_y + 70), (center_x, center_y + 160)], fill=(6, 182, 212), width=3)
        else:
            draw.polygon([(200, 150), (400, 150), (370, 240), (400, 320), (380, 450), (220, 450), (200, 320), (230, 240)], fill=(15, 23, 42), outline=(6, 182, 212), width=4)
            draw.polygon([(230, 180), (370, 180), (350, 250), (250, 250)], fill=(219, 39, 119))
            
    elif category == "anime":
        if seed_idx == 1:
            draw.ellipse([200, 150, 400, 350], fill=(255, 253, 224))
            draw.ellipse([240, 150, 440, 350], fill=start_color)
            stars = [(150, 120), (450, 180), (180, 400), (420, 380), (280, 100)]
            for sx, sy in stars:
                draw.polygon([(sx, sy-6), (sx+2, sy-2), (sx+6, sy), (sx+2, sy+2), (sx, sy+6), (sx-2, sy+2), (sx-6, sy), (sx-2, sy-2)], fill=(255, 255, 255))
        elif seed_idx == 2:
            draw.arc([150, 200, 450, 400], start=200, end=340, fill=(255, 255, 255), width=10)
            draw.ellipse([240, 220, 360, 340], fill=(109, 40, 217), outline=(255, 255, 255), width=3)
            draw.ellipse([275, 255, 325, 305], fill=(15, 23, 42))
            draw.ellipse([265, 240, 290, 265], fill=(255, 255, 255))
            draw.ellipse([310, 280, 325, 295], fill=(255, 255, 255))
        else:
            draw.ellipse([220, 250, 380, 410], fill=(251, 207, 232))
            draw.rectangle([240, 320, 255, 450], fill=(109, 40, 217))
            draw.rectangle([345, 320, 360, 450], fill=(109, 40, 217))
            draw.rectangle([210, 305, 390, 320], fill=(109, 40, 217))
            draw.rectangle([200, 285, 400, 300], fill=(109, 40, 217))
            
    elif category == "cats":
        if seed_idx == 1:
            draw.ellipse([180, 200, 420, 420], fill=(251, 191, 36), outline=(120, 53, 4), width=4)
            draw.polygon([(190, 220), (160, 120), (250, 190)], fill=(251, 191, 36), outline=(120, 53, 4), width=4)
            draw.polygon([(410, 220), (440, 120), (350, 190)], fill=(251, 191, 36), outline=(120, 53, 4), width=4)
            draw.ellipse([230, 270, 260, 300], fill=(120, 53, 4))
            draw.ellipse([340, 270, 370, 300], fill=(120, 53, 4))
            draw.polygon([(290, 315), (310, 315), (300, 325)], fill=(120, 53, 4))
            draw.line([(150, 320), (100, 310)], fill=(120, 53, 4), width=3)
            draw.line([(150, 335), (90, 335)], fill=(120, 53, 4), width=3)
            draw.line([(450, 320), (500, 310)], fill=(120, 53, 4), width=3)
            draw.line([(450, 335), (510, 335)], fill=(120, 53, 4), width=3)
        elif seed_idx == 2:
            draw.ellipse([220, 270, 380, 410], fill=(120, 53, 4))
            draw.ellipse([180, 200, 230, 260], fill=(120, 53, 4))
            draw.ellipse([245, 170, 295, 230], fill=(120, 53, 4))
            draw.ellipse([305, 170, 355, 230], fill=(120, 53, 4))
            draw.ellipse([370, 200, 420, 260], fill=(120, 53, 4))
        else:
            draw.ellipse([200, 150, 400, 350], fill=(251, 191, 36))
            draw.ellipse([270, 300, 330, 430], fill=(120, 53, 4))
            draw.ellipse([280, 250, 320, 310], fill=(120, 53, 4))
            draw.polygon([(282, 260), (275, 235), (295, 252)], fill=(120, 53, 4))
            draw.polygon([(318, 260), (325, 235), (305, 252)], fill=(120, 53, 4))
            draw.arc([230, 340, 290, 420], start=90, end=270, fill=(120, 53, 4), width=6)
            
    elif category == "travel":
        if seed_idx == 1:
            draw.polygon([(50, 450), (250, 250), (450, 450)], fill=(30, 41, 59))
            draw.polygon([(200, 450), (400, 200), (580, 450)], fill=(15, 23, 42))
            draw.polygon([(210, 290), (250, 250), (290, 290), (270, 280), (250, 295), (230, 280)], fill=(255, 255, 255))
            draw.polygon([(366, 250), (400, 200), (434, 250), (420, 240), (400, 255), (380, 240)], fill=(255, 255, 255))
        elif seed_idx == 2:
            center_x, center_y = 300, 300
            draw.ellipse([center_x - 120, center_y - 120, center_x + 120, center_y + 120], outline=(255, 255, 255), width=4)
            draw.ellipse([center_x - 130, center_y - 130, center_x + 130, center_y + 130], outline=(255, 255, 255), width=1)
            draw.polygon([(center_x, center_y - 100), (center_x + 20, center_y), (center_x, center_y + 10), (center_x - 20, center_y)], fill=(239, 68, 68))
            draw.polygon([(center_x, center_y + 100), (center_x + 20, center_y), (center_x, center_y - 10), (center_x - 20, center_y)], fill=(255, 255, 255))
            draw.text((center_x, center_y - 150), "N", fill=(255, 255, 255), font=sub_font, anchor="mm")
            draw.text((center_x, center_y + 150), "S", fill=(255, 255, 255), font=sub_font, anchor="mm")
        else:
            center_x, center_y = 300, 300
            draw.ellipse([center_x - 100, center_y - 100, center_x + 100, center_y + 100], outline=(255, 255, 255, 40), width=2)
            draw.line([(center_x - 100, center_y), (center_x + 100, center_y)], fill=(255, 255, 255, 40), width=2)
            draw.polygon([(260, 290), (300, 220), (340, 290), (300, 275)], fill=(255, 255, 255))
            draw.polygon([(220, 250), (380, 250), (300, 260)], fill=(255, 255, 255))
            
    elif category == "nature":
        if seed_idx == 1:
            draw.ellipse([-50, 380, 400, 600], fill=(6, 78, 59))
            draw.ellipse([200, 350, 650, 600], fill=(6, 95, 70))
            draw.polygon([(120, 260), (90, 380), (150, 380)], fill=(16, 185, 129))
            draw.polygon([(120, 200), (100, 280), (140, 280)], fill=(16, 185, 129))
            draw.rectangle([115, 380, 125, 410], fill=(120, 53, 4))
            draw.polygon([(420, 230), (390, 350), (450, 350)], fill=(52, 211, 153))
            draw.polygon([(420, 170), (400, 250), (440, 250)], fill=(52, 211, 153))
            draw.rectangle([415, 350, 425, 380], fill=(120, 53, 4))
        elif seed_idx == 2:
            center_x, center_y = 300, 300
            draw.polygon([(center_x, center_y - 160), (center_x + 80, center_y - 50), (center_x + 90, center_y + 60), (center_x, center_y + 130), (center_x - 90, center_y + 60), (center_x - 80, center_y - 50)], fill=(6, 95, 70), outline=(52, 211, 153), width=4)
            draw.line([(center_x, center_y - 160), (center_x, center_y + 180)], fill=(52, 211, 153), width=4)
            draw.line([(center_x, center_y - 80), (center_x + 50, center_y - 110)], fill=(52, 211, 153), width=3)
            draw.line([(center_x, center_y - 80), (center_x - 50, center_y - 110)], fill=(52, 211, 153), width=3)
            draw.line([(center_x, center_y), (center_x + 65, center_y - 30)], fill=(52, 211, 153), width=3)
            draw.line([(center_x, center_y), (center_x - 65, center_y - 30)], fill=(52, 211, 153), width=3)
            draw.line([(center_x, center_y + 80), (center_x + 55, center_y + 50)], fill=(52, 211, 153), width=3)
            draw.line([(center_x, center_y + 80), (center_x - 55, center_y + 50)], fill=(52, 211, 153), width=3)
        else:
            draw.ellipse([200, 220, 400, 420], fill=(253, 224, 71))
            draw.rectangle([0, 400, 600, 415], fill=(6, 95, 70))
            draw.rectangle([50, 430, 550, 442], fill=(6, 95, 70))
            draw.rectangle([150, 455, 450, 465], fill=(6, 95, 70))
            
    elif category == "food":
        if seed_idx == 1:
            draw.ellipse([180, 180, 420, 420], fill=(255, 255, 255), outline=(194, 65, 12), width=6)
            draw.ellipse([210, 210, 390, 390], fill=(254, 215, 170), outline=(194, 65, 12), width=1)
            draw.rectangle([110, 250, 116, 370], fill=(255, 255, 255))
            draw.rectangle([100, 230, 126, 250], fill=(255, 255, 255))
            draw.rectangle([100, 200, 104, 230], fill=(255, 255, 255))
            draw.rectangle([111, 200, 115, 230], fill=(255, 255, 255))
            draw.rectangle([122, 200, 126, 230], fill=(255, 255, 255))
            draw.rectangle([480, 250, 486, 370], fill=(255, 255, 255))
            draw.polygon([(475, 200), (488, 200), (488, 250), (475, 250)], fill=(255, 255, 255))
        elif seed_idx == 2:
            draw.rectangle([200, 230, 360, 400], fill=(194, 65, 12), outline=(255, 255, 255), width=4)
            draw.arc([320, 250, 420, 370], start=-90, end=90, fill=(255, 255, 255), width=4)
            draw.arc([230, 150, 260, 210], start=90, end=270, fill=(255, 255, 255), width=3)
            draw.arc([280, 150, 310, 210], start=90, end=270, fill=(255, 255, 255), width=3)
            draw.arc([330, 150, 360, 210], start=90, end=270, fill=(255, 255, 255), width=3)
        else:
            center_x, center_y = 300, 300
            draw.ellipse([150, 150, 450, 450], fill=(194, 65, 12), outline=(255, 255, 255), width=4)
            draw.ellipse([170, 170, 430, 430], fill=(254, 215, 170))
            for i in range(8):
                angle = i * 45
                import math
                rad = math.radians(angle)
                end_x = center_x + 120 * math.cos(rad)
                end_y = center_y + 120 * math.sin(rad)
                draw.line([(center_x, center_y), (end_x, end_y)], fill=(255, 255, 255), width=4)
            draw.ellipse([285, 285, 315, 315], fill=(255, 255, 255))
            
    elif category == "lifestyle":
        if seed_idx == 1:
            draw.rectangle([130, 100, 470, 500], fill=(255, 255, 255), outline=(230, 230, 230), width=4)
            draw.rectangle([160, 130, 440, 410], fill=(20, 184, 166))
            draw.ellipse([270, 320, 370, 420], fill=(253, 164, 186))
            draw.polygon([(160, 410), (250, 300), (340, 410)], fill=(30, 41, 59))
            draw.polygon([(260, 410), (350, 330), (440, 410)], fill=(15, 23, 42))
        elif seed_idx == 2:
            draw.rectangle([160, 220, 440, 410], fill=(30, 41, 59), outline=(255, 255, 255), width=6)
            draw.rectangle([210, 190, 270, 220], fill=(30, 41, 59), outline=(255, 255, 255), width=3)
            draw.ellipse([230, 245, 370, 385], fill=(20, 184, 166), outline=(255, 255, 255), width=6)
            draw.ellipse([270, 285, 330, 345], fill=(15, 23, 42))
            draw.ellipse([280, 295, 295, 310], fill=(255, 255, 255))
        else:
            for offset in range(-150, 151, 60):
                points = []
                for x in range(0, 601, 30):
                    import math
                    y = 300 + offset + 30 * math.sin(x / 50.0)
                    points.append((x, y))
                draw.line(points, fill=(255, 255, 255, 45), width=4)
                
    elif category == "business":
        if seed_idx == 1:
            for gy in range(150, 451, 60):
                draw.line([(100, gy), (500, gy)], fill=(255, 255, 255, 30), width=1)
            chart_points = [(100, 390), (180, 330), (260, 360), (340, 240), (420, 270), (500, 160)]
            draw.line(chart_points, fill=(6, 182, 212), width=4)
            for cx, cy in chart_points:
                draw.ellipse([cx-6, cy-6, cx+6, cy+6], fill=(255, 255, 255), outline=(6, 182, 212), width=2)
        elif seed_idx == 2:
            draw.line([(120, 420), (480, 420)], fill=(255, 255, 255), width=2)
            bars = [(150, 280, 40), (220, 210, 40), (290, 310, 40), (360, 160, 40), (430, 230, 40)]
            for bx, by, bw in bars:
                draw.rectangle([bx, by, bx + bw, 420], fill=(6, 182, 212))
                draw.line([(bx, by), (bx + bw, by)], fill=(255, 255, 255, 30), width=3)
        else:
            nodes = [(180, 200), (300, 150), (420, 200), (220, 350), (380, 350), (300, 420)]
            connections = [(0, 1), (1, 2), (0, 3), (1, 3), (1, 4), (2, 4), (3, 5), (4, 5), (3, 4)]
            for start, end in connections:
                draw.line([nodes[start], nodes[end]], fill=(255, 255, 255, 40), width=2)
            for nx, ny in nodes:
                draw.ellipse([nx-14, ny-14, nx+14, ny+14], fill=(15, 23, 42), outline=(6, 182, 212), width=3)
                draw.ellipse([nx-4, ny-4, nx+4, ny+4], fill=(6, 182, 212))

    return img

UNSPLASH_ASSETS = {
    "funny": [
        "https://images.unsplash.com/photo-1531804055935-76f44d7c3621?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1517841905240-472988babdf9?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1501386761578-eac5c94b800a?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "gaming": [
        "https://images.unsplash.com/photo-1538481199705-c710c4e965fc?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1542751371-adc38448a05e?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1550745165-9bc0b252726f?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "anime": [
        "https://images.unsplash.com/photo-1607604276583-eef5d076aa5f?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1578632767115-351597cf2477?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1560942485-b2a11cc13456?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "cats": [
        "https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1573865526739-10659fec78a5?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1495360010541-f48722b34f7d?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "travel": [
        "https://images.unsplash.com/photo-1469854523086-cc02fe5d8800?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1488646953014-85cb44e25828?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "nature": [
        "https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1447752875215-b2761acb3c5d?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1441974231531-c6227db76b6e?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "food": [
        "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1498837167922-ddd27525d352?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1482049016688-2d3e1b311543?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "lifestyle": [
        "https://images.unsplash.com/photo-1511556532299-8f662fc26c06?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1469334031218-e382a71b716b?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1506157786151-b8491531f063?auto=format&fit=crop&w=600&h=600&q=80"
    ],
    "business": [
        "https://images.unsplash.com/photo-1460925895917-afdab827c52f?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1504384308090-c894fdcc538d?auto=format&fit=crop&w=600&h=600&q=80",
        "https://images.unsplash.com/photo-1454165804606-c3d57bc86b40?auto=format&fit=crop&w=600&h=600&q=80"
    ]
}

def init_local_dataset():
    """
    Ensures that the directory structure static/carriers/{category}/ exists.
    If folders are empty, attempts to pre-download realistic cover photos from Unsplash
    with a short timeout. If offline, falls back to generating local gradient templates.
    """
    if not os.path.exists(CARRIERS_DIR):
        os.makedirs(CARRIERS_DIR, exist_ok=True)
        
    for cat in CATEGORIES:
        cat_dir = os.path.join(CARRIERS_DIR, cat)
        os.makedirs(cat_dir, exist_ok=True)
        
        # Check if the folder is empty
        try:
            existing_files = [f for f in os.listdir(cat_dir) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))]
        except Exception:
            existing_files = []
            
        if not existing_files:
            print(f"Initializing empty category folder '{cat}' with photographic assets...")
            urls = UNSPLASH_ASSETS.get(cat, [])
            for idx, url in enumerate(urls, start=1):
                download_success = False
                try:
                    # Attempt download
                    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req, timeout=3) as response:
                        img_data = response.read()
                        
                    # Verify it loads as a PIL image
                    img = Image.open(io.BytesIO(img_data))
                    img = img.convert("RGB")
                    # Save as PNG
                    filename = f"carrier_{idx}.png"
                    img.save(os.path.join(cat_dir, filename), "PNG")
                    download_success = True
                    print(f"  Successfully cached photographic template {idx} for {cat}")
                except Exception as e:
                    print(f"  Failed to download Unsplash image for {cat} ({str(e)}). Falling back to dynamic vector cover...")
                
                # Fallback: if download failed, generate local themed template
                if not download_success:
                    try:
                        img = generate_themed_cover(cat, idx)
                        filename = f"template_{idx}.png"
                        img.save(os.path.join(cat_dir, filename), "PNG")
                    except Exception as err:
                        print(f"  Failed to save local fallback template for {cat}: {err}")

# Run dataset initialization on module load to guarantee local templates exist
init_local_dataset()

def select_cover_image(category: str) -> Image.Image:
    """
    Selects a cover image for the steganography payload.
    1. If category is 'random', picks a category from the 9 available categories.
    2. Checks the local directory 'static/carriers/{category}/'.
    3. If there are image files in that directory, randomly selects one and loads it.
    4. If no files are found or the directory is missing, dynamically generates a category-themed cover in-memory.
    5. Converts the selected/generated image to RGB and returns it.
    """
    valid_categories = ['funny', 'gaming', 'anime', 'cats', 'travel', 'nature', 'food', 'lifestyle', 'business']
    if category not in valid_categories:
        category = random.choice(valid_categories)
        
    cat_dir = os.path.join(CARRIERS_DIR, category)
    img = None
    
    # Try loading from local dataset
    if os.path.exists(cat_dir):
        try:
            files = [f for f in os.listdir(cat_dir) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.gif'))]
            if files:
                chosen_file = random.choice(files)
                filepath = os.path.join(cat_dir, chosen_file)
                img = Image.open(filepath)
        except Exception as e:
            print(f"Error loading local image for {category}: {e}")
            
    # Fallback: generate themed cover image dynamically in-memory
    if img is None:
        print(f"No local image found for '{category}'. Generating dynamic cover in-memory.")
        seed_idx = random.choice([1, 2, 3])
        img = generate_themed_cover(category, seed_idx)
        
    # Safe image formatting & resizing
    img = img.convert("RGB")
    
    # Resize safely if oversized (limit to max width/height of 800px)
    max_dim = 800
    if img.width > max_dim or img.height > max_dim:
        resample_filter = getattr(Image, "LANCZOS", getattr(Image, "ANTIALIAS", 1))
        img.thumbnail((max_dim, max_dim), resample_filter)
        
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

# --- AUTHENTICATION FLOW VIEWS ---
@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('home'))
        
    error = None
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        # Validations
        if not (full_name and username and email and password and confirm_password):
            error = "All fields are required."
        elif len(password) < 8:
            error = "Password must be at least 8 characters long."
        elif password != confirm_password:
            error = "Passwords do not match."
        else:
            try:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                
                # Check uniqueness
                cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
                if cursor.fetchone():
                    error = "Username is already taken."
                else:
                    cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
                    if cursor.fetchone():
                        error = "Email address is already registered."
                    else:
                        pw_hash = generate_password_hash(password)
                        cursor.execute(
                            "INSERT INTO users (full_name, username, email, password_hash) VALUES (?, ?, ?, ?)",
                            (full_name, username, email, pw_hash)
                        )
                        conn.commit()
                conn.close()
            except Exception as e:
                error = f"Database error: {str(e)}"
                
        if not error:
            return redirect(url_for('login'))
            
    return render_template('register.html', error=error)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('home'))
        
    error = None
    if request.method == 'POST':
        username_or_email = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not (username_or_email and password):
            error = "Username/Email and Password are required."
        else:
            try:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, username, password_hash FROM users WHERE username = ? OR email = ?",
                    (username_or_email, username_or_email)
                )
                user = cursor.fetchone()
                conn.close()
                
                if user and check_password_hash(user[2], password):
                    session['user_id'] = user[0]
                    session['username'] = user[1]
                    return redirect(url_for('home'))
                else:
                    error = "Invalid username/email or password."
            except Exception as e:
                error = f"Database error: {str(e)}"
                
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- PROFILE IMAGE UPLOAD API ---
@app.route('/api/profile/upload', methods=['POST'])
@login_required
def api_profile_upload():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
        
    try:
        # Validate that it is an image
        img = Image.open(file.stream)
        img.verify()
        
        # Reload image for processing (since verify() invalidates the stream position)
        file.seek(0)
        img = Image.open(file.stream)
        img = img.convert("RGB")
        
        # Save as PNG
        filename = f"avatar_{session['user_id']}.png"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        img.save(filepath, "PNG")
        
        # Update database path
        db_path = f"/static/uploads/profile_pics/{filename}"
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET profile_pic = ? WHERE id = ?", (db_path, session['user_id']))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "image_url": db_path})
    except Exception as e:
        return jsonify({"error": f"Failed to upload image: {str(e)}"}), 400

# --- PROFILE DETAIL UPDATE API ---
@app.route('/api/profile/update', methods=['POST'])
@login_required
def api_profile_update():
    data = request.get_json() or request.form or {}
    full_name = data.get('full_name', '').strip()
    username = data.get('username', '').strip()
    
    if not full_name or not username:
        return jsonify({"error": "Full Name and Username cannot be empty"}), 400
        
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Check if username is taken by another user
        cursor.execute("SELECT id FROM users WHERE username = ? AND id != ?", (username, session['user_id']))
        conflict = cursor.fetchone()
        if conflict:
            conn.close()
            return jsonify({"error": "Username already taken"}), 400
            
        # Update user details
        cursor.execute("UPDATE users SET full_name = ?, username = ? WHERE id = ?", (full_name, username, session['user_id']))
        conn.commit()
        conn.close()
        
        session['username'] = username
        return jsonify({"success": True, "full_name": full_name, "username": username})
    except Exception as e:
        return jsonify({"error": f"Database error: {str(e)}"}), 400

# --- PROFILE PASSWORD MODIFICATION API ---
@app.route('/api/profile/change_password', methods=['POST'])
@login_required
def api_profile_change_password():
    data = request.get_json() or request.form or {}
    current_password = data.get('current_password', '')
    new_password = data.get('new_password', '')
    confirm_password = data.get('confirm_password', '')
    
    if not current_password or not new_password or not confirm_password:
        return jsonify({"error": "All fields are required"}), 400
        
    if len(new_password) < 8:
        return jsonify({"error": "New password must be at least 8 characters long"}), 400
        
    if new_password != confirm_password:
        return jsonify({"error": "Confirm password does not match new password"}), 400
        
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT password_hash FROM users WHERE id = ?", (session['user_id'],))
        user_record = cursor.fetchone()
        
        if not user_record or not check_password_hash(user_record[0], current_password):
            conn.close()
            return jsonify({"error": "Incorrect current password"}), 400
            
        # Hash new password and update database
        new_hash = generate_password_hash(new_password)
        cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, session['user_id']))
        conn.commit()
        conn.close()
        
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": f"Database error: {str(e)}"}), 400

# --- PROFILE AVATAR REMOVAL API ---
@app.route('/api/profile/remove_avatar', methods=['POST'])
@login_required
def api_profile_remove_avatar():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT profile_pic FROM users WHERE id = ?", (session['user_id'],))
        row = cursor.fetchone()
        
        if row and row[0]:
            pic_path = row[0]
            relative_path = pic_path.lstrip('/')
            if os.path.exists(relative_path):
                try:
                    os.remove(relative_path)
                except Exception:
                    pass
                    
        # Update user profile pic path to NULL
        cursor.execute("UPDATE users SET profile_pic = NULL WHERE id = ?", (session['user_id'],))
        conn.commit()
        conn.close()
        
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": f"Database error: {str(e)}"}), 400
# --- USER SEARCH API ---
@app.route('/api/users/search', methods=['GET'])
@login_required
def api_users_search():
    query = request.args.get('q', '').strip()
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        if not query:
            # Return up to 5 suggested users (random order) for "Suggested Contacts"
            cursor.execute("""
                SELECT id, full_name, username, profile_pic 
                FROM users 
                WHERE id != ?
                ORDER BY RANDOM()
                LIMIT 5
            """, (session['user_id'],))
        else:
            # Search by username, full_name, or email (excluding current user)
            cursor.execute("""
                SELECT id, full_name, username, profile_pic 
                FROM users 
                WHERE (username LIKE ? OR full_name LIKE ? OR email LIKE ?) 
                  AND id != ?
                LIMIT 20
            """, (f"%{query}%", f"%{query}%", f"%{query}%", session['user_id']))
        
        rows = cursor.fetchall()
        conn.close()
        
        users_list = []
        for r in rows:
            users_list.append({
                "id": r[0],
                "full_name": r[1],
                "username": r[2],
                "profile_pic": r[3] or ""
            })
            
        return jsonify({"users": users_list})
    except Exception as e:
        return jsonify({"error": f"Search failed: {str(e)}"}), 400

# --- GET CONVERSATIONS LIST API ---
@app.route('/api/conversations', methods=['GET'])
@login_required
def api_conversations_get():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Fetch active conversations current user is part of, joining details of other members
        cursor.execute("""
            SELECT c.id, c.updated_at, u.id, u.full_name, u.username, u.profile_pic
            FROM conversations c
            JOIN conversation_members cm1 ON c.id = cm1.conversation_id
            JOIN conversation_members cm2 ON c.id = cm2.conversation_id
            JOIN users u ON cm2.user_id = u.id
            WHERE cm1.user_id = ? AND cm2.user_id != ?
            ORDER BY c.updated_at DESC
        """, (session['user_id'], session['user_id']))
        rows = cursor.fetchall()
        
        conversations_list = []
        for r in rows:
            conv_id = r[0]
            updated_at = r[1]
            other_user = {
                "id": r[2],
                "full_name": r[3],
                "username": r[4],
                "profile_pic": r[5] or ""
            }
            
            # Retrieve latest message
            cursor.execute("""
                SELECT message_type, content, created_at, sender_id, stego_password
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            """, (conv_id,))
            msg_row = cursor.fetchone()
            
            last_msg = None
            if msg_row:
                last_msg = {
                    "type": msg_row[0],
                    "content": msg_row[1],
                    "created_at": msg_row[2],
                    "sender_id": msg_row[3],
                    "stego_password": msg_row[4] or ""
                }
                
            conversations_list.append({
                "id": conv_id,
                "updated_at": updated_at,
                "other_user": other_user,
                "last_message": last_msg
            })
            
        conn.close()
        return jsonify({"conversations": conversations_list})
    except Exception as e:
        return jsonify({"error": f"Failed to retrieve conversations: {str(e)}"}), 400

# --- START CONVERSATION API ---
@app.route('/api/conversations/start', methods=['POST'])
@login_required
def api_conversations_start():
    data = request.get_json() or request.form or {}
    recipient_id = data.get('recipient_id')
    
    if not recipient_id:
        return jsonify({"error": "Recipient ID is required"}), 400
        
    try:
        recipient_id = int(recipient_id)
    except ValueError:
        return jsonify({"error": "Invalid recipient ID"}), 400

    if recipient_id == session['user_id']:
        return jsonify({"error": "Cannot start conversation with yourself"}), 400
        
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Verify recipient exists
        cursor.execute("SELECT id FROM users WHERE id = ?", (recipient_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Recipient not found"}), 400
            
        # Check if conversation already exists
        cursor.execute("""
            SELECT cm1.conversation_id 
            FROM conversation_members cm1
            JOIN conversation_members cm2 ON cm1.conversation_id = cm2.conversation_id
            WHERE cm1.user_id = ? AND cm2.user_id = ?
        """, (session['user_id'], recipient_id))
        row = cursor.fetchone()
        
        if row:
            conv_id = row[0]
            conn.close()
            return jsonify({"conversation_id": conv_id})
            
        # Create new conversation
        cursor.execute("INSERT INTO conversations DEFAULT VALUES")
        conv_id = cursor.lastrowid
        
        # Add members
        cursor.execute("INSERT INTO conversation_members (conversation_id, user_id) VALUES (?, ?)", (conv_id, session['user_id']))
        cursor.execute("INSERT INTO conversation_members (conversation_id, user_id) VALUES (?, ?)", (conv_id, recipient_id))
        
        # Add system message establishment text
        cursor.execute("""
            INSERT INTO messages (conversation_id, sender_id, message_type, content)
            VALUES (?, ?, 'system', 'SECURE ENCRYPTED CHANNEL ESTABLISHED')
        """, (conv_id, session['user_id']))
        
        conn.commit()
        conn.close()
        return jsonify({"conversation_id": conv_id})
    except Exception as e:
        return jsonify({"error": f"Failed to start conversation: {str(e)}"}), 400

# --- GET MESSAGES HISTORY API ---
@app.route('/api/conversations/<int:conv_id>/messages', methods=['GET'])
@login_required
def api_messages_get(conv_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Verify user belongs in this conversation
        cursor.execute("SELECT 1 FROM conversation_members WHERE conversation_id = ? AND user_id = ?", (conv_id, session['user_id']))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Unauthorized. You are not a participant in this conversation."}), 403
            
        # Query messages
        cursor.execute("""
            SELECT m.id, m.sender_id, m.message_type, m.content, m.stego_password, m.created_at, u.username
            FROM messages m
            JOIN users u ON m.sender_id = u.id
            WHERE m.conversation_id = ?
            ORDER BY m.created_at ASC, m.id ASC
        """, (conv_id,))
        rows = cursor.fetchall()
        conn.close()
        
        messages = []
        for r in rows:
            messages.append({
                "id": r[0],
                "sender_id": r[1],
                "message_type": r[2],
                "content": r[3],
                "stego_password": r[4] or "",
                "created_at": r[5],
                "sender_username": r[6]
            })
            
        return jsonify({"messages": messages})
    except Exception as e:
        return jsonify({"error": f"Failed to load messages: {str(e)}"}), 400

# --- SEND SECURE STEGO MESSAGE API ---
@app.route('/api/conversations/<int:conv_id>/send_message', methods=['POST'])
@login_required
def api_message_send(conv_id):
    message = request.form.get('message', '').strip()
    category = request.form.get('category', 'random').strip()
    
    if not message:
        return jsonify({"error": "Message content cannot be empty"}), 400
        
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Verify user belongs in this conversation
        cursor.execute("SELECT 1 FROM conversation_members WHERE conversation_id = ? AND user_id = ?", (conv_id, session['user_id']))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Unauthorized. You are not a participant in this conversation."}), 403
            
        # Stego-encoding pipeline
        password = generate_password()
        ciphertext = encrypt_message(message, password)
        base_image = select_cover_image(category)
        encoded_image = lsb.hide(base_image, ciphertext)
        
        # Save temporary record to acquire message_id for file names
        cursor.execute("""
            INSERT INTO messages (conversation_id, sender_id, message_type, content, stego_password)
            VALUES (?, ?, 'carrier', 'temp', ?)
        """, (conv_id, session['user_id'], password))
        message_id = cursor.lastrowid
        
        # Save PNG file to static/uploads/messages/msg_{message_id}.png
        filename = f"msg_{message_id}.png"
        messages_folder = os.path.join('static', 'uploads', 'messages')
        filepath = os.path.join(messages_folder, filename)
        encoded_image.save(filepath, 'PNG')
        
        # Update database with true file location path
        db_path = f"/static/uploads/messages/{filename}"
        cursor.execute("UPDATE messages SET content = ? WHERE id = ?", (db_path, message_id))
        
        # Update latest activity timestamp of the conversation
        cursor.execute("UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (conv_id,))
        
        conn.commit()
        
        cursor.execute("SELECT created_at FROM messages WHERE id = ?", (message_id,))
        created_at = cursor.fetchone()[0]
        conn.close()
        
        return jsonify({
            "success": True,
            "message": {
                "id": message_id,
                "sender_id": session['user_id'],
                "message_type": "carrier",
                "content": db_path,
                "stego_password": password,
                "created_at": created_at
            }
        })
    except Exception as e:
        return jsonify({"error": f"Failed to send stego message: {str(e)}"}), 500

# --- PROTECTED APP ROUTE ---
@app.route('/')
@login_required
def home():
    """
    Serves templates/index.html with active user info details.
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT full_name, username, email, created_at, profile_pic FROM users WHERE id = ?",
            (session['user_id'],)
        )
        user = cursor.fetchone()
        conn.close()
        
        if user:
            user_data = {
                "full_name": user[0],
                "username": user[1],
                "email": user[2],
                "created_at": user[3],
                "profile_pic": user[4] or ""
            }
        else:
            user_data = {
                "full_name": "Unknown User",
                "username": session.get('username', 'user'),
                "email": "",
                "created_at": "",
                "profile_pic": ""
            }
    except Exception as e:
        print(f"Error loading user profile: {e}")
        user_data = {
            "full_name": "Error Loading Profile",
            "username": session.get('username', 'user'),
            "email": "",
            "created_at": "",
            "profile_pic": ""
        }
        
    return render_template('index.html', user=user_data)

# --- API ENDPOINT 1: ENCODE AND GENERATE IMAGE ---
@app.route('/api/encode', methods=['POST'])
@login_required
def api_encode():
    """
    Encode message inside a dynamically selected cover image.
    ---
    tags:
      - Steganography API
    summary: Encrypts text using AES and hides it inside a PNG image.
    description: Accepts a secret message and optional category. Generates a random 6-character uppercase alphanumeric password, encrypts the message with AES, selects a cover image from the local dataset (or falls back to dynamic themed-image generation), hides the ciphertext in the LSB of pixels, and returns the binary PNG image file. The generated password is returned in the X-Generated-Password response header. Requires user authentication.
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
        enum: [random, funny, gaming, anime, cats, travel, nature, food, lifestyle, business]
        description: The category of cover image/carrier media.
    responses:
      200:
        description: The generated PNG image with the hidden message. Response includes X-Generated-Password header.
        schema:
          type: file
        headers:
          X-Generated-Password:
            type: string
            description: Auto-generated 6-character uppercase alphanumeric decryption code.
      401:
        description: Unauthorized. Please log in first.
      400:
        description: Missing required parameters.
      505:
        description: Internal encoding error.
    """
    message = request.form.get('message', '')
    category = request.form.get('category', 'random')

    if not message:
        return jsonify({"error": "Message parameter is required"}), 400

    try:
        password = generate_password()
        ciphertext = encrypt_message(message, password)
        
        # Load random cover image from category local dataset or fallback to dynamic cover image
        base_image = select_cover_image(category)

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
@login_required
def api_decode():
    """
    Decode steganography image to extract and decrypt the secret message.
    ---
    tags:
      - Steganography API
    summary: Extracts and decrypts hidden messages from PNG images.
    description: Accepts an encoded PNG file and password, extracts the hidden steganographic bits, decrypts the extracted ciphertext using the password, and returns the plaintext as JSON. Requires user authentication.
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
      401:
        description: Unauthorized. Please log in first.
      400:
        description: Decryption failed, incorrect password, or invalid upload parameters.
      505:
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
