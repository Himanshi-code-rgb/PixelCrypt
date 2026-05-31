#!/usr/bin/env python3
"""Backend dry-run: unit helpers + Flask test client for /api/encode and /api/decode."""

import io
import sys
import random

from PIL import Image
from stegano import lsb

from app import (
    app,
    decrypt_message,
    encrypt_message,
    generate_themed_cover,
    generate_password,
    select_cover_image,
)


def ok(msg: str) -> None:
    print(f"  OK  {msg}")


def fail(msg: str) -> None:
    print(f"  FAIL  {msg}")
    sys.exit(1)


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def test_password_and_crypto() -> None:
    section("Password + crypto helpers")
    for _ in range(20):
        p = generate_password()
        if len(p) != 6:
            fail(f"password length {len(p)} != 6: {p!r}")
        if p != p.upper() or not p.isalnum():
            fail(f"invalid charset: {p!r}")
    ok("generate_password() format (20 samples)")

    p = generate_password()
    plain = "Dry run secret: hello 007!"
    token = encrypt_message(plain, p)
    if decrypt_message(token, p) != plain:
        fail("encrypt/decrypt round-trip")
    ok("encrypt_message / decrypt_message round-trip")


def test_carrier_sources() -> None:
    section("Cover image sources")
    local = generate_themed_cover("nature", 1)
    if local.size != (600, 600) or local.mode != "RGB":
        fail(f"local cover: size={local.size} mode={local.mode}")
    ok("generate_themed_cover() -> 600x600 RGB")

    categories = ['funny', 'gaming', 'anime', 'cats', 'travel', 'nature', 'food', 'lifestyle', 'business', 'random']
    for cat in categories:
        try:
            img = select_cover_image(cat)
            if img.mode != "RGB" or img.width > 800 or img.height > 800:
                fail(f"select_cover_image('{cat}') returns invalid image: size={img.size} mode={img.mode}")
            ok(f"select_cover_image('{cat}') -> RGB (under 800px max dim)")
        except Exception as e:
            fail(f"select_cover_image('{cat}') raised: {e}")


def test_lsb_pipeline() -> None:
    section("LSB hide/reveal (no HTTP)")
    img = select_cover_image("nature")
    secret = encrypt_message("stego test", "ABC123")
    hidden = lsb.hide(img, secret)
    revealed = lsb.reveal(hidden)
    if revealed != secret:
        fail("LSB hide/reveal mismatch")
    ok("lsb.hide -> lsb.reveal")


