"""IsardVDI simulado para el stack de desarrollo y los tests de integración.

Solo lo usa ``compose.dev.yml``; NUNCA en producción. Implementa, con estado en
memoria, el subconjunto de la API v4 que usa el worker de Remaket
(``backend/app/integrations/isard/client.py``) con su cuenta de Manager:

- grupos y usuarios de la categoría (alta, cambios, desactivación, traspaso de
  plantillas), con login por usuario y contraseña de verdad: así los tests
  comprueban que el profesorado entra con la misma contraseña que en Remaket;
- plantillas con propietario y deployments a nombre de otro usuario;
- un visor ``/vw/<token>`` que imita a IsardVDI v17.81: con la máquina oculta
  (o eliminada) responde 404; visible, responde 200 y **la arranca si estaba
  parada**. Como IsardVDI, no elimina un deployment encendido (428).

Rutas solo de pruebas (``/_test/...``): crear una plantilla a nombre de un
usuario, como haría un profesor en IsardVDI, y consultar un usuario.

Solo usa la librería estándar. Configuración por entorno:
``FAKE_ISARD_PORT`` (8099), ``FAKE_ISARD_PUBLIC_URL`` (base de los enlaces) y
``FAKE_ISARD_WORKER_USERNAME`` (cuenta del worker; entra con cualquier contraseña).
"""

from __future__ import annotations

import base64
import csv
import email
import io
import json
import os
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("FAKE_ISARD_PORT", "8099"))
PUBLIC_URL = os.environ.get("FAKE_ISARD_PUBLIC_URL", f"http://127.0.0.1:{PORT}").rstrip("/")
WORKER_USERNAME = os.environ.get("FAKE_ISARD_WORKER_USERNAME", "remaket-dev")
CATEGORY = "remaket"
WORKER_ID = "fake-worker"

_lock = threading.Lock()
_deployments: dict[str, dict] = {}
_recycle_bin: dict[str, dict] = {}
_groups: dict[str, dict] = {}
_users: dict[str, dict] = {
    WORKER_ID: {
        "id": WORKER_ID, "username": WORKER_USERNAME, "name": "Worker", "email": "",
        "role": "manager", "group": "", "active": True, "password": None,
    }
}
_templates: dict[str, dict] = {}


def _new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(6)}"


