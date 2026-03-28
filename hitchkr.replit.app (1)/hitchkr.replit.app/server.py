"""
HIT Checker - Local Server
- Login via Telegram OTP (fully local, no remote backend)
- OTP generated and verified locally, sent via your own bot
- Static files served locally
"""

import http.server
import json
import os
import ssl
import random
import threading
import time
import urllib.request

PORT = 5000
STATIC_DIR = os.path.dirname(os.path.abspath(__file__))

# Telegram Bot Token
BOT_TOKEN = "8680374467:AAF0Gva8iJJiTHpn9HdW1Q73LEokeWkgEK8"

# Admin Telegram Chat ID (receives login alerts)
ADMIN_CHAT_ID = "8766583877"

# SSL context (for Telegram API calls)
ssl_ctx = ssl.create_default_context()
ssl_ctx.check_hostname = False
ssl_ctx.verify_mode = ssl.CERT_NONE

# OTP storage: {telegram_id: {"otp": code, "ts": timestamp}}
otp_store = {}

# Current logged-in user (in-memory session)
current_session_user = None

OTP_EXPIRY_SECONDS = 300  # 5 minutes


def send_telegram_message(chat_id, text, parse_mode=None):
    """Send a message via Telegram Bot API."""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    try:
        resp = urllib.request.urlopen(req, context=ssl_ctx, timeout=10)
        result = json.loads(resp.read().decode())
        return result.get("ok", False)
    except Exception as e:
        print(f"  [!] Telegram error: {e}")
        return False


def generate_otp():
    """Generate a 6-digit OTP."""
    return str(random.randint(100000, 999999))


def serve_local_api(handler, path):
    """Serve a local API response file (.html contains JSON)."""
    local_file = os.path.join(STATIC_DIR, path.lstrip("/") + ".html")
    if os.path.isfile(local_file):
        with open(local_file, "r", encoding="utf-8") as f:
            content = f.read()
        body = content.encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        return True
    return False


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def log_message(self, format, *args):
        # Suppress default access logs for cleaner output
        pass

    def _send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        content_length = self.headers.get("Content-Length")
        if content_length:
            raw = self.rfile.read(int(content_length))
            try:
                return json.loads(raw.decode())
            except Exception:
                return {}
        return {}

    def _handle_api(self, method):
        global current_session_user
        path = self.path.split("?")[0]

        # ---- AUTH: Session check ----
        if path == "/api/auth/session":
            if current_session_user:
                self._send_json({"authenticated": True, "user": current_session_user})
            else:
                self._send_json({"authenticated": False})
            return

        # ---- AUTH: Logout ----
        if path == "/api/auth/logout" and method == "POST":
            current_session_user = None
            self._send_json({"success": True})
            return

        # ---- AUTH: Request OTP ----
        if path == "/api/auth/request-otp" and method == "POST":
            body = self._read_body()
            user_id = str(body.get("userId", "")).strip()

            if not user_id:
                self._send_json({"success": False, "message": "userId required"}, 400)
                return

            # Reset session on new OTP request
            current_session_user = None

            # Generate OTP and store it
            otp = generate_otp()
            otp_store[user_id] = {"otp": otp, "ts": time.time()}
            print(f"  [OTP] Generated for {user_id}: {otp}")

            # Send OTP via bot
            msg = (
                f"🔐 Your HIT Checker OTP:\n\n"
                f"`{otp}`\n\n"
                f"⏳ Valid for 5 minutes. Do not share this code."
            )
            sent = send_telegram_message(user_id, msg, parse_mode="Markdown")

            if sent:
                self._send_json({"success": True, "message": "OTP sent to your Telegram"})
            else:
                self._send_json({
                    "success": False,
                    "message": "Could not send OTP. Make sure you started the bot first."
                }, 400)
            return

        # ---- AUTH: Verify OTP ----
        if path == "/api/auth/verify-otp" and method == "POST":
            body = self._read_body()
            user_id = str(body.get("userId", "")).strip()
            otp_input = str(body.get("otp", "")).strip()

            if not user_id or not otp_input:
                self._send_json({"success": False, "message": "userId and otp required"}, 400)
                return

            stored = otp_store.get(user_id)
            if not stored:
                self._send_json({"success": False, "message": "No OTP found. Request a new one."}, 401)
                return

            # Check expiry
            if time.time() - stored["ts"] > OTP_EXPIRY_SECONDS:
                del otp_store[user_id]
                self._send_json({"success": False, "message": "OTP expired. Request a new one."}, 401)
                return

            # Verify OTP
            if otp_input != stored["otp"]:
                self._send_json({"success": False, "message": "Invalid OTP. Try again."}, 401)
                return

            # OTP correct — create session
            del otp_store[user_id]
            current_session_user = {
                "telegramId": user_id,
                "id": user_id,
                "firstName": "Member",
                "plan": "Premium",
                "membership": "Premium"
            }
            print(f"  [AUTH] Login success for Telegram ID: {user_id}")

            # Notify admin
            try:
                admin_msg = (
                    f"✅ New Login Alert\n\n"
                    f"Telegram ID: `{user_id}`\n"
                    f"Time: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}"
                )
                send_telegram_message(ADMIN_CHAT_ID, admin_msg, parse_mode="Markdown")
            except Exception as ae:
                print(f"  [ADMIN] Alert error: {ae}")

            self._send_json({"success": True, "user": current_session_user})
            return

        # ---- All other API calls: serve local files ----
        if method == "GET":
            if serve_local_api(self, path):
                return
        self._send_json({"error": "Not found"}, 404)

    def do_GET(self):
        if self.path.startswith("/api/"):
            self._handle_api("GET")
        else:
            path = self.path.split("?")[0]
            file_path = os.path.join(STATIC_DIR, path.lstrip("/"))
            if os.path.isfile(file_path) or path == "/":
                super().do_GET()
            else:
                self.path = "/autohitter.html"
                super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/"):
            self._handle_api("POST")
        else:
            self.send_error(405)

    def do_PUT(self):
        if self.path.startswith("/api/"):
            self._handle_api("PUT")
        else:
            self.send_error(405)

    def do_DELETE(self):
        if self.path.startswith("/api/"):
            self._handle_api("DELETE")
        else:
            self.send_error(405)

    def do_PATCH(self):
        if self.path.startswith("/api/"):
            self._handle_api("PATCH")
        else:
            self.send_error(405)


