"""
Script de datos demo para Remaket.
Ejecutar: python seed.py (desde el directorio backend/)
"""
import os
import sys
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

_MADRID_TZ = ZoneInfo("Europe/Madrid")

# Asegurar que el directorio backend está en el path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from passlib.context import CryptContext

from app.config import settings
from app.database import SessionLocal
from app.schemas.base import validate_password
from app.models import (
    AvailabilitySlot,
    Language,
    Mockup,
    MockupImage,
    MockupResource,
    MockupResourceTranslation,
    MockupTranslation,
    Reservation,
    Role,
    TrainingCenter,
    User,
)
from app.models.enums import MaterialType, ReservationStatus, ResourceKind

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

DEMO_CENTER_CODE = "010137"
DEMO_CENTER_NAME = "CIFP CIUDAD JARDIN LHII"


def check_demo_passwords() -> None:
    """Falla si alguna contraseña demo no cumple la política de la API.

    El seed guarda el hash directamente, así que una contraseña que no cumpla
    `StrongPassword` entraría igual, pero luego no se podría volver a fijar
    desde ReMaKET (cambio, alta o restablecimiento responderían 422).
    """
    invalid = []
    for who in ("admin", "teacher", "student"):
        try:
            validate_password(getattr(settings, f"default_{who}_password"))
        except ValueError:
            invalid.append(f"DEFAULT_{who.upper()}_PASSWORD")
    if invalid:
        sys.exit(
            "❌ Contraseñas demo que no cumplen la política de la API "
            "(al menos 8 caracteres con mayúscula, minúscula, número y símbolo): "
            + ", ".join(invalid)
        )


