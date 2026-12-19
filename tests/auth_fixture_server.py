from __future__ import annotations

from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs


HOST = "127.0.0.1"
PORT = 8766


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def authenticated(self) -> bool:
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return cookie.get("marsad_session") is not None and cookie["marsad_session"].value == "valid"

    def html(self, title: str, body: str, status: HTTPStatus = HTTPStatus.OK, headers=None):
        payload = f"<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'><title>{title}</title></head><body>{body}</body></html>".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        for name, value in headers or []:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def redirect(self, location: str, cookie: str | None = None):
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def do_GET(self):
        if self.path == "/":
            self.html("العامة", "<h1>صفحة عامة</h1><a href='/private'>المنطقة الخاصة</a><a href='/login'>الدخول</a>")
        elif self.path == "/login":
            self.html("تسجيل الدخول", "<h1>تسجيل الدخول</h1><form method='post' action='/login'><input name='username'><input name='password' type='password'><button>دخول</button></form>")
        elif self.path == "/auto-login":
            self.redirect("/private", "marsad_session=valid; Path=/; HttpOnly; SameSite=Lax")
        elif self.path == "/private":
            if not self.authenticated():
                self.redirect("/login")
            else:
                self.html("لوحة خاصة", "<h1>مرحبًا بالمستخدم</h1><a href='/member-only'>صفحة الأعضاء</a><a href='/logout'>خروج</a>")
        elif self.path == "/member-only":
            if not self.authenticated():
                self.redirect("/login")
            else:
                self.html("سر الأعضاء", "<h1>محتوى محمي ظهر بالجلسة</h1>")
        elif self.path == "/logout":
            self.redirect("/", "marsad_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")
        else:
            self.html("غير موجود", "<h1>404</h1>", HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if self.path != "/login":
            self.html("غير مسموح", "<h1>405</h1>", HTTPStatus.METHOD_NOT_ALLOWED)
            return
        length = int(self.headers.get("Content-Length", "0"))
        form = parse_qs(self.rfile.read(length).decode())
        if form.get("username") == ["admin"] and form.get("password") == ["marsad"]:
            self.redirect("/private", "marsad_session=valid; Path=/; HttpOnly; SameSite=Lax")
        else:
            self.html("رفض الدخول", "<h1>بيانات غير صحيحة</h1><a href='/login'>حاول مجددًا</a>", HTTPStatus.UNAUTHORIZED)


if __name__ == "__main__":
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
