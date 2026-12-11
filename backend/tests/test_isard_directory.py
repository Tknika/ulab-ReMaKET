"""Sincronización del directorio de Remaket con IsardVDI (worker, sin red)."""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.integrations.isard import IsardRequestError, IsardSettings, IsardTemplate, IsardUnavailable
from app.models import Gateway, LinkedAccount, Mockup, PasswordOutbox, User
from app.models.enums import LinkedAccountStatus as L
from app.models.enums import Role
from app.sealing import generate_keypair, seal, unseal
from app.services import gateway_vpn, linked_accounts
from app.services.isard_directory import (
    ADMINS_GID,
    Directory,
    center_gid,
    directory_needs_attention,
    mockup_gid,
    mockup_username,
    sync_directory,
)
from tests.isard_fakes import WORKER_ID, FakeIsard

NOW = datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc)
PASSWORD = "Clave-Remaket-2026!"


@pytest.fixture(scope="module")
def keys() -> tuple[str, str]:
    return generate_keypair(2048)


@pytest.fixture()
def settings(keys, monkeypatch: pytest.MonkeyPatch) -> IsardSettings:
    s = IsardSettings(password_public_key=keys[0], password_private_key=keys[1])
    monkeypatch.setattr(linked_accounts, "get_isard_settings", lambda: s)
    return s


@pytest.fixture()
def isard() -> FakeIsard:
    return FakeIsard()


class World:
    def __init__(self, db: Session, isard: FakeIsard, settings: IsardSettings, make_center, make_user):
        self.db, self.isard, self.settings = db, isard, settings
        self.make_center, self.make_user = make_center, make_user
        self.center = make_center(name="IES Usurbil", code="USU")

    def teacher(self, email="ana@usurbil.eus", center=None, **kw) -> User:
        return self.make_user(email=email, role=Role.TEACHER, training_center_id=(center or self.center).id,
                              first_name="Ana", last_name="García", **kw)

    def password(self, user: User, password: str = PASSWORD) -> None:
        assert linked_accounts.queue_password(self.db, user, password)

    def run(self, *, full: bool = True, now: datetime = NOW) -> None:
        sync_directory(self.db, self.isard, self.settings, now, full=full)
        self.db.expire_all()

    def account(self, user: User) -> LinkedAccount:
        self.db.expire_all()
        return self.db.query(LinkedAccount).filter_by(user_id=user.id).one()

    def outbox(self) -> int:
        return self.db.query(PasswordOutbox).count()


@pytest.fixture()
def world(db_session, isard, settings, make_center, make_user) -> World:
    return World(db_session, isard, settings, make_center, make_user)


class TestGroups:
    def test_un_grupo_por_centro_y_uno_de_administracion(self, world: World) -> None:
        world.run()
        group = world.isard.group(center_gid(world.center.id))
        assert group.name == "IES Usurbil" and group.external_app_id == "remaket"
        assert world.isard.group(ADMINS_GID) is not None

    def test_renombrar_el_centro_renombra_el_grupo(self, world: World) -> None:
        world.run()
        world.center.name = "IES Usurbil BHI"
        world.db.commit()
        world.run()
        assert world.isard.group(center_gid(world.center.id)).name == "IES Usurbil BHI"
        assert len([g for g in world.isard.groups.values() if g.external_gid.startswith("center:")]) == 1

    def test_no_toca_grupos_que_no_ha_creado_remaket(self, world: World) -> None:
        from app.integrations.isard import IsardGroup

        world.isard.groups["ajeno"] = IsardGroup("ajeno", "Main", None, None)
        world.run()
        assert "ajeno" in world.isard.groups

    def test_borra_el_grupo_vacio_de_un_centro_que_ya_no_existe(self, world: World) -> None:
        world.run()
        gid = center_gid(world.center.id)
        world.db.delete(world.center)
        world.db.commit()
        world.run()
        assert world.isard.group(gid) is None


