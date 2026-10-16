# Guía de instalación del script cliente de Remaket

Esta guía describe todos los pasos necesarios para configurar un servidor externo
que necesite integrarse con la API de Remaket mediante el script `remaket_hooks.py`.

---

## Índice

1. [Requisitos previos](#1-requisitos-previos)
2. [Sincronización horaria con NTP](#2-sincronización-horaria-con-ntp)
3. [Instalación de Python y dependencias](#3-instalación-de-python-y-dependencias)
4. [Instalación del script](#4-instalación-del-script)
5. [Configuración del script](#5-configuración-del-script)
6. [Verificación manual](#6-verificación-manual)
7. [Automatización con cron](#7-automatización-con-cron)
8. [Automatización con systemd timer (alternativa recomendada)](#8-automatización-con-systemd-timer-alternativa-recomendada)
9. [Seguridad del servidor](#9-seguridad-del-servidor)
10. [Solución de problemas](#10-solución-de-problemas)

---

## 1. Requisitos previos

| Requisito | Versión mínima |
|---|---|
| Sistema operativo | Ubuntu 20.04 / Debian 11 / RHEL 8 o superior |
| Python | 3.9+ |
| Acceso a internet saliente (HTTPS) | Puerto 443 hacia `remaket.icjardin.com` |
| Acceso root o sudo | Para instalar paquetes y configurar servicios |

Verificar la versión de Python instalada:

```bash
python3 --version
```

---

## 2. Sincronización horaria con NTP

> **Crítico.** La API rechaza peticiones cuyo timestamp difiera más de ±5 minutos
> del reloj del servidor. Un reloj desincronizado provoca errores `401 Timestamp caducado`.

### Ubuntu / Debian

```bash
# Instalar y activar systemd-timesyncd (incluido por defecto en Ubuntu 20.04+)
sudo apt update
sudo apt install -y systemd-timesyncd

# Establecer zona horaria de Madrid
sudo timedatectl set-timezone Europe/Madrid

# Activar sincronización NTP
sudo timedatectl set-ntp true

# Verificar estado
timedatectl status
```

La salida debe mostrar `NTP service: active` y `System clock synchronized: yes`.

### RHEL / Rocky Linux / AlmaLinux

```bash
# Instalar chrony (recomendado sobre ntpd)
sudo dnf install -y chrony

# Establecer zona horaria de Madrid
sudo timedatectl set-timezone Europe/Madrid

# Activar y arrancar el servicio
sudo systemctl enable --now chronyd

# Verificar sincronización
chronyc tracking
```

La línea `System time` debe mostrar un desfase inferior a 1 segundo.

### Verificación universal

```bash
# El reloj debe mostrar la hora correcta de Madrid
date
```

---

## 3. Instalación de Python y dependencias

### Ubuntu / Debian

```bash
sudo apt update
sudo apt install -y python3 python3-pip python3-venv
```

### RHEL / Rocky Linux

```bash
sudo dnf install -y python3 python3-pip
```

### Instalar la librería `requests`

Se recomienda usar un entorno virtual para aislar las dependencias:

```bash
# Crear el directorio de instalación
sudo mkdir -p /opt/remaket
sudo chown $USER:$USER /opt/remaket

# Crear entorno virtual
python3 -m venv /opt/remaket/venv

# Activar el entorno e instalar requests
source /opt/remaket/venv/bin/activate
pip install requests
deactivate
```

---

## 4. Instalación del script

Copiar el fichero `remaket_hooks.py` (proporcionado por el administrador de Remaket)
al directorio de instalación:

```bash
cp remaket_hooks.py /opt/remaket/remaket_hooks.py
chmod 750 /opt/remaket/remaket_hooks.py
```

> El permiso `750` evita que otros usuarios del sistema puedan leer la clave API
> que contiene el script.

---

## 5. Configuración del script

Abrir el script con un editor y localizar el bloque de configuración al inicio del fichero:

```bash
nano /opt/remaket/remaket_hooks.py
```

Ajustar los siguientes valores:

```python
# ── Configuración ──────────────────────────────────────────────────────────────
API_BASE_URL = "https://remaket.icjardin.com/api"   # No modificar salvo cambio de dominio
SERVER_API_KEY = "PEGAR_AQUI_LA_CLAVE_PROPORCIONADA_POR_EL_ADMINISTRADOR"
REQUEST_TIMEOUT = 10  # segundos de espera máxima por petición
```

> **Importante:** La clave `SERVER_API_KEY` es secreta. No la compartas ni la incluyas
> en repositorios de código. Si se compromete, notificar al administrador de Remaket
> para rotarla.

Guardar y cerrar el fichero (`Ctrl+O`, `Enter`, `Ctrl+X` en nano).

---

## 6. Verificación manual

Antes de automatizar, comprobar que el script funciona correctamente de forma manual.

### 6.1 Solo comprobación de reserva

Sustituir `<ID_MAQUETA>` por el identificador UUID de la maqueta asignada:

```bash
/opt/remaket/venv/bin/python3 /opt/remaket/remaket_hooks.py <ID_MAQUETA>
```

Respuesta esperada si **no hay reserva próxima**:
```
[INFO] Comprobando reservas para maqueta: <ID_MAQUETA>
[INFO] No hay reserva en los próximos 15 minutos.
```

Respuesta esperada si **hay reserva próxima**:
```
[INFO] Comprobando reservas para maqueta: <ID_MAQUETA>
[INFO] Reserva encontrada:
       ID:      xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
       Alumno:  Nombre Apellido <alumno@correo.com>
       Inicio:  2026-05-28T09:00:00+00:00
       Fin:     2026-05-28T10:00:00+00:00
[WARN] No se proporcionó --vm-url; email no enviado.
```

### 6.2 Comprobación + envío de email

```bash
/opt/remaket/venv/bin/python3 /opt/remaket/remaket_hooks.py <ID_MAQUETA> \
  --vm-url "https://direccion-de-la-vm/vnc"
```

Respuesta esperada si hay reserva y el email se envía correctamente:
```
[INFO] Comprobando reservas para maqueta: <ID_MAQUETA>
[INFO] Reserva encontrada: ...
[INFO] Enviando email con URL de VM: https://direccion-de-la-vm/vnc
[OK] Email enviado: Email enviado correctamente
```

### Códigos de error comunes

| Código HTTP | Causa | Solución |
|---|---|---|
| `401 Timestamp caducado` | El reloj del servidor cliente no está sincronizado | Revisar paso 2 (NTP) |
| `401 API key inválida` | La clave `SERVER_API_KEY` es incorrecta | Verificar el valor en el script |
| `404 Reserva no encontrada` | El `reservation_id` no existe | Usar el ID devuelto por el primer endpoint |
| `409 La reserva ha sido cancelada` | La reserva fue cancelada antes del envío | Normal, no requiere acción |
| `ConnectionError` | No hay conectividad con la API | Verificar acceso al puerto 443 |

---

## 7. Automatización con cron

Editar el crontab del sistema (se recomienda usar el usuario `root` o un usuario dedicado):

```bash
sudo crontab -e
```

Añadir la siguiente línea para ejecutar el script **cada 15 minutos**,
redirigiendo la salida a un fichero de log:

```cron
*/15 * * * * /opt/remaket/venv/bin/python3 /opt/remaket/remaket_hooks.py <ID_MAQUETA> --vm-url "https://direccion-de-la-vm/vnc" >> /var/log/remaket_hooks.log 2>&1
```

> Sustituir `<ID_MAQUETA>` y la URL de la VM por los valores reales.

Verificar que el cron se ha guardado correctamente:

```bash
sudo crontab -l
```

### Rotación del log (opcional pero recomendado)

Crear el fichero de configuración de logrotate:

```bash
sudo nano /etc/logrotate.d/remaket_hooks
```

Contenido:

```
/var/log/remaket_hooks.log {
    daily
    rotate 7
    compress
    missingok
    notifempty
}
```

---

## 8. Automatización con systemd timer (alternativa recomendada)

Los timers de systemd son más robustos que cron: registran el estado de cada ejecución,
permiten reintentos y facilitan la depuración.

### 8.1 Crear el servicio

```bash
sudo nano /etc/systemd/system/remaket-hooks.service
```

Contenido (ajustar `<ID_MAQUETA>` y la URL de la VM):

```ini
[Unit]
Description=Remaket – Comprobación de reservas y envío de acceso VM
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=root
ExecStart=/opt/remaket/venv/bin/python3 /opt/remaket/remaket_hooks.py <ID_MAQUETA> --vm-url "https://direccion-de-la-vm/vnc"
StandardOutput=journal
StandardError=journal
```

### 8.2 Crear el timer

```bash
sudo nano /etc/systemd/system/remaket-hooks.timer
```

Contenido:

```ini
[Unit]
Description=Ejecutar remaket-hooks cada 15 minutos

[Timer]
OnBootSec=2min
OnUnitActiveSec=15min
AccuracySec=30s

[Install]
WantedBy=timers.target
```

### 8.3 Activar el timer

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now remaket-hooks.timer

# Verificar que el timer está activo
sudo systemctl list-timers remaket-hooks.timer
```

### 8.4 Ver logs de ejecución

```bash
sudo journalctl -u remaket-hooks.service -f
```

---

## 9. Seguridad del servidor

- **Permisos del script:** el fichero `/opt/remaket/remaket_hooks.py` debe ser legible
  únicamente por el usuario que lo ejecuta (`chmod 750`).
- **No versionar la clave:** no subir el script con la `SERVER_API_KEY` real a ningún
  repositorio de código. Si se necesita versionar, usar una variable de entorno y
  leerla con `os.environ.get("SERVER_API_KEY")`.
- **NTP obligatorio:** sin sincronización de reloj, el mecanismo anti-replay no funciona.
- **Rotación de clave:** si la `SERVER_API_KEY` se ve comprometida, contactar al
  administrador de Remaket para generar una nueva. Tras la rotación, actualizar el
  valor en todos los servidores cliente.
- **Acceso saliente mínimo:** el servidor solo necesita acceso saliente a
  `remaket.icjardin.com` por el puerto `443` (HTTPS). No se necesita ningún puerto
  entrante adicional.

---

## 10. Solución de problemas

### Verificar conectividad con la API

```bash
curl -v https://remaket.icjardin.com/api/health
```

Respuesta esperada: `{"status": "ok"}`

### Probar autenticación manualmente

```bash
curl -s \
  -H "X-API-Key: <SERVER_API_KEY>" \
  -H "X-Timestamp: $(date +%s)" \
  "https://remaket.icjardin.com/api/server/check-reservation/<ID_MAQUETA>"
```

### Comprobar sincronización NTP

```bash
# Ubuntu/Debian
timedatectl status | grep -E "synchronized|NTP"

# RHEL/Rocky
chronyc tracking | grep "System time"
```

### El script devuelve siempre `No hay reserva`

Verificar que el `<ID_MAQUETA>` utilizado coincide exactamente con el campo `id`
(UUID) de la maqueta en la base de datos de Remaket. Pedirlo al administrador si
no se dispone de él.
