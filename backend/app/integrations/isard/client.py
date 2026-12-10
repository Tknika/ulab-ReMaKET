"""Cliente de la API v4 de IsardVDI.

Único módulo que conoce los detalles de IsardVDI. Se autentica con la cuenta
del worker, que es **Manager** de la categoría de Remaket (login con usuario y
contraseña), y renueva el token de sesión, que caduca a los pocos minutos.
Como Manager, todo lo que lista y crea queda dentro de esa categoría.
Requiere IsardVDI v17.81.10 o superior.
"""

import base64
import csv
import io
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.integrations.isard.errors import (
    IsardAuthError,
    IsardConflict,
    IsardError,
    IsardNotFound,
    IsardRequestError,
    IsardUnavailable,
)
from app.integrations.isard.settings import IsardSettings

_API = "/api/v4"
# Margen para renovar el token antes de que caduque (segundos).
_TOKEN_MARGIN = 30
_VIEWER_TOKEN = re.compile(r"/vw/([A-Za-z0-9_\-]+)")


#: Marca de los grupos que crea Remaket (``external_app_id``): solo esos se tocan.
EXTERNAL_APP_ID = "remaket"


@dataclass(frozen=True)
class IsardTemplate:
    id: str
    name: str
    description: str | None
    owner_id: str | None
    status: str | None


@dataclass(frozen=True)
class IsardGroup:
    id: str
    name: str
    external_app_id: str | None
    external_gid: str | None


@dataclass(frozen=True)
class IsardUser:
    id: str
    username: str
    name: str
    email: str
    role: str
    group: str
    active: bool
    secondary_groups: tuple[str, ...] = ()


@dataclass(frozen=True)
class DeploymentSummary:
    id: str
    name: str


@dataclass(frozen=True)
class DeploymentState:
    """Estado de la única máquina de un deployment."""

    desktop_id: str | None
    status: str | None
    visible: bool


def _now() -> float:
    return time.time()


def _claims(token: str) -> dict[str, Any]:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError) as exc:
        raise IsardAuthError("IsardVDI devolvió un token de sesión no válido") from exc