def seed() -> None:
    check_demo_passwords()
    db = SessionLocal()
    try:
        # ─── Centro base para los datos demo ───────────────────────────────
        center = db.query(TrainingCenter).filter(TrainingCenter.code == DEMO_CENTER_CODE).first()
        if not center:
            center = TrainingCenter(
                id=str(uuid4()),
                name=DEMO_CENTER_NAME,
                code=DEMO_CENTER_CODE,
                description="Centro base para los datos demo de Remaket",
                logo_url=None,
                website_url=None,
            )
            db.add(center)
            db.flush()
            print(f"✓ Centro creado: {center.name}")
        else:
            print(f"  Centro ya existe: {center.name}")

        # ─── Usuarios demo ────────────────────────────────────────────────
        def upsert_user(email: str, first_name: str, last_name: str, role: Role, password: str) -> User:
            user = db.query(User).filter(User.email == email.lower()).first()
            if not user:
                user = User(
                    id=str(uuid4()),
                    first_name=first_name,
                    last_name=last_name,
                    email=email.lower(),
                    password_hash=pwd_context.hash(password),
                    role=role,
                    locale=Language.ES,
                    is_active=True,
                    training_center_id=center.id,
                )
                db.add(user)
                db.flush()
                print(f"✓ Usuario creado: {email} ({role.value})")
            else:
                if user.training_center_id != center.id:
                    user.training_center_id = center.id
                    db.flush()
                    print(f"✓ Usuario reasignado al centro base: {email}")
                else:
                    print(f"  Usuario ya existe: {email}")
            return user

        admin = upsert_user(
            settings.default_admin_email, "Admin", "Remaket", Role.ADMIN, settings.default_admin_password
        )
        teacher = upsert_user(
            settings.default_teacher_email, "Irakasle", "Demo", Role.TEACHER, settings.default_teacher_password
        )
        student = upsert_user(
            settings.default_student_email, "Alumno", "Demo", Role.STUDENT, settings.default_student_password
        )

        # ─── Maqueta demo ──────────────────────────────────────────────────
        mockup = db.query(Mockup).filter(Mockup.slug == "maqueta-demo-plc").first()
        if not mockup:
            mockup = Mockup(
                id=str(uuid4()),
                name="Maqueta Demo PLC",
                slug="maqueta-demo-plc",
                is_published=True,
                training_center_id=center.id,
                created_by_id=teacher.id,
            )
            db.add(mockup)
            db.flush()

            # Textos multidioma
            db.add(MockupTranslation(
                id=str(uuid4()),
                mockup_id=mockup.id,
                language=Language.ES,
                name="Maqueta Demo PLC",
                short_description="Maqueta virtual de un sistema de control PLC Siemens S7-1200",
                description=(
                    "Esta maqueta permite practicar la programación de PLCs Siemens "
                    "S7-1200 en un entorno virtualizado. Incluye una cinta transportadora "
                    "simulada con sensores de posición, actuadores y panel HMI."
                ),
            ))
            db.add(MockupTranslation(
                id=str(uuid4()),
                mockup_id=mockup.id,
                language=Language.EU,
                name="PLC Demo maketa",
                short_description="Siemens S7-1200 PLC kontrol-sistema baten maketa birtuala",
                description=(
                    "Maketa honek Siemens S7-1200 PLCak programatzen praktikatzeko aukera "
                    "ematen du ingurune birtualizatu batean. Posizio-sentsoreak, eragingailuak "
                    "eta HMI panela dituen garraiobide-zinta simulatu bat barne hartzen du."
                ),
            ))

            # Imágenes
            db.add(MockupImage(
                id=str(uuid4()),
                mockup_id=mockup.id,
                url="https://picsum.photos/seed/plc1/800/450",
                alt_text="Vista frontal de la maqueta PLC",
                position=0,
            ))
            db.add(MockupImage(
                id=str(uuid4()),
                mockup_id=mockup.id,
                url="https://picsum.photos/seed/plc2/800/450",
                alt_text="Detalle del panel de control",
                position=1,
            ))

            # Materiales
            mat1 = MockupResource(
                id=str(uuid4()), mockup_id=mockup.id, kind=ResourceKind.MATERIAL, position=0
            )
            db.add(mat1)
            db.flush()
            db.add(MockupResourceTranslation(
                id=str(uuid4()),
                resource_id=mat1.id,
                language=Language.ES,
                title="Manual de programación S7-1200",
                description="Guía completa de programación en Ladder y FBD",
                resource_type=MaterialType.PDF,
                url="https://files.remaket.local/s7-manual-es.pdf",
            ))
            db.add(MockupResourceTranslation(
                id=str(uuid4()),
                resource_id=mat1.id,
                language=Language.EU,
                title="S7-1200 programazio eskuliburua",
                description="Ladder eta FBD programazioaren gida osoa",
                resource_type=MaterialType.PDF,
                url="https://files.remaket.local/s7-manual-eu.pdf",
            ))

            mat2 = MockupResource(
                id=str(uuid4()), mockup_id=mockup.id, kind=ResourceKind.MATERIAL, position=1
            )
            db.add(mat2)
            db.flush()
            db.add(MockupResourceTranslation(
                id=str(uuid4()),
                resource_id=mat2.id,
                language=Language.ES,
                title="Tutorial en vídeo: primera sesión",
                description="Vídeo introductorio de 20 minutos",
                resource_type=MaterialType.VIDEO,
                url="https://videos.remaket.local/plc-intro",
            ))

            # Prácticas
            prac1 = MockupResource(
                id=str(uuid4()), mockup_id=mockup.id, kind=ResourceKind.PRACTICE, position=0
            )
            db.add(prac1)
            db.flush()
            db.add(MockupResourceTranslation(
                id=str(uuid4()),
                resource_id=prac1.id,
                language=Language.ES,
                title="Práctica 1: Control de cinta transportadora",
                description="Implementa el control de marcha/paro y variador de velocidad",
                pdf_url="https://files.remaket.local/practica1-plc.pdf",
            ))
            db.add(MockupResourceTranslation(
                id=str(uuid4()),
                resource_id=prac1.id,
                language=Language.EU,
                title="1. Praktika: Garraiobide-zinten kontrola",
                description="Abiadura aldagailuaren eta martxa/geldieraren kontrola inplementatu",
                pdf_url="https://files.remaket.local/practica1-plc-eu.pdf",
            ))

            # Ejemplos
            ex1 = MockupResource(
                id=str(uuid4()), mockup_id=mockup.id, kind=ResourceKind.EXAMPLE, position=0
            )
            db.add(ex1)
            db.flush()
            db.add(MockupResourceTranslation(
                id=str(uuid4()),
                resource_id=ex1.id,
                language=Language.ES,
                title="Ejemplo resuelto: semáforo industrial",
                description="Solución comentada de un sistema de semáforo industrial con S7-1200",
                pdf_url="https://files.remaket.local/ejemplo-semaforo.pdf",
            ))

            # Recursos docentes
            teach1 = MockupResource(
                id=str(uuid4()),
                mockup_id=mockup.id,
                kind=ResourceKind.TEACHING_RESOURCE,
                position=0,
            )
            db.add(teach1)
            db.flush()
            db.add(MockupResourceTranslation(
                id=str(uuid4()),
                resource_id=teach1.id,
                language=Language.ES,
                title="Guía didáctica del profesorado",
                description="Sugerencias de evaluación y temporización de la maqueta",
                pdf_url="https://files.remaket.local/guia-docente-plc.pdf",
            ))
            db.flush()
            print(f"✓ Maqueta creada: {mockup.name}")
        else:
            if mockup.training_center_id != center.id:
                mockup.training_center_id = center.id
                db.flush()
                print(f"✓ Maqueta reasignada al centro base: {mockup.name}")
            else:
                print(f"  Maqueta ya existe: {mockup.name}")

        # ─── Huecos de disponibilidad demo ────────────────────────────────
        existing_slots = db.query(AvailabilitySlot).filter(
            AvailabilitySlot.mockup_id == mockup.id
        ).count()

        if existing_slots == 0:
            base_date = datetime.now(_MADRID_TZ).replace(
                hour=9, minute=0, second=0, microsecond=0
            ) + timedelta(days=1)

            for i in range(5):
                slot_day = base_date + timedelta(days=i)
                slot = AvailabilitySlot(
                    id=str(uuid4()),
                    mockup_id=mockup.id,
                    starts_at=slot_day,
                    ends_at=slot_day + timedelta(hours=2),
                    capacity=3,
                )
                db.add(slot)
            db.flush()

            # Una reserva demo para el primer slot
            first_slot = db.query(AvailabilitySlot).filter(
                AvailabilitySlot.mockup_id == mockup.id
            ).first()
            if first_slot:
                existing_res = db.query(Reservation).filter(
                    Reservation.slot_id == first_slot.id,
                    Reservation.student_id == student.id,
                ).first()
                if not existing_res:
                    db.add(Reservation(
                        id=str(uuid4()),
                        mockup_id=mockup.id,
                        slot_id=first_slot.id,
                        student_id=student.id,
                        status=ReservationStatus.CONFIRMED,
                    ))

            db.flush()
            print("✓ Huecos y reserva demo creados")
        else:
            print(f"  Huecos ya existen ({existing_slots})")

        db.commit()
        print("\n✅ Seed completado con éxito.")

    except Exception as e:
        db.rollback()
        print(f"\n❌ Error durante el seed: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