if __name__ == "__main__":

    def bot_polling():
        """Poll Telegram for /start commands and reply with chat ID."""
        bot_api = f"https://api.telegram.org/bot{BOT_TOKEN}"
        offset = 0

        # Clear old updates first
        try:
            clear_url = f"{bot_api}/getUpdates?offset=-1&timeout=0"
            req = urllib.request.Request(clear_url)
            resp = urllib.request.urlopen(req, context=ssl_ctx, timeout=10)
            data = json.loads(resp.read().decode())
            if data.get("ok") and data.get("result"):
                offset = data["result"][-1]["update_id"] + 1
        except Exception:
            pass

        print("  [BOT] Polling started - listening for /start")

        while True:
            try:
                url = f"{bot_api}/getUpdates?offset={offset}&timeout=30"
                req = urllib.request.Request(url)
                resp = urllib.request.urlopen(req, context=ssl_ctx, timeout=35)
                data = json.loads(resp.read().decode())

                if data.get("ok"):
                    for update in data.get("result", []):
                        offset = update["update_id"] + 1
                        msg = update.get("message", {})
                        text = msg.get("text", "")
                        chat = msg.get("chat", {})
                        chat_id = chat.get("id")
                        first_name = chat.get("first_name", "User")

                        if not chat_id:
                            continue

                        if text == "/start":
                            reply = (
                                f"Welcome to HIT Checker Bot, {first_name}!\n\n"
                                f"Your Telegram Chat ID:\n"
                                f"`{chat_id}`\n\n"
                                f"Tap the ID above to copy it,\n"
                                f"then paste it on the login page."
                            )
                            send_telegram_message(chat_id, reply, parse_mode="Markdown")
                            print(f"  [BOT] /start from {first_name} ({chat_id})")

            except Exception:
                time.sleep(3)

    def update_bot_username():
        """Fetch and cache bot username."""
        bot_username_file = os.path.join(STATIC_DIR, "api", "bot", "username.html")
        try:
            bot_info_url = f"https://api.telegram.org/bot{BOT_TOKEN}/getMe"
            req = urllib.request.Request(bot_info_url)
            resp = urllib.request.urlopen(req, context=ssl_ctx, timeout=10)
            bot_data = json.loads(resp.read().decode())
            if bot_data.get("ok"):
                bot_uname = bot_data["result"].get("username", "autohittrobot")
                os.makedirs(os.path.dirname(bot_username_file), exist_ok=True)
                with open(bot_username_file, "w", encoding="utf-8") as f:
                    json.dump({"username": bot_uname}, f)
                print(f"  [BOT] Username: @{bot_uname}")
        except Exception as e:
            print(f"  [BOT] Could not fetch bot info: {e}")

    server = http.server.HTTPServer(("0.0.0.0", PORT), Handler)
    print(f"[*] HIT Checker running at http://127.0.0.1:{PORT}/autohitter.html")
    print(f"    Login: Enter Telegram ID -> OTP from bot -> Done")
    print("    Press Ctrl+C to stop")

    def start_bot():
        update_bot_username()
        bot_polling()

    bot_thread = threading.Thread(target=start_bot, daemon=True)
    bot_thread.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()