class IsardClient:
    def __init__(
        self, settings: IsardSettings, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._settings = settings
        verify: bool | str = settings.ca_bundle or settings.verify_tls
        self._http = httpx.Client(
            base_url=settings.base_url.rstrip("/"),
            timeout=settings.timeout_seconds,
            verify=verify,
            transport=transport,
        )
        self._token: str | None = None
        self._token_exp = 0.0
        self._user_id: str | None = None

    def close(self) -> None:
        self._http.close()

    # ── Autenticación ─────────────────────────────────────────────────────

    def _login(self) -> None:
        s = self._settings
        try:
            resp = self._http.post(
                "/authentication/login",
                params={"provider": s.provider, "category_id": s.category_id},
                files={
                    "username": (None, s.username),
                    "password": (None, s.password.get_secret_value()),
                },
            )
        except httpx.TransportError as exc:
            raise IsardUnavailable("No se pudo conectar con IsardVDI") from exc
        if resp.status_code >= 500:
            raise IsardUnavailable(f"IsardVDI {resp.status_code} en el login")
        if resp.status_code != 200:
            raise IsardAuthError(f"IsardVDI rechazó el login ({resp.status_code})")

        token = resp.text.strip().strip('"')
        claims = _claims(token)
        self._token = token
        self._token_exp = float(claims.get("exp", 0))
        self._user_id = (claims.get("data") or {}).get("user_id")

    def _get_token(self) -> str:
        if self._token is None or _now() >= self._token_exp - _TOKEN_MARGIN:
            self._login()
        assert self._token is not None
        return self._token

    @property
    def user_id(self) -> str:
        self._get_token()
        if not self._user_id:
            raise IsardAuthError("El token de IsardVDI no incluye el identificador de usuario")
        return self._user_id

    # ── Transporte ────────────────────────────────────────────────────────

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        expect: tuple[int, ...] = (200, 201, 202, 204),
    ) -> httpx.Response:
        resp: httpx.Response | None = None
        for attempt in (1, 2):
            headers = {"Authorization": f"Bearer {self._get_token()}"}
            try:
                resp = self._http.request(
                    method, f"{_API}{path}", json=json_body, headers=headers
                )
            except httpx.TransportError as exc:
                raise IsardUnavailable("No se pudo conectar con IsardVDI") from exc
            if resp.status_code == 401 and attempt == 1:
                self._token = None
                continue
            break
        assert resp is not None
        if resp.status_code in expect:
            return resp
        raise self._to_error(resp)

    @staticmethod
    def _to_error(resp: httpx.Response) -> IsardError:
        code, detail = "error", ""
        try:
            body = resp.json()
            code = str(body.get("description_code") or body.get("error") or code)
            detail = str(body.get("description") or "")[:300]
        except ValueError:
            pass
        status = resp.status_code
        if status >= 500:
            return IsardUnavailable(f"IsardVDI {status} {code}")
        if status == 401:
            return IsardAuthError("IsardVDI rechazó el token de sesión")
        if status == 404:
            return IsardNotFound(status, code, detail)
        if status == 409:
            return IsardConflict(status, code, detail)
        return IsardRequestError(status, code, detail)

    # ── Plantillas ────────────────────────────────────────────────────────

    def list_templates(self) -> list[IsardTemplate]:
        """Todas las plantillas de la categoría, con su propietario."""
        rows = self._request("GET", "/admin/items/templates").json()
        templates = []
        for row in rows:
            info = self._request("GET", f"/item/template/{row['id']}/get-info").json()
            templates.append(
                IsardTemplate(
                    id=row["id"],
                    name=row.get("name") or info.get("name") or row["id"],
                    description=info.get("description") or None,
                    owner_id=row.get("user"),
                    status=info.get("status"),
                )
            )
        return templates

    def migrate_templates(self, from_user_id: str, to_user_id: str) -> None:
        """Pasa todas las plantillas de un usuario a otro."""
        self._request(
            "PUT", f"/admin/item/user/migrate/resource/template/{from_user_id}/{to_user_id}"
        )

    # ── Grupos ────────────────────────────────────────────────────────────

    def list_groups(self) -> list[IsardGroup]:
        return [
            IsardGroup(
                id=g["id"],
                name=g.get("name") or "",
                external_app_id=g.get("external_app_id"),
                external_gid=g.get("external_gid"),
            )
            for g in self._request("GET", "/admin/items/groups").json()
        ]

    def create_group(self, name: str, external_gid: str, description: str = "") -> str:
        body = {
            "name": name,
            "description": description,
            "parent_category": self._settings.category_id,
            "external_app_id": EXTERNAL_APP_ID,
            "external_gid": external_gid,
        }
        return self._request("POST", "/admin/item/group", json_body=body).json()["id"]

    def rename_group(self, group_id: str, name: str) -> None:
        self._request(
            "PUT", f"/admin/item/group/{group_id}", json_body={"id": group_id, "name": name}
        )

    def delete_group(self, group_id: str) -> None:
        self._request("DELETE", f"/admin/item/group/{group_id}")

    # ── Usuarios ──────────────────────────────────────────────────────────

    def list_users(self) -> list[IsardUser]:
        return [
            IsardUser(
                id=u["id"],
                username=u.get("username") or "",
                name=u.get("name") or "",
                email=u.get("email") or "",
                role=u.get("role") or "",
                group=u.get("group") or "",
                active=bool(u.get("active", True)),
                secondary_groups=tuple(u.get("secondary_groups") or ()),
            )
            for u in self._request("GET", "/admin/items/users").json()
        ]

    def create_user(
        self, *, username: str, name: str, email: str, role: str, group_id: str, password: str
    ) -> str:
        """Crea un usuario local de la categoría (contraseña: credencial, no registrar)."""
        body = {
            "username": username,
            "name": name,
            "email": email,
            "provider": "local",
            "category": self._settings.category_id,
            "group": group_id,
            "role": role,
            "password": password,
        }
        return self._request("POST", "/admin/item/user", json_body=body).json()["id"]

    def update_user(self, user_id: str, **fields: Any) -> None:
        """Cambia nombre, email, rol, grupo, ``active`` o ``password``.

        IsardVDI no permite cambiar el nombre de usuario (lo ignora).
        """
        self._request("PUT", f"/admin/item/user/{user_id}", json_body=fields)

    def add_secondary_group(self, user_id: str, group_id: str) -> None:
        """Añade un grupo secundario al usuario (el Manager puede, en su categoría)."""
        self._request(
            "PUT",
            "/admin/item/user/secondary-groups/add",
            json_body={"ids": [user_id], "secondary_groups": [group_id]},
        )

    def remove_secondary_group(self, user_id: str, group_id: str) -> None:
        self._request(
            "PUT",
            "/admin/item/user/secondary-groups/delete",
            json_body={"ids": [user_id], "secondary_groups": [group_id]},
        )

    # ── Deployments ───────────────────────────────────────────────────────

    def _list_deployments(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/items/deployments").json()
        return data.get("deployments", []) if isinstance(data, dict) else list(data)

    def list_deployments(self) -> list[DeploymentSummary]:
        """Deployments de la cuenta técnica (identificador y nombre)."""
        return [
            DeploymentSummary(id=d["id"], name=d.get("name") or "")
            for d in self._list_deployments()
            if d.get("id")
        ]

    def find_deployment_id(self, name: str) -> str | None:
        for d in self._list_deployments():
            if d.get("name") == name:
                return d.get("id")
        return None

    def deployment_exists(self, deployment_id: str) -> bool:
        return any(d.get("id") == deployment_id for d in self._list_deployments())

    def create_deployment(
        self, name: str, template_id: str, description: str = "", owner_id: str | None = None
    ) -> str:
        """Crea un deployment con una sola máquina.

        La máquina es de ``owner_id`` (el usuario de la maqueta) o, si no se
        indica, de la cuenta del worker.
        """
        body = {
            "name": name,
            "description": description,
            "allowed": {"users": [owner_id or self.user_id], "groups": False},
            "create_owner_desktop": False,
            "visible": False,
            "desktops": [{"template_id": template_id, "name": name, "description": description}],
        }
        return self._request("POST", "/item/deployment", json_body=body).json()["id"]

    def start_deployment(self, deployment_id: str) -> None:
        self._request("PUT", f"/item/deployment/{deployment_id}/start")

    def stop_deployment(self, deployment_id: str) -> None:
        self._request("PUT", f"/item/deployment/{deployment_id}/stop")

    def delete_deployment(self, deployment_id: str) -> None:
        self._request("DELETE", f"/item/deployment/{deployment_id}")

    def get_deployment_state(self, deployment_id: str) -> DeploymentState:
        data = self._request("GET", f"/item/deployment/{deployment_id}/videowall").json()
        desktops = data.get("desktops") or []
        first = desktops[0] if desktops else {}
        return DeploymentState(
            desktop_id=first.get("id"),
            status=first.get("status"),
            visible=bool(data.get("visible")),
        )

    def set_visible(self, deployment_id: str, visible: bool, *, stop: bool = False) -> None:
        """Hace visible u oculta el deployment (idempotente).

        La visibilidad es lo que habilita el enlace directo: con el escritorio
        oculto, ``/vw/<token>`` responde 404; visible, el enlace funciona e
        incluso **arranca el escritorio si está parado**. Por eso cortar el
        acceso es ocultarlo. Con ``stop`` además se paran los escritorios
        encendidos en la misma operación.
        """
        body: dict[str, Any] = {"visible": visible}
        if stop:
            body["stop_started_domains"] = True
        self._request("PUT", f"/item/deployment/{deployment_id}/visibility", json_body=body)

    # ── Acceso ────────────────────────────────────────────────────────────

    def get_viewer_token(self, deployment_id: str) -> str:
        """Token del enlace directo a la máquina (credencial: no registrar)."""
        resp = self._request("GET", f"/item/deployment/{deployment_id}/download-csv")
        for row in csv.DictReader(io.StringIO(resp.text)):
            match = _VIEWER_TOKEN.search(row.get("url") or "")
            if match:
                return match.group(1)
        raise IsardNotFound(404, "viewer_not_found", "El deployment no tiene enlace de acceso")

    def viewer_url(self, token: str) -> str:
        base = (self._settings.public_url or self._settings.base_url).rstrip("/")
        return f"{base}/vw/{token}"

    # ── Papelera ──────────────────────────────────────────────────────────

    def purge_recycle_bin(self, deployment_name: str) -> int:
        """Elimina definitivamente de la papelera los deployments con ese nombre."""
        entries = self._request("GET", "/items/recycle-bin").json().get("entries", [])
        purged = 0
        for entry in entries:
            if (
                entry.get("item_type") == "deployment"
                and entry.get("item_name") == deployment_name
                and entry.get("status") == "recycled"
            ):
                self._request("DELETE", f"/item/recycle-bin/{entry['id']}")
                purged += 1
        return purged