def _token(user_id: str) -> str:
    def b64(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    claims = {"exp": time.time() + 300, "data": {"user_id": user_id, "category_id": CATEGORY}}
    return f"{b64({'alg': 'none'})}.{b64(claims)}.fake"


def _public_user(u: dict) -> dict:
    return {k: v for k, v in u.items() if k != "password"} | {"category": CATEGORY, "provider": "local"}


class Handler(BaseHTTPRequestHandler):
    server_version = "FakeIsard/2.0"

    def log_message(self, fmt: str, *args) -> None:  # noqa: D401 - silencio
        pass

    # ── Utilidades ────────────────────────────────────────────────────────

    def _send(self, status: int, body: object = None, *, content_type="application/json") -> None:
        data = b""
        if body is not None:
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def _json(self) -> dict:
        return json.loads(self._body() or b"{}")

    def _form(self) -> dict[str, str]:
        """Campos de un formulario multipart (el login de IsardVDI)."""
        raw = b"Content-Type: " + self.headers.get("Content-Type", "").encode() + b"\r\n\r\n" + self._body()
        message = email.message_from_bytes(raw)
        fields = {}
        for part in message.walk():
            name = part.get_param("name", header="content-disposition")
            if name:
                fields[name] = part.get_payload(decode=True).decode()
        return fields

    def _authorized(self) -> bool:
        if self.headers.get("Authorization", "").startswith("Bearer "):
            return True
        self._send(401, {"description_code": "unauthorized"})
        return False

    def _not_found(self) -> None:
        self._send(404, {"description_code": "not_found"})

    def _deployment(self, deployment_id: str) -> dict | None:
        dep = _deployments.get(deployment_id)
        if dep is None:
            self._not_found()
        return dep

    # ── GET ───────────────────────────────────────────────────────────────

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/health":
            return self._send(200, {"status": "ok"})
        if m := re.fullmatch(r"/vw/([\w-]+)", path):
            with _lock:
                dep = next(
                    (d for d in _deployments.values() if d["token"] == m.group(1) and d["visible"]),
                    None,
                )
                if dep is not None:
                    dep["status"] = "Started"  # como IsardVDI: el enlace arranca la máquina
            if dep is None:
                return self._send(404, "no", content_type="text/plain")
            return self._send(200, "visor", content_type="text/plain")
        if m := re.fullmatch(r"/_test/users/(.+)", path):
            with _lock:
                user = next((u for u in _users.values() if u["username"] == m.group(1)), None)
                if user is None:
                    return self._not_found()
                group = _groups.get(user["group"], {})
                secondary = [_groups[g].get("external_gid") for g in user.get("secondary_groups", []) if g in _groups]
                return self._send(200, _public_user(user) | {"group_external_gid": group.get("external_gid"),
                                                             "secondary_external_gids": secondary})
        if not self._authorized():
            return None
        with _lock:
            if path == "/api/v4/admin/items/templates":
                return self._send(200, [
                    {"id": t["id"], "name": t["name"], "icon": "", "user": t["user"], "category": CATEGORY}
                    for t in _templates.values()
                ])
            if m := re.fullmatch(r"/api/v4/item/template/([\w-]+)/get-info", path):
                t = _templates.get(m.group(1))
                if t is None:
                    return self._not_found()
                return self._send(200, {"id": t["id"], "name": t["name"], "description": t["description"],
                                        "status": "Stopped"})
            if path == "/api/v4/admin/items/groups":
                return self._send(200, list(_groups.values()))
            if path == "/api/v4/admin/items/users":
                return self._send(200, [_public_user(u) for u in _users.values()])
            if path == "/api/v4/items/deployments":
                return self._send(
                    200, {"deployments": [{"id": i, "name": d["name"]} for i, d in _deployments.items()]}
                )
            if path == "/api/v4/items/recycle-bin":
                entries = [
                    {"id": i, "item_type": "deployment", "item_name": e["name"], "status": "recycled"}
                    for i, e in _recycle_bin.items()
                ]
                return self._send(200, {"entries": entries})
            if m := re.fullmatch(r"/api/v4/item/deployment/([\w-]+)/videowall", path):
                if (dep := self._deployment(m.group(1))) is None:
                    return None
                return self._send(200, {
                    "visible": dep["visible"],
                    "desktops": [{"id": f"desk-{m.group(1)}", "status": dep["status"]}],
                })
            if m := re.fullmatch(r"/api/v4/item/deployment/([\w-]+)/download-csv", path):
                if (dep := self._deployment(m.group(1))) is None:
                    return None
                owner = _users.get(dep["owner"], {})
                out = io.StringIO()
                writer = csv.DictWriter(out, fieldnames=["username", "url"])
                writer.writeheader()
                writer.writerow({"username": owner.get("username", ""), "url": f"{PUBLIC_URL}/vw/{dep['token']}"})
                return self._send(200, out.getvalue(), content_type="text/csv")
        return self._not_found()

    # ── POST ──────────────────────────────────────────────────────────────

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/authentication/login":
            fields = self._form()
            with _lock:
                user = next((u for u in _users.values() if u["username"] == fields.get("username")), None)
                if user is None or not user["active"]:
                    return self._send(401, {"description_code": "invalid_credentials"})
                if user["id"] != WORKER_ID and user["password"] != fields.get("password"):
                    return self._send(401, {"description_code": "invalid_credentials"})
                return self._send(200, f'"{_token(user["id"])}"', content_type="text/plain")
        if path == "/_test/templates":
            body = self._json()
            with _lock:
                owner = next((u for u in _users.values() if u["username"] == body["owner_username"]), None)
                if owner is None:
                    return self._not_found()
                template_id = _new_id("tpl")
                _templates[template_id] = {"id": template_id, "name": body["name"],
                                           "description": body.get("description"), "user": owner["id"]}
            return self._send(200, {"id": template_id})
        if not self._authorized():
            return None
        body = self._json()
        with _lock:
            if path == "/api/v4/admin/item/group":
                group_id = _new_id("grp")
                _groups[group_id] = {"id": group_id, "name": body["name"], "parent_category": CATEGORY,
                                     "external_app_id": body.get("external_app_id"),
                                     "external_gid": body.get("external_gid")}
                return self._send(200, _groups[group_id])
            if path == "/api/v4/admin/item/user":
                if body.get("role") == "admin":
                    return self._send(403, {"description_code": "forbidden"})
                if any(u["username"] == body["username"] for u in _users.values()):
                    return self._send(409, {"description_code": "user_exists"})
                user_id = _new_id("usr")
                _users[user_id] = {"id": user_id, "username": body["username"], "name": body.get("name", ""),
                                   "email": body.get("email", ""), "role": body["role"],
                                   "group": body["group"], "active": True, "password": body["password"],
                                   "secondary_groups": []}
                return self._send(200, _public_user(_users[user_id]))
            if path == "/api/v4/item/deployment":
                template_id = body["desktops"][0]["template_id"]
                if template_id not in _templates:
                    return self._send(400, {"description_code": "template_not_found"})
                owner = (body.get("allowed", {}).get("users") or [WORKER_ID])[0]
                deployment_id = _new_id("dep")
                _deployments[deployment_id] = {
                    "name": body["name"], "status": "Stopped", "visible": bool(body.get("visible")),
                    "token": secrets.token_urlsafe(16), "owner": owner,
                }
                return self._send(200, {"id": deployment_id})
        return self._not_found()

    # ── PUT ───────────────────────────────────────────────────────────────

    def do_PUT(self) -> None:  # noqa: N802
        if not self._authorized():
            return None
        path = self.path
        body = self._json()
        with _lock:
            if m := re.fullmatch(r"/api/v4/admin/item/user/secondary-groups/(add|delete)", path):
                for user_id in body["ids"]:
                    if user_id not in _users:
                        return self._not_found()
                    current = _users[user_id].setdefault("secondary_groups", [])
                    for group_id in body["secondary_groups"]:
                        if group_id not in _groups:
                            return self._not_found()
                        if m.group(1) == "add" and group_id not in current:
                            current.append(group_id)
                        elif m.group(1) == "delete" and group_id in current:
                            current.remove(group_id)
                return self._send(204)
            if m := re.fullmatch(r"/api/v4/admin/item/user/([\w-]+)", path):
                user = _users.get(m.group(1))
                if user is None:
                    return self._not_found()
                for key in ("name", "email", "role", "group", "active", "password"):
                    if key in body:
                        user[key] = body[key]
                return self._send(204)
            if m := re.fullmatch(r"/api/v4/admin/item/group/([\w-]+)", path):
                if m.group(1) not in _groups:
                    return self._not_found()
                _groups[m.group(1)]["name"] = body["name"]
                return self._send(204)
            if m := re.fullmatch(r"/api/v4/admin/item/user/migrate/resource/template/([\w-]+)/([\w-]+)", path):
                for t in _templates.values():
                    if t["user"] == m.group(1):
                        t["user"] = m.group(2)
                return self._send(204)
            if m := re.fullmatch(r"/api/v4/item/deployment/([\w-]+)/visibility", path):
                if (dep := self._deployment(m.group(1))) is None:
                    return None
                dep["visible"] = bool(body["visible"])
                if body.get("stop_started_domains") and dep["status"] == "Started":
                    dep["status"] = "Stopped"
                return self._send(200, {"id": m.group(1), "tag_visible": dep["visible"]})
            if m := re.fullmatch(r"/api/v4/item/deployment/([\w-]+)/(start|stop|toggle-visibility)", path):
                if (dep := self._deployment(m.group(1))) is None:
                    return None
                if m.group(2) == "start":
                    dep["status"] = "Started"
                elif m.group(2) == "stop":
                    dep["status"] = "Stopped"
                else:
                    dep["visible"] = not dep["visible"]
                return self._send(200, {})
        return self._not_found()

    # ── DELETE ────────────────────────────────────────────────────────────

    def do_DELETE(self) -> None:  # noqa: N802
        if not self._authorized():
            return None
        with _lock:
            if m := re.fullmatch(r"/api/v4/item/deployment/([\w-]+)", self.path):
                if (dep := self._deployment(m.group(1))) is None:
                    return None
                if dep["status"] != "Stopped":
                    return self._send(428, {"description_code": "deployment_stop"})
                _recycle_bin[f"rb-{m.group(1)}"] = _deployments.pop(m.group(1))
                return self._send(200, {})
            if m := re.fullmatch(r"/api/v4/item/recycle-bin/([\w-]+)", self.path):
                _recycle_bin.pop(m.group(1), None)
                return self._send(200, {})
            if m := re.fullmatch(r"/api/v4/admin/item/group/([\w-]+)", self.path):
                if any(u["group"] == m.group(1) for u in _users.values()):
                    return self._send(409, {"description_code": "group_not_empty"})
                _groups.pop(m.group(1), None)
                return self._send(204)
        return self._not_found()


if __name__ == "__main__":
    print(f"IsardVDI simulado escuchando en :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