class TestMockupUsers:
    def _mockup(self, world: World, name="Célula de clasificación", slug="celula-de-clasificacion") -> Mockup:
        teacher = world.teacher()
        mockup = Mockup(id=str(uuid4()), name=name, slug=slug, training_center_id=world.center.id,
                        created_by_id=teacher.id, isard_template_id="tpl-1")
        world.db.add(mockup)
        world.db.commit()
        return mockup

    def test_cada_maqueta_tiene_usuario_y_grupo_propios(self, world: World) -> None:
        mockup = self._mockup(world)
        world.run(full=False)  # basta la pasada rápida
        world.db.refresh(mockup)
        user = world.isard.user("celula-de-clasificacion")
        assert mockup.isard_user_id == user.id
        assert user.role == "user"
        assert user.group == world.isard.group(mockup_gid(mockup.id)).id
        assert user.password  # aleatoria: nadie la conoce

    def test_el_nombre_de_usuario_no_pasa_de_48_caracteres(self) -> None:
        mockup = Mockup(id="0123456789abcdef", name="x", slug="m" * 80)
        assert len(mockup_username(mockup)) <= 48
        assert mockup_username(mockup).endswith("-01234567")

    def test_no_se_apropia_de_un_usuario_ajeno_con_el_mismo_nombre(self, world: World) -> None:
        world.isard.create_user(username="celula-de-clasificacion", name="Otra persona", email="",
                                role="advanced", group_id="grupo-ajeno", password="suya")
        mockup = self._mockup(world)
        world.run()
        world.db.refresh(mockup)
        mine = world.isard.users[mockup.isard_user_id]
        assert mine.username == "celula-de-clasificacion-2"
        stranger = world.isard.user("celula-de-clasificacion")
        assert (stranger.group, stranger.password, stranger.active) == ("grupo-ajeno", "suya", True)

    def test_recupera_su_usuario_si_no_llego_a_anotarlo(self, world: World) -> None:
        mockup = self._mockup(world)
        world.run()
        world.db.refresh(mockup)
        user_id = mockup.isard_user_id
        mockup.isard_user_id = None
        world.db.commit()
        world.run()
        world.db.refresh(mockup)
        assert mockup.isard_user_id == user_id
        assert len(world.isard.users) == 1  # el de la maqueta, sin duplicados

    def test_renombrar_la_maqueta_cambia_el_nombre_visible_no_el_usuario(self, world: World) -> None:
        mockup = self._mockup(world)
        world.run()
        mockup.name = "Célula de clasificación v2"
        world.db.commit()
        world.run()
        user = world.isard.users[mockup.isard_user_id]
        assert (user.username, user.name) == ("celula-de-clasificacion", "Célula de clasificación v2")
        assert world.isard.group(mockup_gid(mockup.id)).name == "Célula de clasificación v2"

    def test_borrar_la_maqueta_desactiva_su_usuario(self, world: World) -> None:
        mockup = self._mockup(world)
        world.run()
        user_id = mockup.isard_user_id
        world.db.delete(mockup)
        world.db.commit()
        world.run()
        assert world.isard.users[user_id].active is False


