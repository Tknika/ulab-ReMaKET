"""Cadenas de texto para los correos electrónicos del sistema.

Idiomas soportados: ES (español), EU (euskera), EN (inglés).
Fallback automático a ES si el locale no existe.
"""

_FALLBACK = "ES"


def _t(strings: dict, locale: str) -> dict:
    """Devuelve las cadenas del idioma solicitado, con fallback a ES."""
    key = (locale or _FALLBACK).upper()
    return strings.get(key, strings[_FALLBACK])


# ─── Confirmación de reserva (alumno) ───────────────────────────────────────

RESERVATION_CONFIRMATION = {
    "ES": {
        "subject": "Remaket — Reserva confirmada: {mockup_name}",
        "heading": "¡Reserva confirmada!",
        "hello": "Hola <strong>{student_name}</strong>,",
        "body": "Tu reserva para la práctica <strong>{mockup_name}</strong> ha sido confirmada.",
        "start": "Inicio",
        "end": "Fin",
        "ics_note": (
            "Se adjunta un archivo <strong>.ics</strong> que puedes añadir directamente a "
            "Google Calendar, Outlook, Apple Calendar o cualquier aplicación de calendario compatible."
        ),
        "reservation_id_label": "ID de reserva",
    },
    "EU": {
        "subject": "Remaket — Erreserba berretsia: {mockup_name}",
        "heading": "Erreserba berretsia!",
        "hello": "Kaixo <strong>{student_name}</strong>,",
        "body": "<strong>{mockup_name}</strong> praktikako erreserba berretsi da.",
        "start": "Hasiera",
        "end": "Amaiera",
        "ics_note": (
            "<strong>.ics</strong> fitxategi bat erantsi da, Google Calendar, Outlook, "
            "Apple Calendar edo bateragarria den beste edozein egutegi-aplikaziora zuzenean gehitu dezakezuna."
        ),
        "reservation_id_label": "Erreserba IDa",
    },
    "EN": {
        "subject": "Remaket — Reservation confirmed: {mockup_name}",
        "heading": "Reservation confirmed!",
        "hello": "Hello <strong>{student_name}</strong>,",
        "body": "Your reservation for practice <strong>{mockup_name}</strong> has been confirmed.",
        "start": "Start",
        "end": "End",
        "ics_note": (
            "A <strong>.ics</strong> file is attached that you can add directly to "
            "Google Calendar, Outlook, Apple Calendar or any compatible calendar application."
        ),
        "reservation_id_label": "Reservation ID",
    },
}

# ─── Nueva reserva (notificación al profesor) ────────────────────────────────

TEACHER_NEW_RESERVATION = {
    "ES": {
        "subject": "Remaket — Nueva reserva en «{mockup_name}»",
        "heading": "Nueva reserva",
        "hello": "Hola <strong>{teacher_name}</strong>,",
        "body": "Se ha realizado una nueva reserva en tu maqueta <strong>{mockup_name}</strong>.",
        "student_label": "Alumno",
        "email_label": "Email",
        "center_label": "Centro",
        "start": "Inicio",
        "end": "Fin",
    },
    "EU": {
        "subject": "Remaket — Erreserba berria «{mockup_name}» maketarako",
        "heading": "Erreserba berria",
        "hello": "Kaixo <strong>{teacher_name}</strong>,",
        "body": "Erreserba berri bat egin da zure <strong>{mockup_name}</strong> maketan.",
        "student_label": "Ikaslea",
        "email_label": "Helbide elektronikoa",
        "center_label": "Zentroa",
        "start": "Hasiera",
        "end": "Amaiera",
    },
    "EN": {
        "subject": "Remaket — New reservation for «{mockup_name}»",
        "heading": "New reservation",
        "hello": "Hello <strong>{teacher_name}</strong>,",
        "body": "A new reservation has been made for your mockup <strong>{mockup_name}</strong>.",
        "student_label": "Student",
        "email_label": "Email",
        "center_label": "Center",
        "start": "Start",
        "end": "End",
    },
}

