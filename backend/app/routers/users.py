from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.guards import forbid_impersonation, get_current_user, require_role
from app.dependencies import PageDep, get_db
from app.models import User
from app.models.enums import Role
from app.schemas.auth import AuthUserResponse
from app.schemas.linked_account import LinkedAccountResponse, SyncLinkedAccountRequest
from app.schemas.user import (
    ChangePasswordRequest,
    ChangeUserPasswordRequest,
    CreateManagedUserRequest,
    ForceChangePasswordRequest,
    ImportStudentsCsvRequest,
    ImportStudentsCsvResult,
    ManagedUserAdminRequest,
    ManagedUserResponse,
    UpdateManagedUserRequest,
    UpdateProfileRequest,
)
from app.services import linked_accounts, user_service

router = APIRouter()


@router.get("/me", response_model=AuthUserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> AuthUserResponse:
    return user_service.get_me(current_user)


@router.patch("/me", response_model=AuthUserResponse)
def update_profile(
    dto: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    return user_service.update_profile(db, current_user, dto)


@router.post("/me/password", status_code=204)
def change_password(
    dto: ChangePasswordRequest,
    current_user: User = Depends(forbid_impersonation),
    db: Session = Depends(get_db),
) -> None:
    user_service.change_password(db, current_user, dto)


@router.post("/me/force-change-password", status_code=204)
def force_change_password(
    dto: ForceChangePasswordRequest,
    current_user: User = Depends(forbid_impersonation),
    db: Session = Depends(get_db),
) -> None:
    user_service.force_change_password(db, current_user, dto.new_password)


@router.get("/me/linked-accounts", response_model=list[LinkedAccountResponse])
def list_my_linked_accounts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LinkedAccountResponse]:
    """Cuentas del usuario en sistemas externos (hoy, IsardVDI) y su estado."""
    return linked_accounts.list_for_user(db, current_user)


@router.post("/me/linked-accounts/{provider}/sync", status_code=202)
def sync_my_linked_account(
    provider: str,
    dto: SyncLinkedAccountRequest,
    current_user: User = Depends(forbid_impersonation),
    db: Session = Depends(get_db),
) -> None:
    """Vuelve a sincronizar la contraseña; tiene que ser la de Remaket."""
    linked_accounts.sync_with_password(db, current_user, provider, dto.password)


# ─── Admin endpoints ──────────────────────────────────────────────────────────

@router.get("/admins", response_model=list[ManagedUserResponse])
def list_admins(
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[ManagedUserResponse]:
    return user_service.list_users_by_role(db, Role.ADMIN)


@router.post("/admins", response_model=ManagedUserResponse, status_code=201)
def create_admin(
    dto: CreateManagedUserRequest,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> ManagedUserResponse:
    admin_dto = ManagedUserAdminRequest(
        first_name=dto.first_name,
        last_name=dto.last_name,
        email=dto.email,
        password=dto.password,
        role=Role.ADMIN,
        locale=dto.locale,
        training_center_id=dto.training_center_id,
    )
    return user_service.create_managed_user(db, admin_dto)


@router.get("/teachers", response_model=list[ManagedUserResponse])
def list_teachers(
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[ManagedUserResponse]:
    return user_service.list_users_by_role(db, Role.TEACHER)


@router.post("/teachers", response_model=ManagedUserResponse, status_code=201)
def create_teacher(
    dto: CreateManagedUserRequest,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> ManagedUserResponse:
    teacher_dto = ManagedUserAdminRequest(
        first_name=dto.first_name,
        last_name=dto.last_name,
        email=dto.email,
        password=dto.password,
        role=Role.TEACHER,
        locale=dto.locale,
        training_center_id=dto.training_center_id,
    )
    return user_service.create_managed_user(db, teacher_dto)


@router.get("/manage", response_model=list[ManagedUserResponse])
def list_all_users(
    page: PageDep,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[ManagedUserResponse]:
    return page.apply(user_service.list_all_managed_users(db))


@router.post("/manage", response_model=ManagedUserResponse, status_code=201)
def create_user(
    dto: ManagedUserAdminRequest,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> ManagedUserResponse:
    return user_service.create_managed_user(db, dto)


@router.patch("/manage/{user_id}", response_model=ManagedUserResponse)
def update_user(
    user_id: str,
    dto: UpdateManagedUserRequest,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> ManagedUserResponse:
    return user_service.update_managed_user(db, user_id, dto)


@router.patch("/manage/{user_id}/password", status_code=204)
def admin_change_user_password(
    user_id: str,
    dto: ChangeUserPasswordRequest,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    user_service.change_user_password(db, user_id, dto)


@router.delete("/manage/{user_id}", status_code=204)
def delete_user(
    user_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    user_service.delete_user(db, user_id)


# ─── Teacher student management ───────────────────────────────────────────────

@router.get("/students", response_model=list[ManagedUserResponse])
def list_students(
    page: PageDep,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[ManagedUserResponse]:
    return page.apply(user_service.list_students_for_teacher(db, current_user))


@router.post("/students", response_model=ManagedUserResponse, status_code=201)
def create_student(
    dto: CreateManagedUserRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> ManagedUserResponse:
    return user_service.create_student(db, dto, current_user)


@router.patch("/students/{user_id}", response_model=ManagedUserResponse)
def update_student(
    user_id: str,
    dto: UpdateManagedUserRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> ManagedUserResponse:
    return user_service.update_student(db, user_id, dto, current_user)


@router.patch("/students/{user_id}/password", status_code=204)
def teacher_change_student_password(
    user_id: str,
    dto: ChangeUserPasswordRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> None:
    user_service.change_student_password(db, user_id, dto, current_user)


@router.delete("/students/{user_id}", status_code=204)
def delete_student(
    user_id: str,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> None:
    user_service.delete_student(db, user_id, current_user)


@router.post("/students/import-csv", response_model=ImportStudentsCsvResult)
def import_students_csv(
    dto: ImportStudentsCsvRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> ImportStudentsCsvResult:
    return user_service.import_students_csv(db, dto, current_user)
