# Despliegue con Ansible

Instala y actualiza ReMaKET en un servidor **ya creado y accesible por SSH** (la máquina, su IP y el registro DNS se preparan aparte).

## Distribuciones soportadas

Ubuntu 24.04 LTS, Ubuntu 26.04 LTS y Debian 13, en x86-64. Las tres están probadas en servidores reales (Hetzner Cloud) con la misma batería:

1. Instalación desde cero, incluido el certificado de Let's Encrypt.
2. Segunda ejecución sin ningún cambio.
3. Actualización de la aplicación a una versión nueva.
4. Actualización fallida a propósito: vuelta atrás con la base de datos restaurada.

En Ubuntu 26.04 además se ha probado la migración de un servidor con el Docker de la distribución al oficial, conservando los datos, y el flujo completo con IsardVDI.

Docker y Nginx vienen de sus repositorios oficiales, así que su versión es la misma en las tres. En cualquier otra distribución el playbook se detiene al empezar; `-e base_allow_unsupported_os=true` lo fuerza, bajo tu responsabilidad. ARM no está probado.

## Qué hace

| Rol | Qué deja en el servidor |
|---|---|
| `base` | Paquetes básicos, actualizaciones de seguridad automáticas (las de la distribución y las de nginx.org), zona horaria, swap (`base_swap_mb`, 4 GB por defecto) y firewall `ufw` con solo SSH, 80 y 443 abiertos. |
| `docker` | Docker Engine y el plugin de compose del [repositorio oficial de Docker](https://docs.docker.com/engine/install/): la misma versión en todas las distribuciones. Si el servidor tenía el Docker de la distribución, lo sustituye conservando imágenes, contenedores y volúmenes. |
| `proxy` | Nginx del host, del [repositorio oficial de nginx.org](https://nginx.org/en/linux_packages.html) (rama *stable*), como proxy inverso hacia `127.0.0.1:3003` con HTTP/2, y certificado de Let's Encrypt (reto HTTP, renovación automática con `certbot.timer`). Ver [Nginx del host](#nginx-del-host). |
| `remaket` | `git clone` del repositorio en `/opt/remaket`, `.env` e `isard.env` (secretos generados en el servidor con `scripts/init-env.sh`), `docker compose up --wait` y comprobación de `/api/health`. |
| `backup` | Copias de seguridad diarias (base de datos, ficheros de Garage y secretos) a un repositorio externo con restic: `backup.env` y el temporizador `remaket-backup.timer`. Ver [Copias de seguridad](#copias-de-seguridad). |

Requisitos:

- En tu equipo: Ansible (`ansible-core` 2.17 o superior).
- En el servidor: acceso SSH como `root` o con `sudo`, y el registro DNS de `remaket_domain` apuntando ya a su IP (Let's Encrypt lo comprueba). Si usas el proxy de Cloudflare, desactívalo (nube gris) al menos para la primera ejecución.

## Inventario

`inventory.yml` no se versiona: cada despliegue tiene el suyo. Parte de [`inventory.example.yml`](inventory.example.yml). Las variables principales:

| Variable | Para qué |
|---|---|
| `remaket_domain` | Dominio público. Da `WEB_URL` y el certificado. |
| `remaket_version` | Tag, rama o commit que se despliega. En producción, un tag de release. |
| `remaket_environment` | `production` o `staging`. Staging añade [`compose.staging.yml`](../../compose.staging.yml) (Mailpit en `https://<dominio>/mail/`) y carga los datos demo con contraseñas aleatorias (ver más abajo). |
| `remaket_env` | Valores de `.env` (ver `.env.example`): SMTP, `ISARD_LOGIN_URL`, `ISARD_MAX_CONCURRENT_VMS`… |
| `remaket_isard_env` | Valores de `isard.env` (ver `isard.env.example`): conexión del worker con IsardVDI. |
| `remaket_repo_url` | Por defecto, el repositorio de GitHub por HTTPS. |
| `proxy_letsencrypt_email` | Email para los avisos de Let's Encrypt (opcional). |
| `backup_repository`, `backup_password`, `backup_env` | Repositorio de las copias de seguridad, su contraseña y sus credenciales (ver [Copias de seguridad](#copias-de-seguridad)). |

El resto de variables, con sus valores por defecto, están en `roles/*/defaults/main.yml`.

Los secretos que genera el servidor (JWT, Garage, `GATEWAY_SECRETS_KEY`, par de claves de las contraseñas de IsardVDI, Mailpit y usuarios demo en staging) se crean una sola vez, se quedan en `/opt/remaket/.env` e `isard.env` y nunca salen de ahí. Cuando una versión nueva añade claves a `.env.example` (variables o secretos nuevos), el playbook las añade al `.env` del servidor con `scripts/init-env.sh --update`, generando los secretos; nunca cambia un valor que ya exista. Las contraseñas de los usuarios demo de staging (`DEFAULT_*_PASSWORD`) son `Rk1-` seguido de 24 caracteres hexadecimales aleatorios: el prefijo fijo garantiza la mayúscula, la minúscula, el número y el símbolo que exige la política de contraseñas de la API, de modo que se pueden volver a fijar desde ReMaKET. El playbook solo sustituye las que siguen siendo `ChangeMe123!`; si un servidor ya tenía otras (las de versiones anteriores eran solo hexadecimales y no cumplían la política), se conservan: los usuarios demo siguen entrando con ellas, pero si se cambian desde ReMaKET no se puede volver a ellas. La de Mailpit (`MAILPIT_UI_AUTH`) sigue siendo hexadecimal: no pasa por la API. Los que vienen de fuera (contraseña SMTP, cuenta del worker en IsardVDI) se guardan cifrados con `ansible-vault`:

```bash
ansible-vault create host_vars/remaket.example.org/vault.yml   # vault_smtp_pass: …
ansible-playbook site.yml --ask-vault-pass
```

### Repositorio privado

Mientras el repositorio sea privado, el servidor no puede clonarlo por HTTPS. La opción más sencilla es que lo clone con tu clave de GitHub reenviando el agente SSH:

```yaml
ansible_ssh_common_args: "-o ForwardAgent=yes"
remaket_repo_url: git@github.com:Tknika/ulab-ReMaKET.git
```

La alternativa es una *deploy key* de solo lectura en el servidor.

## Actualizar

Cambia `remaket_version` y vuelve a ejecutar el playbook. Para no tocar el sistema, basta con el rol de la aplicación:

```bash
ansible-playbook site.yml --tags remaket
```

Si la versión pedida es distinta de la desplegada, la actualización sigue estos pasos:

1. **Código y build**: se pasa el código a la versión nueva, se completan `.env` e `isard.env` con lo que pida (claves y secretos nuevos) y se construyen las imágenes con la anterior aún en marcha. La API y la web llevan la misma versión, el commit (`REMAKET_VERSION`, ver «Versión desplegada» en `docs/DESPLIEGUE.md`).
2. **Corte**: se para todo menos PostgreSQL (API, web, workers…), para que nadie escriba en la base de datos. A partir de aquí la web no responde, y los workers dejan de crear y cortar máquinas o de vigilar los gateways hasta que vuelven, momento en que se ponen al día.
3. **Copia**: `pg_dump` de la base de datos en `/opt/remaket-backups/` (se guardan las 10 últimas, `remaket_backup_keep`).
4. **Migraciones y arranque**: `docker compose up --wait`. El servicio `migrate` aplica las migraciones de Alembic antes de que arranque la API nueva.
5. **Comprobación**: `/api/health` debe responder `ok` con la versión nueva. Quien tenga la web abierta ve entonces el aviso «Hay una nueva versión de ReMaKET» con un botón para recargar.

Si cualquier paso falla, el playbook **vuelve solo a la versión anterior**: restaura el código, reconstruye sus imágenes (con su versión: en las pestañas que ya hubieran visto el aviso, desaparece), recrea la base de datos desde la copia (si llegó a hacerse) y arranca. Termina con error, indicando qué falló y los últimos logs.

Antes de empezar, el playbook se detiene si alguien ha cambiado a mano el código del servidor: esos cambios se perderían.

### Lo que no cubre

- **Ficheros subidos** (imágenes y PDFs de las maquetas): no están en PostgreSQL sino en Garage (volúmenes `garage-meta` y `garage-data`); la base de datos solo guarda su referencia. La copia de la actualización es solo de la base de datos. Para la vuelta atrás basta, porque ninguna migración toca esos ficheros (como mucho, lo subido durante una actualización fallida queda huérfano en Garage, sin efecto visible). Pero no es una copia de seguridad: para recuperarse de la pérdida del servidor están las [copias de seguridad](#copias-de-seguridad).
- **Migraciones irreversibles con datos nuevos**: la vuelta atrás restaura la base de datos tal como estaba justo antes de actualizar. Lo que se escriba con la versión nueva ya en marcha no se conserva si después se vuelve atrás a mano.
- **Sin corte**: hay unos minutos sin servicio (los del `up --wait`). Para evitarlo harían falta migraciones compatibles con ambas versiones y dos instancias, algo que hoy no compensa.

## Copias de seguridad

El rol `backup` programa una copia diaria completa del servidor: base de datos (`pg_dump`), ficheros subidos (el bucket de Garage, por su API S3) y configuración y secretos (`.env` e `isard.env`, que tienen secretos que solo existen en el servidor). [restic](https://restic.net/) la sube cifrada y deduplicada a un repositorio externo y aplica la retención. ReMaKET solo ve el resultado: lo muestra en **Administración → Copias de seguridad** y avisa por correo a la administración cuando una copia falla. Detalles, operación y restauración a mano en «Copias de seguridad» de [`docs/DESPLIEGUE.md`](../../docs/DESPLIEGUE.md#copias-de-seguridad).

```yaml
backup_repository: s3:https://s3.example.org/remaket-backups   # fuera del proveedor del servidor
backup_password: "{{ vault_backup_password }}"                  # cifra el repositorio
backup_env:                                                     # credenciales del repositorio
  AWS_ACCESS_KEY_ID: "{{ vault_backup_access_key }}"
  AWS_SECRET_ACCESS_KEY: "{{ vault_backup_secret_key }}"
```

| Variable | Por defecto | Para qué |
|---|---|---|
| `backup_repository` | (vacío: sin copias) | Repositorio de restic: `s3:…`, `rest:…`, `sftp:…` |
| `backup_password` | — | Contraseña del repositorio. Con vault, y custodiada además fuera del servidor y del inventario: sin ella las copias no se pueden leer |
| `backup_env` | `{}` | Variables de restic para el repositorio (credenciales S3, de rest-server…) |
| `backup_ssh_private_key`, `backup_ssh_known_hosts` | — | Para un repositorio SFTP |
| `backup_host` | `remaket_domain` | Nombre con el que se firman las copias y con el que se buscan al restaurar |
| `backup_keep_daily` / `_weekly` / `_monthly` | 7 / 4 / 6 | Retención |
| `backup_on_calendar` | `*-*-* 03:30:00` | Hora de la copia (con hasta 30 min de retraso aleatorio). Con otra frecuencia, ajustar `BACKUP_MAX_AGE_HOURS` en `remaket_env` |
| `backup_timer_enabled` | `true` | `false` instala el acceso al repositorio sin programar copias (servidores de prueba de restauración) |

Sin `backup_repository`, el playbook avisa de que el servidor no tiene copias. `--tags backup` aplica solo este rol.

### Restaurar

En un servidor nuevo, con el mismo inventario y la misma `remaket_version` que la copia (o posterior):

```bash
ansible-playbook site.yml restore.yml -e restore_confirm=true
```

`site.yml` instala ReMaKET vacío (sin arrancar los workers: con `restore_confirm`, `remaket_stopped_services` los deja parados para que no actúen sobre una base de datos vacía) y `restore.yml` restaura encima la última copia de `backup_host` (`scripts/restore.sh`): secretos, base de datos y ficheros; después vuelve a aplicar los valores del inventario, arranca y comprueba `/api/health`; tarda unos 4 minutos en un servidor de 2 vCPU. Conserva las claves del Garage nuevo y deja los ficheros de configuración anteriores en `before-restore.env` e `isard.before-restore.env`. Opciones: `-e restore_snapshot=<id>`, `-e restore_from_host=<nombre>` y, para probar la restauración en un servidor temporal, `-e restore_isolated=true` (sin `isard-worker` ni `gateway-monitor-worker`), con `remaket_environment: staging` y `backup_timer_enabled: false`.

## Versión de Docker

El playbook instala la última versión de Docker disponible la primera vez y **no la actualiza por su cuenta** (`unattended-upgrades` tampoco: solo aplica las actualizaciones de seguridad de la distribución y las de nginx.org). Así un cambio de versión de Docker no llega sin haberse probado. Para cambiarla:

```bash
ansible-playbook site.yml --tags docker -e docker_upgrade=true                                   # a la última
ansible-playbook site.yml --tags docker -e docker_version=5:29.10.1-1~ubuntu.26.04~resolute     # a una concreta
```

Las versiones disponibles se ven en el servidor con `apt-cache madison docker-ce`.

## Nginx del host

El rol `proxy` instala Nginx del repositorio de nginx.org, rama *stable*, con prioridad de apt (`/etc/apt/preferences.d/99nginx`) sobre el de la distribución: la misma versión en todos los servidores, en vez de la 1.24 de Ubuntu 24.04 o la 1.26 de Debian 13. `unattended-upgrades` aplica también sus actualizaciones (el rol `base` añade su origen, `base_unattended_upgrades_origins`). La rama *stable* solo recibe correcciones, y una vez al año pasa a la siguiente versión par (p. ej. de 1.30 a 1.32), que también llega sola; la configuración de ReMaKET no usa nada que cambie entre ellas.

Toda la configuración es del playbook, sin depender de la que traiga el paquete:

- `/etc/nginx/nginx.conf`: plantilla propia (`roles/proxy/templates/nginx.conf.j2`), con el usuario `nginx` del paquete de nginx.org.
- `/etc/nginx/conf.d/remaket.conf`: el sitio de ReMaKET. Se borra `conf.d/default.conf`, el servidor por defecto del paquete.

**HTTP/2** está activado en el servidor HTTPS (`http2 on;`). Los navegadores solo lo usan con TLS, así que antes de tener certificado el sitio va en HTTP/1.1; también puede quedarse en HTTP/1.1 detrás de un proxy con inspección TLS. Entre el Nginx del host y los contenedores todo sigue en HTTP/1.1. Para comprobarlo: `curl --http2 -sI https://<dominio>/ | head -1` debe empezar por `HTTP/2`.

**Tiempo real:** `location = /api/events` reenvía los *Server-Sent Events* sin búfer ni gzip y con conexiones largas (ver «Nginx del host» en `docs/DESPLIEGUE.md`).

**HTTP/3** está preparado pero apagado (`proxy_http3: false`): aporta poco a esta aplicación y muchas redes de los centros bloquean el UDP 443 (el navegador vuelve a TCP sin más). Con `proxy_http3: true`, Nginx escucha también en QUIC, anuncia `Alt-Svc` y se abre el UDP 443 en `ufw`; al volver a `false`, se cierra.

### Servidores instalados con el Nginx de la distribución

Basta con volver a ejecutar el playbook (`--tags base,proxy` si no se quiere tocar la aplicación). El rol añade el repositorio, sustituye el paquete (apt retira `nginx-common`), escribe `nginx.conf` y el sitio en `conf.d/`, borra el antiguo de `sites-available`/`sites-enabled` y reinicia Nginx: unos segundos de corte. Los certificados y su renovación no cambian (certbot usa el webroot `proxy_acme_root` y recarga Nginx con `systemctl`).

## Probar sin tocar nada

```bash
ansible-playbook site.yml --check --diff
```

Muestra qué cambiaría. Los pasos que dependen de los anteriores (build, arranque) no se simulan.

## Lint

`make lint-ansible` (incluido en `make lint` y en el job `ansible` del CI) pasa [ansible-lint](https://ansible.readthedocs.io/projects/lint/) sobre el playbook: sintaxis, módulos correctos, tareas idempotentes y buenas prácticas. Es análisis estático: no se conecta a ningún servidor.