# ─── Cancelación (notificación a profesores) ─────────────────────────────────

CANCELLATION_TO_TEACHERS = {
    "ES": {
        "subject": "Remaket — Reserva cancelada en «{mockup_name}»",
        "heading": "Reserva cancelada",
        "body": "El alumno <strong>{student_name}</strong> ha cancelado su reserva en <strong>{mockup_name}</strong>.",
        "student_label": "Alumno",
        "email_label": "Email",
        "center_label": "Centro",
        "start": "Inicio",
        "end": "Fin",
    },
    "EU": {
        "subject": "Remaket — Erreserba bertan behera «{mockup_name}» maketarako",
        "heading": "Erreserba bertan behera utzi da",
        "body": (
            "<strong>{student_name}</strong> ikasleak bere erreserba bertan behera utzi du "
            "<strong>{mockup_name}</strong> maketarako."
        ),
        "student_label": "Ikaslea",
        "email_label": "Helbide elektronikoa",
        "center_label": "Zentroa",
        "start": "Hasiera",
        "end": "Amaiera",
    },
    "EN": {
        "subject": "Remaket — Reservation cancelled for «{mockup_name}»",
        "heading": "Reservation cancelled",
        "body": (
            "Student <strong>{student_name}</strong> has cancelled their reservation for "
            "<strong>{mockup_name}</strong>."
        ),
        "student_label": "Student",
        "email_label": "Email",
        "center_label": "Center",
        "start": "Start",
        "end": "End",
    },
}

# ─── Cancelación (notificación al alumno) ────────────────────────────────────

CANCELLATION_TO_STUDENT = {
    "ES": {
        "subject": "Remaket — Tu reserva en «{mockup_name}» ha sido cancelada",
        "heading": "Tu reserva ha sido cancelada",
        "hello": "Hola <strong>{student_name}</strong>,",
        "body": "Tu reserva para <strong>{mockup_name}</strong> ha sido cancelada por el profesorado.",
        "reason_label": "Motivo",
        "start": "Inicio",
        "end": "Fin",
    },
    "EU": {
        "subject": "Remaket — Zure erreserba «{mockup_name}» maketarako bertan behera utzi da",
        "heading": "Zure erreserba bertan behera utzi da",
        "hello": "Kaixo <strong>{student_name}</strong>,",
        "body": "<strong>{mockup_name}</strong> maketarako zure erreserba irakasleriak bertan behera utzi du.",
        "reason_label": "Arrazoia",
        "start": "Hasiera",
        "end": "Amaiera",
    },
    "EN": {
        "subject": "Remaket — Your reservation for «{mockup_name}» has been cancelled",
        "heading": "Your reservation has been cancelled",
        "hello": "Hello <strong>{student_name}</strong>,",
        "body": "Your reservation for <strong>{mockup_name}</strong> has been cancelled by the teaching staff.",
        "reason_label": "Reason",
        "start": "Start",
        "end": "End",
    },
}

# ─── Recuperación de contraseña ──────────────────────────────────────────────