class TestPasswords:
    def test_crea_la_cuenta_del_profesor_con_su_contrasena(self, world: World) -> None:
        ana = world.teacher()
        world.password(ana)
        world.run(full=False)
        user = world.isard.user("ana@usurbil.eus")
        assert (user.role, user.email, user.name, user.password) == ("advanced", ana.email, "Ana García", PASSWORD)
        assert user.group == world.isard.group(center_gid(world.center.id)).id
        account = world.account(ana)
        assert (account.status, account.external_id, account.username) == (L.LINKED, user.id, ana.email)
        assert world.outbox() == 0

    def test_un_cambio_de_contrasena_actualiza_la_misma_cuenta(self, world: World) -> None:
        ana = world.teacher()
        world.password(ana)
        world.run(full=False)
        world.password(ana, "Nueva-Clave-2026!")
        world.run(full=False)
        assert len(world.isard.users) == 1
        assert world.isard.user(ana.email).password == "Nueva-Clave-2026!"

    def test_los_administradores_son_manager_en_su_grupo(self, world: World) -> None:
        admin = world.make_user(email="admin@remaket.eus", role=Role.ADMIN)
        world.password(admin)
        world.run(full=False)
        user = world.isard.user("admin@remaket.eus")
        assert user.role == "manager"
        assert user.group == world.isard.group(ADMINS_GID).id

    def test_adopta_una_cuenta_existente_con_su_email(self, world: World) -> None:
        world.isard.create_user(username="ana@usurbil.eus", name="Ana", email="ana@usurbil.eus",
                                role="advanced", group_id="otro", password="vieja")
        ana = world.teacher()
        world.password(ana)
        world.run(full=False)
        assert len(world.isard.users) == 1
        assert world.isard.user(ana.email).password == PASSWORD
        assert world.account(ana).status == L.LINKED

    def test_un_rechazo_de_isardvdi_queda_como_error_y_no_guarda_la_contrasena(self, world: World) -> None:
        ana = world.teacher()
        world.password(ana)
        world.isard.failures["create_user"] = [IsardRequestError(400, "password_policy", "muy corta")]
        world.run(full=False)
        account = world.account(ana)
        assert account.status == L.ERROR and "password_policy" in account.last_error
        assert world.outbox() == 0

    def test_un_rechazo_pasajero_se_reintenta_despues(self, world: World) -> None:
        ana = world.teacher()
        world.password(ana)
        world.isard.failures["create_user"] = [IsardRequestError(429, "too_many_requests")]
        world.run(full=False)
        assert world.outbox() == 1
        world.run(full=False, now=NOW + timedelta(seconds=5))  # aún esperando
        assert world.isard.user(ana.email) is None
        world.run(full=False, now=NOW + timedelta(minutes=2))
        assert world.account(ana).status == L.LINKED

    def test_isardvdi_caido_detiene_la_vuelta_sin_perder_la_contrasena(self, world: World) -> None:
        ana = world.teacher()
        world.password(ana)
        world.isard.failures["list_groups"] = [IsardUnavailable("caído")]
        with pytest.raises(IsardUnavailable):
            world.run(full=False)
        assert world.outbox() == 1

    def test_claves_que_no_coinciden(self, world: World, keys) -> None:
        ana = world.teacher()
        other_public, _ = generate_keypair(2048)
        world.db.add(PasswordOutbox(user_id=ana.id, provider="isard", sealed=seal(other_public, PASSWORD)))
        world.db.commit()
        world.run(full=False)
        assert world.account(ana).status == L.ERROR
        assert world.outbox() == 0

    def test_la_contrasena_de_quien_ya_no_debe_tener_cuenta_se_descarta(self, world: World) -> None:
        ana = world.teacher()
        world.password(ana)
        ana.role = Role.STUDENT
        world.db.commit()
        world.run(full=False)
        assert world.outbox() == 0 and world.isard.users == {}