def test_flask_routes() -> None:
    section("Flask test client (HTTP simulation)")
    client = app.test_client()

    # Access without login -> should redirect to /login (302)
    r = client.get("/")
    if r.status_code != 302:
        fail(f"Unauthenticated GET / should redirect to /login -> status {r.status_code}")
    ok("GET / without login redirects to /login -> 302")

    # Register a new user
    # Generate unique email and username to avoid database conflict errors on rerun
    suffix = str(random.randint(1000, 9999))
    username = f"tester_{suffix}"
    email = f"tester_{suffix}@pixelcrypt.local"

    r = client.post(
        "/register",
        data={
            "full_name": "Test User",
            "username": username,
            "email": email,
            "password": "supersecurepassword123",
            "confirm_password": "supersecurepassword123"
        }
    )
    # Redirects to /login (302) on success
    if r.status_code != 302:
        fail(f"POST /register failed -> status {r.status_code}")
    ok(f"POST /register success (user: {username}) redirects -> 302")

    # Login
    r = client.post(
        "/login",
        data={
            "username": username,
            "password": "supersecurepassword123"
        }
    )
    # Redirects to / (302) on success
    if r.status_code != 302:
        fail(f"POST /login failed -> status {r.status_code}")
    ok("POST /login success redirects -> 302")

    # Access after login -> should render / (200)
    r = client.get("/")
    if r.status_code != 200:
        fail(f"GET / after login failed -> status {r.status_code}")
    ok("GET / after login -> 200")

    # encode: missing message
    r = client.post("/api/encode", data={"category": "random"})
    if r.status_code != 400:
        fail(f"encode without message -> {r.status_code}")
    ok("POST /api/encode without message -> 400")

    # encode: success
    r = client.post(
        "/api/encode",
        data={"message": "Backend dry run payload", "category": "random"},
    )
    if r.status_code != 200:
        body = r.get_data(as_text=True)[:200]
        fail(f"encode -> {r.status_code}: {body}")
    code = r.headers.get("X-Generated-Password")
    if not code or len(code) != 6 or code != code.upper():
        fail(f"X-Generated-Password missing/invalid: {code!r}")
    ok(f"POST /api/encode -> 200, X-Generated-Password={code}")

    png_bytes = r.data
    if not png_bytes.startswith(b"\x89PNG"):
        fail("encode response is not PNG")
    ok(f"encode body is PNG ({len(png_bytes)} bytes)")

    # decode: missing password
    r2 = client.post(
        "/api/decode",
        data={"file": (io.BytesIO(png_bytes), "encoded_image.png")},
    )
    if r2.status_code != 400:
        fail(f"decode without password -> {r2.status_code}")
    ok("POST /api/decode without password -> 400")

    # decode: wrong password
    r2 = client.post(
        "/api/decode",
        data={
            "password": "ZZZZZZ",
            "file": (io.BytesIO(png_bytes), "encoded_image.png"),
        },
    )
    if r2.status_code != 400:
        fail(f"decode wrong password -> {r2.status_code}")
    ok("POST /api/decode wrong password -> 400")

    # decode: correct password
    r2 = client.post(
        "/api/decode",
        data={
            "password": code.lower(),
            "file": (io.BytesIO(png_bytes), "encoded_image.png"),
        },
    )
    if r2.status_code != 200:
        fail(f"decode correct password -> {r2.status_code}: {r2.get_json()}")
    data = r2.get_json()
    if data.get("message") != "Backend dry run payload":
        fail(f"decoded message mismatch: {data!r}")
    ok("POST /api/decode correct password -> plaintext matches")

    # decode: non-stego image
    blank = io.BytesIO()
    Image.new("RGB", (300, 300), color=(10, 20, 30)).save(blank, "PNG")
    blank.seek(0)
    r2 = client.post(
        "/api/decode",
        data={
            "password": code,
            "file": (blank, "blank.png"),
        },
    )
    if r2.status_code != 400:
        fail(f"decode blank image -> {r2.status_code}")
    ok("POST /api/decode on image with no hidden data -> 400")

    # profile upload: unauthenticated (simulate by checking another client context or before login,
    # or we can clear session or use a new client. Let's test a clean client first)
    anon_client = app.test_client()
    anon_avatar = io.BytesIO()
    Image.new("RGB", (100, 100), color=(0, 255, 0)).save(anon_avatar, "PNG")
    anon_avatar.seek(0)
    r_anon = anon_client.post(
        "/api/profile/upload",
        data={"file": (anon_avatar, "avatar.png")}
    )
    if r_anon.status_code != 401:
        fail(f"unauthenticated profile upload -> {r_anon.status_code}")
    ok("POST /api/profile/upload without login -> 401")

    # profile upload: missing file
    r_prof = client.post("/api/profile/upload")
    if r_prof.status_code != 400:
        fail(f"profile upload without file -> {r_prof.status_code}")
    ok("POST /api/profile/upload without file -> 400")

    # profile upload: success
    avatar_io = io.BytesIO()
    Image.new("RGB", (100, 100), color=(255, 0, 0)).save(avatar_io, "PNG")
    avatar_io.seek(0)
    r_prof = client.post(
        "/api/profile/upload",
        data={"file": (avatar_io, "avatar.png")}
    )
    if r_prof.status_code != 200:
        fail(f"profile upload success -> {r_prof.status_code}: {r_prof.get_json()}")
    res_data = r_prof.get_json()
    if not res_data.get("success") or "profile_pics/avatar_" not in res_data.get("image_url"):
        fail(f"profile upload invalid response data: {res_data}")
    ok(f"POST /api/profile/upload success -> {res_data.get('image_url')}")

    # verify profile image URL is now reflected in the user data returned by home route
    r_home = client.get("/")
    if r_home.status_code != 200:
        fail("GET / after profile upload failed")
    # Verify that the response contains the uploaded image path
    home_html = r_home.get_data(as_text=True)
    if res_data.get("image_url") not in home_html:
        fail("profile pic URL not found in home page response HTML")
    ok("GET / contains the uploaded profile picture URL")
    # PROFILE UPDATE API TESTS
    # 1. Successful update
    r_upd = client.post(
        "/api/profile/update",
        json={"full_name": "Sakshi Sharma", "username": f"sakshi_{suffix}"}
    )
    if r_upd.status_code != 200:
        fail(f"POST /api/profile/update failed -> {r_upd.status_code}: {r_upd.get_json()}")
    ok("POST /api/profile/update success -> 200")

    # Verify session update
    r_home = client.get("/")
    if "Sakshi Sharma" not in r_home.get_data(as_text=True) or f"@sakshi_{suffix}" not in r_home.get_data(as_text=True):
        fail("Updated profile details not rendered on home template")
    ok("GET / renders newly updated profile details")

    # 2. Empty fields validation
    r_upd = client.post("/api/profile/update", json={"full_name": "", "username": "valid"})
    if r_upd.status_code != 400:
        fail(f"Profile update with empty fields returned status {r_upd.status_code}")
    ok("POST /api/profile/update with empty fields -> 400 validation warning")

    # 3. Username conflict check
    # Create second tester client and register it
    client2 = app.test_client()
    suffix2 = str(random.randint(1000, 9999))
    username2 = f"tester_{suffix2}"
    r_reg2 = client2.post(
        "/register",
        data={
            "full_name": "Test User Two",
            "username": username2,
            "email": f"tester_{suffix2}@pixelcrypt.local",
            "password": "supersecurepassword123",
            "confirm_password": "supersecurepassword123"
        }
    )
    if r_reg2.status_code != 302:
        fail("Failed to register user 2 for conflict tests")
    
    # Try updating the first user's username to the second user's username
    r_upd = client.post("/api/profile/update", json={"full_name": "Sakshi Sharma", "username": username2})
    if r_upd.status_code != 400 or "already taken" not in (r_upd.get_json() or {}).get("error", ""):
        fail(f"Duplicate username conflict bypass -> status {r_upd.status_code}: {r_upd.get_json()}")
    ok("POST /api/profile/update with conflict username -> 400 error caught")


    # PASSWORD CHANGE API TESTS
    # 1. Invalid verification (incorrect current password)
    r_pwd = client.post(
        "/api/profile/change_password",
        json={"current_password": "wrongpassword", "new_password": "newsuperpassword123", "confirm_password": "newsuperpassword123"}
    )
    if r_pwd.status_code != 400 or "Incorrect current" not in (r_pwd.get_json() or {}).get("error", ""):
        fail(f"Password update with wrong current password bypass -> status {r_pwd.status_code}")
    ok("POST /api/profile/change_password with wrong current password -> 400 error")

    # 2. Invalid validation (too short new password)
    r_pwd = client.post(
        "/api/profile/change_password",
        json={"current_password": "supersecurepassword123", "new_password": "short", "confirm_password": "short"}
    )
    if r_pwd.status_code != 400 or "at least 8" not in (r_pwd.get_json() or {}).get("error", ""):
        fail(f"Password update with short password bypass -> status {r_pwd.status_code}")
    ok("POST /api/profile/change_password with <8 char password -> 400 error")

    # 3. Successful password change
    r_pwd = client.post(
        "/api/profile/change_password",
        json={
            "current_password": "supersecurepassword123",
            "new_password": "newsuperpassword123",
            "confirm_password": "newsuperpassword123"
        }
    )
    if r_pwd.status_code != 200:
        fail(f"POST /api/profile/change_password failed -> status {r_pwd.status_code}: {r_pwd.get_json()}")
    ok("POST /api/profile/change_password success -> 200")


    # AVATAR REMOVAL API TESTS
    # Remove avatar
    r_rem = client.post("/api/profile/remove_avatar")
    if r_rem.status_code != 200:
        fail(f"POST /api/profile/remove_avatar failed -> status {r_rem.status_code}")
    ok("POST /api/profile/remove_avatar success -> 200")

    # Confirm avatar removed in home route HTML
    r_home2 = client.get("/")
    if res_data.get("image_url") in r_home2.get_data(as_text=True):
        fail("Removed profile image path still rendered on home template")
    ok("GET / after removal does not contain profile picture URL")

    # MESSAGING PLATFORM API TESTS
    # Login as client2
    r_log2 = client2.post(
        "/login",
        data={
            "username": username2,
            "password": "supersecurepassword123"
        }
    )
    if r_log2.status_code != 302:
        fail("Failed to login client 2")
    ok("POST /login client 2 success -> 302")

    # Search for user 2 from client 1
    r_search = client.get(f"/api/users/search?q={username2}")
    if r_search.status_code != 200:
        fail(f"Search API failed with status {r_search.status_code}")
    search_data = r_search.get_json()
    if not search_data.get("users") or len(search_data["users"]) != 1 or search_data["users"][0]["username"] != username2:
        fail(f"Search API returned invalid result: {search_data}")
    ok(f"Search API returned user {username2} correctly")
    
    # Get user 2's ID from search result
    user2_id = search_data["users"][0]["id"]

    # Start conversation with user 2 from client 1
    r_start = client.post(
        "/api/conversations/start",
        json={"recipient_id": user2_id}
    )
    if r_start.status_code != 200:
        fail(f"Start conversation failed: {r_start.status_code} {r_start.get_json()}")
    start_data = r_start.get_json()
    conv_id = start_data.get("conversation_id")
    if not conv_id:
        fail("Start conversation returned no conversation ID")
    ok(f"Start conversation successful, conv_id = {conv_id}")

    # Get conversations list for client 1
    r_convs = client.get("/api/conversations")
    if r_convs.status_code != 200:
        fail("Failed to get conversations list for client 1")
    convs_data = r_convs.get_json()
    if not convs_data.get("conversations") or len(convs_data["conversations"]) != 1 or convs_data["conversations"][0]["id"] != conv_id:
        fail(f"Conversations list for client 1 invalid: {convs_data}")
    ok("Conversations list for client 1 retrieved correctly")
    
    # Get conversations list for client 2
    r_convs2 = client2.get("/api/conversations")
    if r_convs2.status_code != 200:
        fail("Failed to get conversations list for client 2")
    convs_data2 = r_convs2.get_json()
    if not convs_data2.get("conversations") or len(convs_data2["conversations"]) != 1 or convs_data2["conversations"][0]["id"] != conv_id:
        fail(f"Conversations list for client 2 invalid: {convs_data2}")
    ok("Conversations list for client 2 retrieved correctly")

    # Send a secure message from client 1 to client 2
    r_send = client.post(
        f"/api/conversations/{conv_id}/send_message",
        data={
            "message": "Top secret steganography message!",
            "category": "gaming"
        }
    )
    if r_send.status_code != 200:
        fail(f"Send secure message failed: {r_send.status_code} {r_send.get_json()}")
    send_data = r_send.get_json()
    if not send_data.get("success") or not send_data.get("message"):
        fail(f"Send secure message returned invalid data: {send_data}")
    
    msg_obj = send_data["message"]
    stego_path = msg_obj["content"]
    stego_password = msg_obj["stego_password"]
    ok(f"Send secure message successful. Stego PNG = {stego_path}, password = {stego_password}")

    # Query the messages list from client 2 and assert the message history is fetched
    r_msgs = client2.get(f"/api/conversations/{conv_id}/messages")
    if r_msgs.status_code != 200:
        fail("Failed to get messages history for client 2")
    msgs_data = r_msgs.get_json()
    if not msgs_data.get("messages") or len(msgs_data["messages"]) < 2:
        fail(f"Messages list invalid: {msgs_data}")
    # The first message is the system channel established message, second is our carrier message
    system_msg = msgs_data["messages"][0]
    carrier_msg = msgs_data["messages"][1]
    if system_msg["message_type"] != "system" or carrier_msg["message_type"] != "carrier":
        fail(f"Incorrect message types: {msgs_data}")
    if carrier_msg["content"] != stego_path or carrier_msg["stego_password"] != stego_password:
        fail(f"Message content/password mismatch: {carrier_msg}")
    ok("Messages history verified correctly between client 1 and client 2")

    # Create third client and register/login
    client3 = app.test_client()
    suffix3 = str(random.randint(1000, 9999))
    username3 = f"tester_{suffix3}"
    client3.post(
        "/register",
        data={
            "full_name": "Test User Three",
            "username": username3,
            "email": f"tester_{suffix3}@pixelcrypt.local",
            "password": "supersecurepassword123",
            "confirm_password": "supersecurepassword123"
        }
    )
    client3.post(
        "/login",
        data={"username": username3, "password": "supersecurepassword123"}
    )
    
    # Try fetching messages of conversation between user 1 and user 2
    r_unauth = client3.get(f"/api/conversations/{conv_id}/messages")
    if r_unauth.status_code != 403:
        fail(f"Unauthorized conversation access bypass: returned status {r_unauth.status_code}")
    ok("Access authorization check succeeded (unauthorized access returned 403)")

    # logout
    r = client.get("/logout")
    if r.status_code != 302:
        fail(f"logout -> {r.status_code}")
    ok("GET /logout redirects to login -> 302")

    # confirm session cleared by requesting / again
    r = client.get("/")
    if r.status_code != 302:
        fail(f"GET / after logout -> {r.status_code}")
    ok("GET / after logout redirects to login -> 302")


def main() -> None:
    print("PixelCrypt backend dry run\n")
    test_password_and_crypto()
    test_carrier_sources()
    test_lsb_pipeline()
    test_flask_routes()
    print("\n=== All checks passed ===\n")


if __name__ == "__main__":
    main()
