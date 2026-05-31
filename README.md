# PixelCrypt: Covert-Media Steganographic Chat Simulator

PixelCrypt is a **covert-media communication platform** designed for secure, anonymous text transmissions in restricted networks. It uses a **double-layer security model** combining **AES-128 encryption** (via Python's `cryptography` library) and **Least Significant Bit (LSB) steganography** (via Pillow and `stegano`).

Instead of sending suspicious-looking raw ciphertext or blank blocks, PixelCrypt hides secret messages inside **ordinary digital content** (e.g., photos, wallpapers, diagrams, and vector illustrations) chosen from a local categorized dataset. To a passive network eavesdropper, the traffic is indistinguishable from standard digital media sharing, achieving **high plausible deniability** and a realistic camouflage profile.

---

## Key Features

*   **RESTful API Architecture**: Decoupled backend exposing clean endpoints `/api/encode` and `/api/decode`.
*   **Double-Layer Security**: Plaintext is first encrypted using AES (Fernet module) before being embedded into pixel matrices.
*   **Offline-First Covert Media**: Operates 100% offline. Utilizes a local categorized carrier dataset across 9 distinct categories, automatically initializing beautiful high-quality vector/gradient templates on startup if directories are empty.
*   **Supported Content Categories**: Funny, Gaming, Anime, Cats, Travel, Nature, Food, Lifestyle, Business, and Random.
*   **WhatsApp-Style Chat UI**: Interactive dark chat client simulating a secure communication channel between Agent 007 and command channels.
*   **Zero Leakage DOM Security**: Plaintext inputs are cleared instantly and held only in transient JavaScript execution memory, preventing leaks in the browser's DOM tree.
*   **Interactive Documentation**: Integrated Swagger UI (`/apidocs/`) generated automatically from Python docstrings.
*   **Stateless Backend**: Processing is performed entirely in-memory using `BytesIO` buffers, avoiding temporary disk writes for scalability.
*   **Suppressed Password Managers**: Configured input properties to bypass browser login saver popups.

---

## Project Structure

```
├── app.py                  # Flask backend server containing cryptographic, steganographic and API routes
├── cv2.py                  # Lightweight mock wrapper for OpenCV to optimize build size/dependencies
├── .gitignore              # Configured Git ignore file for Python/Flask files
├── README.md               # Documentation and execution instructions
├── static/
│   └── carriers/           # Local categorized cover image dataset (created at startup)
│       ├── funny/
│       ├── gaming/
│       ├── anime/
│       ├── cats/
│       ├── travel/
│       ├── nature/
│       ├── food/
│       ├── lifestyle/
│       └── business/
└── templates/
    └── index.html          # Covert chat simulator UI and JavaScript AJAX handlers
```

---

## Technical Specifications

### 1. Cryptography (AES-128-CBC + HMAC)
*   **Key Derivation**: Human passwords are transformed into a 256-bit hash key using `SHA-256`, which is base64-encoded to satisfy the Fernet recipe requirements.
*   **Cipher block mode**: Fernet implements AES-128 in Cipher Block Chaining (CBC) mode with a unique random Initialization Vector (IV) per encryption.
*   **Authentication**: Authenticated using HMAC-SHA256 signatures to detect transmission tampering.

### 2. Steganography (LSB)
*   **Color Conversion**: Cover images are loaded and converted into a standard pixel RGB matrix to strip out transparency and palette compression.
*   **LSB Modification**: Swaps the least significant bit (lowest-order bit) of the color channels (Red, Green, and Blue) of pixels with the binary bits of the ciphertext. Color shifts ($1/256$th) are imperceptible to human observers.
*   **File Format**: Saved strictly as a lossless PNG since lossy formats (like JPEG) alter pixel values and corrupt the hidden bits.

---

## API Documentation

### 1. `POST /api/encode`
Encrypts a message using AES and embeds the ciphertext inside a dynamically selected cover image.
*   **Parameters (`formData`)**:
    *   `message` (string, required): The secret text.
    *   `category` (string, optional): Carrier media category (`random`, `funny`, `gaming`, `anime`, `cats`, `travel`, `nature`, `food`, `lifestyle`, `business`).
*   **Response**: Binary PNG file stream (`image/png`).

### 2. `POST /api/decode`
Extracts a hidden ciphertext from a PNG carrier image and decrypts it.
*   **Parameters (`multipart/form-data`)**:
    *   `file` (file, required): The encoded PNG file.
    *   `password` (string, required): The decryption password key.
*   **Response (`application/json`)**:
    *   Success: `{"message": "Decrypted secret text"}`
    *   Failure: `{"error": "Error description..."}`

---

## Local Setup Instructions

### Step 1: Install Dependencies
Open your terminal inside the project directory and run the following command. This installs Flask, Pillow, and Cryptography without downloading the heavy 40MB OpenCV package:
```bash
python -m pip install Flask Pillow stegano piexif crayons cryptography flasgger --no-deps --index-url https://mirrors.aliyun.com/pypi/simple/
```

### Step 2: Start the Flask Server
Run the application:
```bash
python app.py
```

### Step 3: Open the Interfaces
*   **Covert Chat UI Client**: Open `http://127.0.0.1:5000/` in your browser.
*   **Interactive Swagger Documentation**: Open `http://127.0.0.1:5000/apidocs/` to test APIs directly from your browser.
