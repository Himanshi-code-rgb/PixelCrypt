#!/usr/bin/env python3
"""Backend dry-run: unit helpers + Flask test client for /api/encode and /api/decode."""

import io
import sys

from PIL import Image
from stegano import lsb

from app import (
    app,
    decrypt_message,
    encrypt_message,
    generate_meme_base,
    generate_password,
    fetch_external_meme,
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


def test_meme_sources() -> None:
    section("Cover image sources")
    local = generate_meme_base()
    if local.size != (300, 300) or local.mode != "RGB":
        fail(f"local meme: size={local.size} mode={local.mode}")
    ok("generate_meme_base() -> 300x300 RGB")

    try:
        external = fetch_external_meme("funny")
        if external.size != (300, 300) or external.mode != "RGB":
            fail(f"external meme: size={external.size} mode={external.mode}")
        ok("fetch_external_meme('funny') -> 300x300 RGB (API or fallback)")
    except Exception as e:
        fail(f"fetch_external_meme raised: {e}")


def test_lsb_pipeline() -> None:
    section("LSB hide/reveal (no HTTP)")
    img = generate_meme_base()
    secret = encrypt_message("stego test", "ABC123")
    hidden = lsb.hide(img, secret)
    revealed = lsb.reveal(hidden)
    if revealed != secret:
        fail("LSB hide/reveal mismatch")
    ok("lsb.hide -> lsb.reveal")


def test_flask_routes() -> None:
    section("Flask test client (HTTP simulation)")
    client = app.test_client()

    r = client.get("/")
    if r.status_code != 200:
        fail(f"GET / -> {r.status_code}")
    ok("GET / (index.html)")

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


def main() -> None:
    print("PixelCrypt backend dry run\n")
    test_password_and_crypto()
    test_meme_sources()
    test_lsb_pipeline()
    test_flask_routes()
    print("\n=== All checks passed ===\n")


if __name__ == "__main__":
    main()