class TestPasswordRace:
    """La API encola una contraseña nueva mientras el worker aplica la anterior.

    Cada uno en su conexión, como en producción: la API confirma la nueva
    mientras el worker espera a IsardVDI.
    """

    NEW = "Nueva-Clave-2026!"

    @pytest.fixture()
    def api(self, race_engine: Engine) -> Generator[Session, None, None]:
        with Session(race_engine) as session:
            yield session

    @pytest.fixture()
    def worker(self, race_engine: Engine) -> Generator[Session, None, None]:
        with Session(race_engine) as session:
            yield session

    def _queue(self, api: Session, user_id: str, password: str) -> None:
        assert linked_accounts.queue_password(api, api.get(User, user_id), password)

    def _new_password_during_create(
        self, isard: FakeIsard, api: Session, user_id: str, monkeypatch: pytest.MonkeyPatch,
        error: Exception | None = None,
    ) -> None:
        """Mientras el worker crea la cuenta en IsardVDI, llega otra contraseña."""
        create_user = isard.create_user

        def slow_create_user(**kwargs):
            monkeypatch.setattr(isard, "create_user", create_user)  # solo la primera vez
            self._queue(api, user_id, self.NEW)
            if error is not None:
                raise error
            return create_user(**kwargs)

        monkeypatch.setattr(isard, "create_user", slow_create_user)

    def _pending(self, api: Session, user_id: str) -> PasswordOutbox | None:
        api.expire_all()
        return api.query(PasswordOutbox).filter_by(user_id=user_id).one_or_none()

    def _account(self, api: Session, user_id: str) -> LinkedAccount:
        api.expire_all()
        return api.query(LinkedAccount).filter_by(user_id=user_id).one()

    def test_la_contrasena_nueva_no_se_borra_y_se_aplica_en_el_siguiente_ciclo(
        self, api: Session, worker: Session, race_teacher: str, isard: FakeIsard,
        settings: IsardSettings, keys, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self._queue(api, race_teacher, PASSWORD)
        self._new_password_during_create(isard, api, race_teacher, monkeypatch)
        email = api.get(User, race_teacher).email

        sync_directory(worker, isard, settings, NOW, full=False)
        assert isard.user(email).password == PASSWORD
        pending = self._pending(api, race_teacher)
        assert pending is not None and unseal(keys[1], pending.sealed) == self.NEW

        sync_directory(worker, isard, settings, NOW, full=False)
        assert isard.user(email).password == self.NEW
        assert self._pending(api, race_teacher) is None
        assert self._account(api, race_teacher).status == L.LINKED

    @pytest.mark.parametrize(
        "error",
        [IsardRequestError(400, "password_policy", "muy corta"), IsardRequestError(429, "too_many_requests")],
        ids=["rechazo", "rechazo-pasajero"],
    )
    def test_un_fallo_con_la_anterior_no_afecta_a_la_nueva(
        self, api: Session, worker: Session, race_teacher: str, isard: FakeIsard,
        settings: IsardSettings, keys, monkeypatch: pytest.MonkeyPatch, error: Exception,
    ) -> None:
        self._queue(api, race_teacher, PASSWORD)
        self._new_password_during_create(isard, api, race_teacher, monkeypatch, error)

        sync_directory(worker, isard, settings, NOW, full=False)
        # Ni se borra, ni hereda los intentos ni la espera de la anterior, ni
        # la cuenta pasa a error por ella.
        pending = self._pending(api, race_teacher)
        assert pending is not None and unseal(keys[1], pending.sealed) == self.NEW
        assert (pending.attempts, pending.last_error, pending.next_attempt_at) == (0, None, None)
        assert self._account(api, race_teacher).status == L.NEEDS_PASSWORD

        sync_directory(worker, isard, settings, NOW, full=False)
        assert isard.user(api.get(User, race_teacher).email).password == self.NEW
        assert self._pending(api, race_teacher) is None
        assert self._account(api, race_teacher).status == L.LINKED

class TestPeople:
    def _linked(self, world: World, **kw) -> User:
        ana = world.teacher(**kw)
        world.password(ana)
        world.run()
        return ana

    def test_quien_aun_no_tiene_cuenta_queda_pendiente_de_contrasena(self, world: World) -> None:
        ana = world.teacher()
        world.run()
        assert world.account(ana).status == L.NEEDS_PASSWORD
        assert world.isard.users == {}

    def test_cambiar_de_centro_cambia_de_grupo(self, world: World) -> None:
        ana = self._linked(world)
        other = world.make_center(name="IES Hernani", code="HER")
        ana.training_center_id = other.id
        world.db.commit()
        world.run()
        assert world.isard.user(ana.email).group == world.isard.group(center_gid(other.id)).id

    def test_pasar_a_administrador_cambia_el_rol(self, world: World) -> None:
        ana = self._linked(world)
        ana.role = Role.ADMIN
        world.db.commit()
        world.run()
        assert world.isard.user(ana.email).role == "manager"

    def test_cambio_de_email_con_contrasena_recrea_la_cuenta_y_traspasa_las_plantillas(
        self, world: World
    ) -> None:
        ana = self._linked(world)
        old = world.isard.user(ana.email)
        world.isard.templates = [IsardTemplate("t1", "PLC", None, old.id, "Stopped")]
        ana.email = "ana.garcia@usurbil.eus"
        world.db.commit()
        world.password(ana)
        world.run(full=False)
        new = world.isard.user("ana.garcia@usurbil.eus")
        assert new.password == PASSWORD and new.active
        assert world.isard.users[old.id].active is False
        assert world.isard.templates[0].owner_id == new.id
        account = world.account(ana)
        assert (account.external_id, account.username, account.status) == (new.id, ana.email, L.LINKED)

    def test_cambio_de_email_sin_contrasena_espera_al_proximo_login(self, world: World) -> None:
        ana = self._linked(world)
        old = world.isard.user(ana.email)
        ana.email = "ana.garcia@usurbil.eus"
        world.db.commit()
        world.run()
        new = world.isard.user("ana.garcia@usurbil.eus")
        assert new is not None and new.password != PASSWORD
        assert world.isard.users[old.id].active is False
        assert world.account(ana).status == L.NEEDS_PASSWORD

    def test_desactivar_desactiva_la_cuenta_y_sus_plantillas_pasan_al_worker(self, world: World) -> None:
        ana = self._linked(world)
        user = world.isard.user(ana.email)
        world.isard.templates = [IsardTemplate("t1", "PLC", None, user.id, "Stopped")]
        ana.is_active = False
        world.db.commit()
        world.run()
        assert world.isard.users[user.id].active is False
        assert world.isard.templates[0].owner_id == WORKER_ID
        assert world.account(ana).status == L.DISABLED

    def test_reactivar_reactiva_la_cuenta_y_pide_la_contrasena(self, world: World) -> None:
        ana = self._linked(world)
        ana.is_active = False
        world.db.commit()
        world.run()
        ana.is_active = True
        world.db.commit()
        world.run()
        assert world.isard.user(ana.email).active is True
        assert world.account(ana).status == L.NEEDS_PASSWORD

    def test_borrar_el_usuario_desactiva_la_cuenta(self, world: World) -> None:
        ana = self._linked(world)
        user_id = world.account(ana).external_id
        world.db.delete(ana)
        world.db.commit()
        world.run()
        assert world.isard.users[user_id].active is False
        assert world.db.query(LinkedAccount).count() == 0

    def test_si_la_borran_a_mano_en_isardvdi_se_recrea_con_la_proxima_contrasena(self, world: World) -> None:
        ana = self._linked(world)
        world.isard.users.clear()
        world.run()
        assert world.account(ana).status == L.NEEDS_PASSWORD
        world.password(ana)
        world.run(full=False)
        assert world.isard.user(ana.email) is not None
        assert world.account(ana).status == L.LINKED

    def test_nunca_se_pide_crear_un_admin_de_isardvdi(self, world: World) -> None:
        admin = world.make_user(email="admin@remaket.eus", role=Role.ADMIN)
        world.password(admin)
        world.run()
        assert all(u.role != "admin" for u in world.isard.users.values())


class TestAttention:
    def test_hay_trabajo_urgente_con_contrasenas_o_maquetas_sin_usuario(self, world: World) -> None:
        directory = Directory(world.db, world.isard, world.settings, NOW)
        assert directory.needs_attention() is False
        ana = world.teacher()
        world.password(ana)
        assert directory.needs_attention() is True


class TestGatewayGroups:
    """Grupo de IsardVDI por gateway, con el usuario de su maqueta como grupo secundario."""

    def _mockup(self, world: World, slug: str, template: str | None = "tpl-1") -> Mockup:
        teacher = world.teacher(email=f"{slug}@usurbil.eus")
        mockup = Mockup(id=str(uuid4()), name=slug.upper(), slug=slug, training_center_id=world.center.id,
                        created_by_id=teacher.id, isard_template_id=template)
        world.db.add(mockup)
        world.db.commit()
        return mockup

    def _gateway(self, world: World, mockup: Mockup | None, name: str = "hex-01") -> Gateway:
        gateway = Gateway(name=name, training_center_id=world.center.id,
                          mockup_id=mockup.id if mockup else None)
        world.db.add(gateway)
        world.db.commit()
        return gateway

    def _group(self, world: World, gateway: Gateway):
        return world.isard.group(gateway_vpn.isard_group_gid(gateway.id))

    def test_el_usuario_de_la_maqueta_entra_en_el_grupo_del_gateway(self, world: World) -> None:
        mockup = self._mockup(world, "plc")
        gateway = self._gateway(world, mockup)
        world.run(full=False)  # basta la pasada rápida
        group = self._group(world, gateway)
        assert group.name == "Gateway hex-01"
        assert world.isard.members(group.id) == ["plc"]
        world.db.refresh(gateway)
        assert gateway.isard_group_id == group.id
        assert gateway_vpn.isard_synced(gateway)
        # Ya no queda nada urgente: no se repite en cada vuelta.
        assert not directory_needs_attention(world.db, world.isard, world.settings, NOW)
        calls = world.isard.count("add_secondary_group")
        world.run(full=False)
        assert world.isard.count("add_secondary_group") == calls

    def test_al_reasignar_el_gateway_cambia_el_miembro(self, world: World) -> None:
        plc, robot = self._mockup(world, "plc"), self._mockup(world, "robot")
        gateway = self._gateway(world, plc)
        world.run(full=False)
        gateway.mockup_id = robot.id
        world.db.commit()
        assert directory_needs_attention(world.db, world.isard, world.settings, NOW)

        world.run(full=False)
        assert world.isard.members(self._group(world, gateway).id) == ["robot"]

    def test_al_liberar_el_gateway_el_grupo_queda_vacio(self, world: World) -> None:
        gateway = self._gateway(world, self._mockup(world, "plc"))
        world.run(full=False)
        gateway.mockup_id = None
        world.db.commit()
        world.run(full=False)
        assert world.isard.members(self._group(world, gateway).id) == []
        world.db.refresh(gateway)
        assert gateway.isard_member_id is None and gateway_vpn.isard_synced(gateway)

    def test_gateway_sin_maqueta_tiene_grupo_vacio(self, world: World) -> None:
        gateway = self._gateway(world, None)
        world.run(full=False)
        assert world.isard.members(self._group(world, gateway).id) == []

    def test_maqueta_sin_plantilla_no_tiene_usuario_que_meter(self, world: World) -> None:
        gateway = self._gateway(world, self._mockup(world, "sin-plantilla", template=None))
        world.run(full=False)
        assert world.isard.members(self._group(world, gateway).id) == []
        world.db.refresh(gateway)
        assert gateway_vpn.isard_synced(gateway)

    def test_quita_del_grupo_a_quien_no_debe_estar(self, world: World) -> None:
        gateway = self._gateway(world, self._mockup(world, "plc"))
        self._mockup(world, "otra")
        world.run(full=False)
        group = self._group(world, gateway)
        # Alguien la añade a mano en IsardVDI: el repaso completo lo corrige.
        world.isard.add_secondary_group(world.isard.user("otra").id, group.id)
        world.run(full=True)
        assert world.isard.members(group.id) == ["plc"]

    def test_renombrar_el_gateway_renombra_el_grupo(self, world: World) -> None:
        gateway = self._gateway(world, None)
        world.run(full=True)
        gateway.name = "hex-99"
        world.db.commit()
        world.run(full=True)
        assert self._group(world, gateway).name == "Gateway hex-99"

    def test_borrar_el_gateway_borra_su_grupo(self, world: World) -> None:
        gateway = self._gateway(world, self._mockup(world, "plc"))
        world.run(full=True)
        gid = gateway_vpn.isard_group_gid(gateway.id)
        group_id = world.isard.group(gid).id
        world.db.delete(gateway)
        world.db.commit()
        world.run(full=True)
        assert world.isard.group(gid) is None
        # IsardVDI no quita el grupo borrado a quien lo tiene como secundario: lo hace ReMaKET.
        assert group_id not in world.isard.user("plc").secondary_groups

    def test_si_no_puede_quitar_el_grupo_secundario_no_lo_borra_aun(self, world: World) -> None:
        gateway = self._gateway(world, self._mockup(world, "plc"))
        world.run(full=True)
        gid = gateway_vpn.isard_group_gid(gateway.id)
        group_id = world.isard.group(gid).id
        world.db.delete(gateway)
        world.db.commit()
        world.isard.failures["remove_secondary_group"] = [IsardRequestError(500, "boom")]
        world.run(full=True)
        assert world.isard.group(gid) is not None
        world.run(full=True)
        assert world.isard.group(gid) is None
        assert group_id not in world.isard.user("plc").secondary_groups

    def test_un_fallo_de_isard_no_marca_el_gateway_como_sincronizado(self, world: World) -> None:
        gateway = self._gateway(world, self._mockup(world, "plc"))
        world.isard.failures["add_secondary_group"] = [IsardRequestError(500, "boom")]
        world.run(full=False)
        world.db.refresh(gateway)
        assert not gateway_vpn.isard_synced(gateway)
        world.run(full=False)
        world.db.refresh(gateway)
        assert gateway_vpn.isard_synced(gateway)