PASSWORD_RESET = {
    "ES": {
        "subject": "Remaket — Recuperación de contraseña",
        "heading": "Recuperación de contraseña",
        "body1": "Hemos recibido una solicitud para restablecer la contraseña de tu cuenta en Remaket.",
        "body2": "Haz clic en el botón para establecer una nueva contraseña. El enlace es válido durante <strong>1 hora</strong>.",
        "button": "Restablecer contraseña",
        "disclaimer": "Si no has solicitado este cambio, ignora este correo. Tu contraseña no se modificará.",
    },
    "EU": {
        "subject": "Remaket — Pasahitza berreskuratu",
        "heading": "Pasahitza berreskuratu",
        "body1": "Remaket-eko zure kontuaren pasahitza berrezartzeko eskaera jaso dugu.",
        "body2": "Pasahitz berri bat ezartzeko sakatu botoian. Esteka <strong>1 ordu</strong>z balio du.",
        "button": "Pasahitza berrezarri",
        "disclaimer": "Aldaketa hau eskatu ez baduzu, ez ikusi mezu honi. Zure pasahitza ez da aldatuko.",
    },
    "EN": {
        "subject": "Remaket — Password recovery",
        "heading": "Password recovery",
        "body1": "We have received a request to reset the password for your Remaket account.",
        "body2": "Click the button to set a new password. The link is valid for <strong>1 hour</strong>.",
        "button": "Reset password",
        "disclaimer": "If you did not request this change, ignore this email. Your password will not be changed.",
    },
}

# ─── Sesión VM a punto de comenzar (alumno) ──────────────────────────────────

VM_READY = {
    "ES": {
        "subject": "Remaket — Tu sesión en «{mockup_name}» está a punto de comenzar",
        "heading": "¡Tu sesión está a punto de comenzar!",
        "hello": "Hola <strong>{student_name}</strong>,",
        "body": (
            "En unos minutos podrás acceder a tu práctica <strong>{mockup_name}</strong>. "
            "A continuación encontrarás todos los detalles necesarios."
        ),
        "mockup_label": "Maqueta",
        "start": "Inicio",
        "end": "Fin",
        "vm_label": "Acceso VM",
        "info_label": "Info maqueta",
        "button": "Acceder a la máquina virtual",
        "footer_note": (
            "Puedes consultar los materiales y la descripción de la maqueta en el enlace de información "
            "antes de comenzar la sesión."
        ),
    },
    "EU": {
        "subject": "Remaket — Zure saioa «{mockup_name}» maketarako hasi berriko da",
        "heading": "Zure saioa hasi berriko da!",
        "hello": "Kaixo <strong>{student_name}</strong>,",
        "body": (
            "Minutu gutxitan <strong>{mockup_name}</strong> praktikara sartu ahal izango zara. "
            "Jarraian beharrezko xehetasun guztiak aurkituko dituzu."
        ),
        "mockup_label": "Maketa",
        "start": "Hasiera",
        "end": "Amaiera",
        "vm_label": "BM sarbidea",
        "info_label": "Maketaren informazioa",
        "button": "Makina birtualera sartu",
        "footer_note": (
            "Saioa hasi aurretik maketaren materialak eta deskribapena kontsulta ditzakezu "
            "informazio-estekaren bidez."
        ),
    },
    "EN": {
        "subject": "Remaket — Your session for «{mockup_name}» is about to start",
        "heading": "Your session is about to start!",
        "hello": "Hello <strong>{student_name}</strong>,",
        "body": (
            "In a few minutes you'll be able to access your practice <strong>{mockup_name}</strong>. "
            "Below you'll find all the necessary details."
        ),
        "mockup_label": "Mockup",
        "start": "Start",
        "end": "End",
        "vm_label": "VM access",
        "info_label": "Mockup info",
        "button": "Access the virtual machine",
        "footer_note": (
            "You can check the materials and description of the mockup at the information link "
            "before starting the session."
        ),
    },
}


def get_reservation_confirmation(locale: str) -> dict:
    return _t(RESERVATION_CONFIRMATION, locale)


def get_teacher_new_reservation(locale: str) -> dict:
    return _t(TEACHER_NEW_RESERVATION, locale)


def get_cancellation_to_teachers(locale: str) -> dict:
    return _t(CANCELLATION_TO_TEACHERS, locale)


def get_cancellation_to_student(locale: str) -> dict:
    return _t(CANCELLATION_TO_STUDENT, locale)


def get_password_reset(locale: str) -> dict:
    return _t(PASSWORD_RESET, locale)


def get_vm_ready(locale: str) -> dict:
    return _t(VM_READY, locale)
