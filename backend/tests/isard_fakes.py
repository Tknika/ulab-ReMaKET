"""Doble en memoria del cliente de IsardVDI para probar la orquestación.

Reproduce los estados que se observaron en una instancia real: al crear, el
escritorio pasa por ``Creating -> Stopped``; al arrancar, ``Starting ->
Started``; al parar, ``Stopping -> Stopped`` (o ``Shutting-down -> Stopped``
si se para al ocultar). Cada consulta devuelve el estado actual y luego lo hace
avanzar. Como IsardVDI v17.71, no elimina un deployment encendido (428).
"""

from dataclasses import dataclass, field, replace

from app.integrations.isard import (
    EXTERNAL_APP_ID,
    DeploymentState,
    DeploymentSummary,
    IsardGroup,
    IsardRequestError,
    IsardTemplate,
    IsardUser,
)

#: Identificador de la cuenta del worker (Manager de la categoría).
WORKER_ID = "worker-manager"

_NEXT = {
    "Creating": "Stopped",
    "Starting": "Started",
    "Stopping": "Stopped",
    "Shutting-down": "Stopped",
}


@dataclass
class _Deployment:
    name: str
    template_id: str
    status: str = "Creating"
    visible: bool = False
    owner_id: str = WORKER_ID


@dataclass
class _User:
    id: str
    username: str
    name: str
    email: str
    role: str
    group: str
    active: bool = True
    password: str = field(default="", repr=False)
    secondary_groups: list[str] = field(default_factory=list)

    def public(self) -> IsardUser:
        return IsardUser(
            self.id, self.username, self.name, self.email, self.role, self.group, self.active,
            tuple(self.secondary_groups),
        )


class FakeIsard:
    def __init__(self) -> None:
        self.deployments: dict[str, _Deployment] = {}
        self.recycle_bin: list[str] = []
        self.calls: list[tuple[str, str]] = []
        # Errores a lanzar la próxima vez que se llame a cada método.
        self.failures: dict[str, list[Exception]] = {}
        self.rejected_names: set[str] = set()
        self.templates: list[IsardTemplate] = []
        self.groups: dict[str, IsardGroup] = {}
        self.users: dict[str, _User] = {}
        self._seq = 0

    @property
    def user_id(self) -> str:
        return WORKER_ID

    def _next(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}-{self._seq}"

    def _enter(self, method: str, arg: str = "") -> None:
        self.calls.append((method, arg))
        errors = self.failures.get(method)
        if errors:
            raise errors.pop(0)

    def count(self, method: str) -> int:
        return sum(1 for m, _ in self.calls if m == method)

    # ── Interfaz usada por la orquestación ────────────────────────────────

    def list_templates(self) -> list[IsardTemplate]:
        self._enter("list_templates")
        return list(self.templates)

    def list_deployments(self) -> list[DeploymentSummary]:
        self._enter("list_deployments")
        return [DeploymentSummary(id=i, name=d.name) for i, d in self.deployments.items()]

    def find_deployment_id(self, name: str) -> str | None:
        self._enter("find_deployment_id", name)
        return next((i for i, d in self.deployments.items() if d.name == name), None)

    def deployment_exists(self, deployment_id: str) -> bool:
        self._enter("deployment_exists", deployment_id)
        return deployment_id in self.deployments

    def create_deployment(
        self, name: str, template_id: str, description: str = "", owner_id: str | None = None
    ) -> str:
        self._enter("create_deployment", name)
        if name in self.rejected_names:
            raise IsardRequestError(400, "bad_request", "plantilla no permitida")
        deployment_id = self._next("dep")
        self.deployments[deployment_id] = _Deployment(name, template_id, owner_id=owner_id or WORKER_ID)
        return deployment_id

    # ── Directorio (grupos, usuarios, plantillas) ─────────────────────────

    def list_groups(self) -> list[IsardGroup]:
        self._enter("list_groups")
        return list(self.groups.values())

    def create_group(self, name: str, external_gid: str, description: str = "") -> str:
        self._enter("create_group", external_gid)
        group_id = self._next("grp")
        self.groups[group_id] = IsardGroup(group_id, name, EXTERNAL_APP_ID, external_gid)
        return group_id

    def rename_group(self, group_id: str, name: str) -> None:
        self._enter("rename_group", f"{group_id}:{name}")
        self.groups[group_id] = replace(self.groups[group_id], name=name)

    def delete_group(self, group_id: str) -> None:
        self._enter("delete_group", group_id)
        if any(u.group == group_id for u in self.users.values()):
            raise IsardRequestError(409, "group_not_empty")
        del self.groups[group_id]

    def list_users(self) -> list[IsardUser]:
        self._enter("list_users")
        return [u.public() for u in self.users.values()]

    def create_user(
        self, *, username: str, name: str, email: str, role: str, group_id: str, password: str
    ) -> str:
        self._enter("create_user", username)
        if role == "admin":
            raise IsardRequestError(403, "forbidden", "Cannot grant role 'admin' from role 'manager'")
        if any(u.username == username for u in self.users.values()):
            raise IsardRequestError(409, "user_exists")
        user_id = self._next("usr")
        self.users[user_id] = _User(user_id, username, name, email, role, group_id, True, password)
        return user_id

    def update_user(self, user_id: str, **fields) -> None:
        self._enter("update_user", f"{user_id}:{','.join(sorted(fields))}")
        user = self.users[user_id]
        for key, value in fields.items():
            if key != "username":  # como IsardVDI: el nombre de usuario no cambia
                setattr(user, key, value)

    def add_secondary_group(self, user_id: str, group_id: str) -> None:
        self._enter("add_secondary_group", f"{user_id}:{group_id}")
        if group_id not in self.users[user_id].secondary_groups:
            self.users[user_id].secondary_groups.append(group_id)

    def remove_secondary_group(self, user_id: str, group_id: str) -> None:
        self._enter("remove_secondary_group", f"{user_id}:{group_id}")
        if group_id in self.users[user_id].secondary_groups:
            self.users[user_id].secondary_groups.remove(group_id)

    def members(self, group_id: str) -> list[str]:
        """Usuarios que tienen el grupo como secundario (para las aserciones)."""
        return sorted(u.username for u in self.users.values() if group_id in u.secondary_groups)

    def migrate_templates(self, from_user_id: str, to_user_id: str) -> None:
        self._enter("migrate_templates", f"{from_user_id}->{to_user_id}")
        self.templates = [
            replace(t, owner_id=to_user_id) if t.owner_id == from_user_id else t
            for t in self.templates
        ]

    def user(self, username: str) -> _User | None:
        return next((u for u in self.users.values() if u.username == username), None)

    def group(self, external_gid: str) -> IsardGroup | None:
        return next((g for g in self.groups.values() if g.external_gid == external_gid), None)

    def get_deployment_state(self, deployment_id: str) -> DeploymentState:
        self._enter("get_deployment_state", deployment_id)
        dep = self.deployments[deployment_id]
        current = dep.status
        dep.status = _NEXT.get(current, current)
        return DeploymentState(desktop_id=f"desk-{deployment_id}", status=current, visible=dep.visible)

    def start_deployment(self, deployment_id: str) -> None:
        self._enter("start_deployment", deployment_id)
        self.deployments[deployment_id].status = "Starting"

    def stop_deployment(self, deployment_id: str) -> None:
        self._enter("stop_deployment", deployment_id)
        self.deployments[deployment_id].status = "Stopping"

    def set_visible(self, deployment_id: str, visible: bool, *, stop: bool = False) -> None:
        self._enter("set_visible", f"{deployment_id}:{visible}")
        dep = self.deployments[deployment_id]
        dep.visible = visible
        if stop and dep.status in ("Started", "Starting"):
            dep.status = "Shutting-down"

    def delete_deployment(self, deployment_id: str) -> None:
        self._enter("delete_deployment", deployment_id)
        if self.deployments[deployment_id].status not in ("Stopped", "Failed"):
            raise IsardRequestError(428, "deployment_stop", "desktops must be stopped")
        self.recycle_bin.append(self.deployments.pop(deployment_id).name)

    def purge_recycle_bin(self, deployment_name: str) -> int:
        self._enter("purge_recycle_bin", deployment_name)
        before = len(self.recycle_bin)
        self.recycle_bin = [n for n in self.recycle_bin if n != deployment_name]
        return before - len(self.recycle_bin)

    def get_viewer_token(self, deployment_id: str) -> str:
        self._enter("get_viewer_token", deployment_id)
        return f"token-{deployment_id}"

    def viewer_url(self, token: str) -> str:
        return f"https://vdi.test/vw/{token}"
