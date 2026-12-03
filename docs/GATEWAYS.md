# Gateways de las maquetas

Las maquetas que no están en la red de IsardVDI se conectan a través de un
**gateway**: la puerta entre la maqueta y la aplicación, instalada junto a la
maqueta. Hoy es un equipo MikroTik (hEX S 2025, RouterOS 7). El gateway une la
LAN de la maqueta con IsardVDI mediante una **Remote VPN** (WireGuard), y las
máquinas de las reservas llegan por ella a la maqueta.

Este documento recoge el diseño, las decisiones tomadas y su porqué, y cómo
se trabaja con los gateways. Se actualiza junto con el código.

## Estado

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Pruebas de laboratorio | Hechas con gateways virtuales (CHR) e IsardVDI 17.81; faltan las del hEX físico (ver [Pendiente de probar](#pendiente-de-probar)) |
| 1 | Inventario de gateways, alta con código, heartbeats, asignación (centro → maqueta) y estado visible | **Implementada** |
| 2 | Remote VPN de cada gateway (paso manual del admin de IsardVDI), subred publicada y grupo de IsardVDI por gateway | **Implementada** |
| 3 | Configuración completa del gateway desde ReMaKET (túnel, NAT 1:1, cortafuegos), con vuelta atrás | **Implementada** (probada con CHR e IsardVDI real) |
| 4 | El profesorado define la red local de su maqueta (subred, IP del gateway, DHCP, equipos) | **Implementada** (probada con CHR e IsardVDI real) |
| 5 | Estado de los equipos de la maqueta | **Implementado** |
| 6 | Avisos por correo, acciones remotas (reinicio, logs), copias de la configuración | Pendiente |

## Arquitectura

```
                         ┌──────────────── ReMaKET ────────────────┐
  Profesorado / admin ──▶│ web ─▶ api ─────────────── PostgreSQL   │
                         │         ▲  /api/gateways/*  (HTTPS)     │
                         └─────────┼───────────────────────────────┘
                                   │ el gateway llama (sondeo)
  ┌─ Centro ─────────────┐         │                   ┌── IsardVDI ──┐
  │ PLC ─┐               │         │                   │ Remote VPN   │
  │ Cám. ┼─ hEX S ether1 ┼─────────┘                   │ por maqueta  │
  │      │  (NAT 1:1)    ┼══════ WireGuard (datos) ═══▶│ ◀── VM alumno│
  └──────┴───────────────┘                             └──────────────┘
```

- **El gateway llama a ReMaKET; nunca al revés.** Cada minuto envía su estado
  (`POST /api/gateways/heartbeat`) y en fases siguientes recibirá en la
  respuesta lo que tiene que cambiar. No hay túnel de gestión, ni servidor
  WireGuard en ReMaKET, ni servicios del gateway expuestos: menos piezas y
  ningún puerto nuevo que defender. Si algún día hace falta acceso interactivo,
  se añadirá un túnel de gestión aparte.
- **La API atiende a los gateways.** No hay `mikrotik-worker`: ReMaKET no guarda
  credenciales para entrar en los gateways ni habla con ellos por iniciativa
  propia. Solo `isard-worker` habla con IsardVDI, como hasta ahora.
- **Dos subredes por maqueta (fases 2-4).** La *local* la elige el profesor (la
  de sus equipos, que a menudo tienen IP fija); la *publicada* la asigna
  ReMaKET y no se repite. El gateway traduce una en otra (`netmap`, NAT 1:1).
  IsardVDI solo conoce la publicada, que no cambia nunca, así que el profesor
  puede cambiar la local sin tocar IsardVDI.

## Decisiones

**La administración asigna el gateway a un centro; el centro, a una maqueta.**
El gateway puede prepararse en el laboratorio sin que la maqueta exista todavía
y pasar después de una maqueta a otra dentro del mismo centro. El profesorado
lo asigna desde *Gateways* (la lista del centro) o desde la ficha de la maqueta,
que solo ofrece los gateways libres del centro. Reglas: una maqueta tiene como
mucho un gateway y del mismo centro; no se pone, ni se quita ni se cambia el
gateway de una maqueta con una reserva en curso (desde que se crea su máquina hasta que se
elimina); si se cambia el gateway de centro, queda sin maqueta; si se borra el
centro o la maqueta, queda libre.

**Remote VPN creadas a mano por un admin de IsardVDI, una por gateway (fase 2).**
En IsardVDI solo un administrador de la plataforma puede ver y crear Remote VPN;
el Manager de la categoría de ReMaKET no. Dar permisos de admin al worker le
daría control sobre todas las categorías de IsardVDI de producción, así que se
descarta. La VPN es del gateway (sus claves viven en el equipo) y su subred
publicada no cambia, así que se crea **una vez por gateway**: ReMaKET mostrará
los datos exactos y el admin subirá el `.conf` resultante. Si IsardVDI permite
algún día a los Managers gestionar las Remote VPN de su categoría, lo hará el
worker.

**Grupo de IsardVDI por gateway (fase 2).** El permiso de una Remote VPN
(`allowed`) solo lo puede editar un admin de IsardVDI, pero el gateway cambia
de maqueta sin intervención de nadie. Por eso el `isard-worker` crea un grupo
por gateway, el admin de IsardVDI comparte la VPN con ese grupo una sola vez, y
al asignar el gateway a una maqueta el worker añade el usuario de IsardVDI de la
maqueta a ese grupo como **grupo secundario** (y lo quita al liberarlo).
Comprobado en IsardVDI 17.81.10: el permiso de la VPN cuenta los grupos
secundarios del propietario de la máquina, y un Manager puede añadirlos y
quitarlos (`PUT /api/v4/admin/item/user/secondary-groups/{add,delete}`) en su
categoría. IsardVDI evalúa el permiso al arrancar cada máquina; como cada
reserva tiene su máquina y no se reasigna un gateway con una reserva en curso,
basta. Por eso el worker no crea la máquina de una reserva mientras el grupo
del gateway de su maqueta no esté al día en IsardVDI (por ejemplo, si falló esa
llamada): lo reintenta en las vueltas siguientes. Si al empezar la franja sigue
sin estarlo, la crea igualmente (mejor una máquina sin acceso a la maqueta que
ninguna) y lo deja en el log.

**Contraseña del usuario `admin` de cada gateway custodiada en ReMaKET,**
cifrada y visible solo para la administración, para poder entrar en el gateway
en el centro si hace falta (ver [Contraseña de admin](#contraseña-de-admin)).

## Alta de un gateway

Sin endpoints anónimos: el gateway demuestra quién es con un secreto que se
establece en el laboratorio.

1. La administración crea el gateway en ReMaKET (*Administración → Gateways*) y
   obtiene una orden con un **código de un solo uso** que caduca en
   `GATEWAY_ENROLLMENT_HOURS` (72 h por defecto). Solo se muestra una vez.
2. En el laboratorio se conecta `ether1` del gateway a una red con Internet, se
   abre su terminal (WinBox o WebFig → *New Terminal*) y se pega la orden:

   ```
   /tool fetch check-certificate=yes url="https://remaket.example/api/gateways/enroll/<código>" dst-path=remaket.rsc; /import remaket.rsc; /file remove remaket.rsc
   ```

3. El gateway descarga el script de alta, que comprueba RouterOS 7 y el
   `device-mode` (`scheduler` y `fetch` permitidos), instala el agente
   (`/system script` `remaket-heartbeat`) con un **secreto propio** y un
   `scheduler` que lo ejecuta cada minuto y al arrancar, y envía el primer
   estado. El código deja de valer en ese momento.
4. El gateway aparece *En línea* en la lista. Se le asigna su centro (al crearlo
   o después) y se lleva al centro: allí solo hay que conectar `ether1`. El
   profesorado del centro lo asigna a su maqueta.

Repetir el alta (gateway reseteado, agente nuevo): *Nuevo código de alta* en la
lista y volver a pegar la orden. El secreto anterior sigue valiendo hasta que se
usa el código nuevo. Borrar el gateway en ReMaKET invalida su secreto.

**Seguridad.** Código y secreto son aleatorios de 256 bits y de ambos solo se
guarda el SHA-256. La orden de alta y el agente validan el
certificado de ReMaKET (`check-certificate=yes`, porque RouterOS no lo hace por
defecto; con su almacén de CA integrado, Let's Encrypt funciona sin configurar
nada). Para eso el gateway tiene que estar en hora: la configuración activa
NTP. Con una URL `http://` (solo el laboratorio) no hay nada que validar. El
secreto viaja en la cabecera `Authorization`. El secreto queda en el script del
gateway, legible para quien sea admin del gateway: por eso la contraseña de
`admin` la custodia ReMaKET y el acceso de gestión desde el túnel de IsardVDI está
cerrado en el cortafuegos del gateway, porque las VM con permiso
sobre la Remote VPN llegan también a la IP del gateway.

## Conexión con IsardVDI (Remote VPN)

Cada gateway recibe al crearse una **subred publicada** única de
`GATEWAY_PUBLISHED_POOL` (`10.3.0.0/16` por defecto, en bloques de
`GATEWAY_PUBLISHED_PREFIX`, /24): es la red que IsardVDI enruta hacia el gateway
y no cambia nunca. El `isard-worker` crea en la categoría de ReMaKET un grupo
`Gateway <nombre>` por gateway y mantiene en él, como grupo secundario, al
usuario de IsardVDI de la maqueta asignada (y a nadie más).

En *Administración → Gateways*, el botón de la nube abre la ficha *Conexión con
IsardVDI* con los pasos para un admin de IsardVDI, una sola vez por gateway:

1. En IsardVDI, *Remote VPN → Add VPN client*: **Name** `remaket-<nombre>` y
   **Optional extra Routed Hosts/Networks** la subred publicada.
2. Editar los permisos de la VPN y compartirla **solo** con el grupo
   `Gateway <nombre>`. (Si la ficha avisa de que el grupo aún no existe, el
   worker lo crea en la siguiente vuelta.)
3. Descargar el `.conf` de la VPN y subirlo (o pegarlo) en la ficha.

ReMaKET valida el `.conf` (IP /32, claves WireGuard, endpoint, AllowedIPs),
rechaza uno que ya sea de otro gateway y lo guarda **cifrado** con
`GATEWAY_SECRETS_KEY` (Fernet), porque contiene la clave privada WireGuard del
gateway. Ni la API ni la web vuelven a mostrarla. La lista indica *VPN
configurada* o *VPN pendiente*, y la ficha si los permisos de IsardVDI están al
día. Si se borra la Remote VPN en IsardVDI, se quita el `.conf` en la ficha; si
se borra el gateway en ReMaKET, el worker borra su grupo, pero la Remote VPN hay
que borrarla a mano en IsardVDI.

La configuración WireGuard llega al gateway con el resto de su configuración
(ver la sección siguiente).

## Configuración del gateway

ReMaKET genera la configuración completa de cada gateway
(`app/integrations/routeros/config.py`) y el gateway la aplica sola:

- **Contenido.** El agente actualizado (el gateway se actualiza solo), la
  contraseña de `admin` custodiada, la LAN de la maqueta (ver [Red local de la
  maqueta](#red-local-de-la-maqueta)) en la interfaz `lan_interface` del
  gateway (`bridge` por defecto) y, con la Remote VPN subida:
  - el túnel WireGuard `remaket-isard` hacia IsardVDI y las rutas a las redes
    de sus máquinas (las `AllowedIPs` del `.conf`);
  - el **NAT 1:1** (`netmap`) de la subred publicada a la local, y un
    `masquerade` hacia la LAN para el tráfico que llega de IsardVDI: los
    equipos de la maqueta ven al gateway como origen, así que responden aunque
    no tengan puerta de enlace o tengan otra;
  - el **cortafuegos**, al principio de las cadenas (por delante de las reglas
    de fábrica): desde IsardVDI solo se llega a la maqueta, y solo a lo
    traducido por el NAT; la gestión del gateway (web, SSH, WinBox…) queda
    cerrada desde el túnel, salvo el ping; nada sale hacia IsardVDI salvo las
    respuestas.
- **Idempotente.** Todo lo que añade lleva el comentario `remaket` y se
  sustituye entero en cada aplicación. Nunca toca `ether1` ni su cliente DHCP
  (la conexión del gateway con ReMaKET). Comprueba antes de tocar nada que la
  interfaz LAN existe.
- **Versión.** Un resumen (SHA-256) del script. El heartbeat devuelve la
  versión deseada; el agente informa de la aplicada.
- **Aplicación segura** (el agente, `agent.rsc`): si la versión deseada no es
  la aplicada, el agente descarga el script (`GET /gateways/config`, con su
  secreto), lo importa y confirma (`POST /gateways/config/applied`), lo que a
  la vez prueba que sigue hablando con ReMaKET. Si el import falla o tras él no
  llega a ReMaKET, reimporta la última versión buena (`remaket-good.rsc`) y
  cuenta el fallo en el siguiente heartbeat. Si no hay ninguna buena (falla la
  primera), deshace lo que añadió (todo lo que lleva el comentario `remaket`) y
  reactiva lo que había desactivado (IP y servidores DHCP de la LAN): el
  gateway queda con su LAN de fábrica, aunque con la contraseña custodiada y
  los servicios que no se usan apagados. No reintenta una versión fallida:
  espera a que cambie la configuración. Si se corta a mitad (p. ej. sin luz),
  al volver detecta la marca `remaket-pending` y vuelve a la buena. Los
  ficheros van en `flash/` si el equipo la tiene (el hEX): lo que queda fuera
  está en RAM y se perdería al reiniciar.
- **Estado en ReMaKET.** *Configuración aplicada*, *pendiente*, *error al
  aplicar* (con el motivo) o *no disponible* (p. ej. falta
  `GATEWAY_SECRETS_KEY`). Si el gateway informa de que no tiene ninguna
  configuración aplicada (por ejemplo, tras repetir el alta), ReMaKET olvida la
  que recordaba: así un fallo al volver a aplicarla no queda oculto.

### Red local de la maqueta

La red local es de la **maqueta** (sus equipos tienen IP fija), no del
gateway: si un gateway cambia de maqueta, aplica la red de la nueva, y un
gateway sin maqueta aplica la de fábrica de MikroTik (`192.168.88.0/24`,
gateway en `.1`, DHCP `.100-.199`). El profesorado la define en la ficha de la
maqueta (también antes de tener gateway):

- **Subred local** y **IP del gateway** en ella (libre, que no use ningún
  equipo).
- **DHCP** sí/no y su rango (sin DHCP el rango se conserva, no se aplica).
- **Equipos con IP fija** (nombre e IP). Son información para las personas: la
  ficha muestra cómo se ve cada uno desde las máquinas de IsardVDI (la misma
  posición en la subred publicada) y el alumnado los ve en su reserva.

Validaciones: subred privada (RFC 1918) y del mismo tamaño que la publicada
(`GATEWAY_PUBLISHED_PREFIX`, /24); sin solaparse con las redes de IsardVDI
(`GATEWAY_ISARD_NETWORK`, `10.0.0.0/14` por defecto, ni con la IP del gateway
en la Remote VPN) ni con la red del centro en la que está el gateway (la IP de
`ether1` que informa); IP del gateway y de los equipos dentro de la subred, sin
ser la de red ni la de difusión y sin repetirse; IP del gateway y equipos fuera
del rango DHCP. Si la maqueta tiene gateway, lo que este aplica (subred, IP,
DHCP) no se cambia durante una reserva en curso; los equipos, sí.

En el gateway, la configuración gestiona entera la LAN: deja en la interfaz
solo la IP del gateway (desactiva, sin borrarla, la de fábrica si la subred es
otra), desactiva (sin borrarlos) los demás servidores DHCP de esa interfaz,
como el de fábrica, y crea el suyo (`remaket-dhcp`, pool `remaket-lan`) si el
DHCP está activo. RouterOS no admite dos redes DHCP para la misma subred: si ya
hay una (la de fábrica es `192.168.88.0/24`), la usa con la IP del gateway como
puerta de enlace. El
NAT 1:1 apunta a la subred local nueva, así que las máquinas de IsardVDI siguen
usando las mismas direcciones publicadas.

### Estado de los equipos de la maqueta

La respuesta a cada heartbeat lleva las IP locales de los equipos declarados en
la maqueta del gateway; el agente las guarda (`remaket-devices`) y en el
heartbeat siguiente les hace un ping (uno por equipo) e informa de si
responden. Va en la respuesta y no en la configuración para que añadir o
quitar un equipo no obligue a reaplicarla (lo que cortaría el túnel un instante
durante una reserva).

ReMaKET guarda por equipo si respondió y cuándo. Si el gateway no está en línea
o el dato tiene más de tres intervalos, el estado es *sin datos*. Se ve en la
ficha de la maqueta (junto a cada equipo), en *Mis maquetas* y en *Gateways*
del centro (*2 de 3 equipos responden*) y en la reserva del alumnado, junto a
la dirección de cada equipo. Un equipo que no responde al ping puede estar
bien si tiene el ICMP bloqueado: es una ayuda, no un diagnóstico.

### Contraseña de admin

Al dar de alta el gateway, ReMaKET genera una contraseña aleatoria (24
caracteres alfanuméricos), la guarda cifrada con `GATEWAY_SECRETS_KEY` y su
configuración la fija en el usuario `admin`. A partir de ahí nadie del centro
la conoce (nadie puede cambiar la configuración a mano), pero la administración
puede consultarla en *Gateways → Acceso de administración* para entrar in situ
(WinBox o WebFig). Cada consulta queda registrada: la ficha muestra la última
(quién y cuándo) y la API la anota en su log. *Generar una nueva* la rota: la
configuración cambia y el gateway la aplica en su siguiente heartbeat (hasta
entonces sigue con la anterior; la ficha lo avisa). Si alguien renombró el
usuario `admin`, la configuración no lo toca. Si un gateway se dio de alta
sin `GATEWAY_SECRETS_KEY` configurada, recibe su contraseña en el siguiente
heartbeat después de configurarla.

**Rotación sin perder el acceso.** Al rotarla, la anterior se conserva (también
cifrada) y la ficha muestra las dos hasta que el gateway informa en un heartbeat
de que tiene la configuración con la nueva. Si está sin conexión, o la
configuración falla y vuelve atrás, la que funciona es la anterior. Mientras
tanto no se puede rotar otra vez.

**Actualización del agente.** El secreto se guarda aparte (`remaket-secret`)
para que la configuración pueda reinstalar el agente: un agente nuevo llega a
los gateways con su siguiente configuración, sin repetir el alta. Si algún día
un gateway no pudiera actualizarse así, la lista lo marca como *Agente antiguo*
(su versión, `AGENT_VERSION`, es anterior a la actual) y basta con repetir el
alta (*Nuevo código de alta*).

### Comprobado en el laboratorio

Con `scripts/chr-dev.sh` (gateway CHR con un "PLC" CHR en su LAN, en
`192.168.88.10` y sin puerta de enlace) y una Remote VPN real de un IsardVDI
17.81.10 de pruebas, compartida con nadie:

1. El gateway aplica la configuración nada más darse de alta y, al subir el
   `.conf`, la nueva con el túnel: handshake con IsardVDI y estado *UP*.
2. Desde el servidor VPN de IsardVDI, con origen en la red de escritorios
   (`10.2.0.1`): ping y HTTP al "PLC" por su IP publicada (`10.3.5.10`).
3. La gestión del gateway (80, 22, 8291) está cerrada desde IsardVDI tanto por
   su IP del túnel como por la publicada de su LAN; solo responde al ping.
4. Una versión que falla (interfaz LAN inexistente) se rechaza, el gateway
   vuelve a la anterior sin perder el túnel, ReMaKET muestra el error y no se
   reintenta en cada heartbeat.
5. Con una aplicación interrumpida a medias, el agente vuelve a la buena y
   recupera el túnel.
6. La contraseña custodiada se aplica (`admin` sin contraseña deja de entrar;
   con la custodiada, sí) y, al rotarla, la anterior deja de valer.
7. Con la red que define el profesor (`192.168.0.0/24`, gateway en `.254`,
   DHCP `.100-.150`) y un DHCP de fábrica simulado: el gateway cambia su IP de
   LAN, desactiva el DHCP de fábrica, reparte IP del nuevo rango y, desde
   IsardVDI, `10.3.5.10` llega al equipo en `192.168.0.10` (ping y HTTP).
8. Actualización del agente: un gateway recibe un agente nuevo con su
   configuración y se actualiza solo, sin repetir el alta. Estado de los
   equipos: el "PLC" aparece como *responde* y, al apagarlo, como *no
   responde*.

### Comprobado con máquinas reales de IsardVDI

En un IsardVDI 17.81.10 de pruebas, con dos usuarios de IsardVDI que hacían
de **usuarios de maqueta** (el alumnado no tiene cuenta en IsardVDI: las VM de
las reservas son del usuario de la maqueta, y sobre él se evalúa el permiso de
la Remote VPN). La maqueta A tenía el gateway asignado: su usuario tenía el
grupo del gateway como **secundario**, como hace el `isard-worker`. La maqueta
B no. Un deployment de la plantilla genérica (Alpine, interfaces `default` y
`wireguard`, sin cambios) creó una VM para cada uno, como los que crea ReMaKET
por reserva. Comandos ejecutados dentro de las VM con el agente de invitado de
QEMU:

1. **Ruta sin tocar la plantilla:** las dos VM reciben por DHCP
   `10.0.0.0/14 via 10.2.0.1` en la interfaz `wireguard`, que cubre la subred
   publicada (`10.3.5.0/24`).
2. **Permiso por grupo secundario:** la VM de la maqueta A llega a su equipo
   por `10.3.5.10` (ping y HTTP); la de la maqueta B, no (IsardVDI la bloquea).
3. **Reasignación** (como mover el gateway a la maqueta B): al añadir el
   usuario de B al grupo y reiniciar su VM, también llega.
   IsardVDI aplica el permiso al arrancar la máquina, de ahí que ReMaKET no
   reasigne un gateway con una reserva en curso.
4. **Gestión cerrada desde la VM:** web, SSH y WinBox del gateway cerradas por
   su IP del túnel y por la publicada de su LAN; solo responde al ping.

## Estado que se muestra

El agente envía número de serie, modelo, versión de RouterOS, versión del
agente, tiempo encendido, CPU, memoria libre, IP en `ether1` y, por cada peer
WireGuard, los segundos desde su último handshake.

- **Conexión**: *Pendiente de alta*, *En línea* o *Sin conexión* (tres
  heartbeats sin llegar, `GATEWAY_HEARTBEAT_SECONDS` × 3).
- **Túnel con IsardVDI** (solo si está en línea): *conectado* si el handshake
  más reciente tiene menos de 3 minutos (WireGuard lo renueva cada 2), *caído*
  si no, o *sin túnel* si el gateway no tiene peers WireGuard.

La administración ve todos los datos. El profesorado del centro ve solo la
conexión, el túnel y la maqueta asignada: en *Gateways* (todos los del centro,
con un punto verde, rojo o gris según la conexión y una marca verde si están
asignados), en *Mis maquetas* y en la ficha de cada maqueta.

## IsardVDI: cómo funciona una Remote VPN

Comprobado en IsardVDI 17.81.10 (código y API):

- Es un peer WireGuard del servidor de usuarios con una **IP /32** del pool
  `WG_USERS_NET` que asigna IsardVDI, más las redes del campo *Optional extra
  Routed Hosts/Networks* (`nets` en la API), que el servidor enruta hacia ese
  peer. Alta: `POST /api/v4/admin/item/table/add/remotevpn`; `.conf`:
  `GET /api/v4/admin/item/remote_vpn/{id}/config`. Solo admin.
- **Las redes no se pueden cambiar después**: el `update` responde 204 pero no
  cambia rutas ni AllowedIPs. Hay que borrar y crear otra (claves nuevas).
- El cortafuegos de IsardVDI solo deja pasar a las VM cuyo propietario está en
  el `allowed` de la VPN (rol, categoría, grupo principal o **secundario**, o
  usuario): compartirla con un grupo propio aísla cada maqueta. Esas VM llegan
  también a la /32 del gateway.
- Las VM reciben por DHCP (opción 121) **solo la ruta a `WG_MAIN_NET`**
  (`10.0.0.0/14` por defecto: usuarios `10.0/16`, hipervisores `10.1.0/24`, VM
  `10.2/16`). Si las subredes publicadas salen de **`10.3.0.0/16`**, libre
  dentro de esa red, las VM llegan a las maquetas sin tocar las plantillas.
  Hay que confirmarlo con una VM real y con los valores `WG_*` de producción.

## Desarrollo con un gateway virtual (CHR)

MikroTik CHR es RouterOS 7 para máquinas virtuales: mismo scripting,
`scheduler`, `fetch`, WireGuard, cortafuegos y `netmap` que el hEX, con licencia
gratuita (1 Mbit/s por interfaz, suficiente para pruebas). No reproduce el
hardware, la configuración de fábrica del hEX ni Netinstall; sí tiene
`device-mode` (en modo `advanced`). En CHR, el número de serie es el
`system-id` de la licencia.

```bash
scripts/chr-dev.sh            # descarga CHR (estable) y arranca el gateway en QEMU/KVM
scripts/chr-dev.sh lan        # la configuración de fábrica de un hEX: bridge con ether2, 192.168.88.1/24, DHCP…
scripts/chr-dev.sh plc        # un equipo de la maqueta en esa LAN (192.168.88.10)
# en .env: GATEWAY_API_URL=http://10.0.2.2:${WEB_BIND_PORT}/api  y  make up
# crea el gateway en ReMaKET y ejecuta su orden de alta en el CHR:
scripts/chr-dev.sh exec '<orden de alta>'
scripts/chr-dev.sh log        # log del gateway
scripts/chr-dev.sh stop
```

Dentro de QEMU, `10.0.2.2` es el propio equipo; la LAN es un enlace directo
entre las dos VM (sin permisos de root). Las API REST quedan en
`http://127.0.0.1:8780/rest` (gateway) y `:8781` (equipo), usuario `admin` sin
contraseña: son VM locales desechables. Cuando el gateway aplica su
configuración, su contraseña de `admin` pasa a ser la custodiada: se consulta
en ReMaKET y se pasa a los comandos en `CHR_PASSWORD`. Para probar contra un IsardVDI real
dentro de la misma red, se puede cambiar el `Endpoint` del `.conf` por la IP
local del servidor.

## Pendiente de probar

- **hEX S 2025 físico**: `device-mode` y versión de RouterOS de fábrica,
  número de serie y modelo que informa, y la orden de alta en WebFig.
- **NAT 1:1** con equipos reales (TIA Portal contra un PLC, RTSP de cámara).
- **Plantillas Windows**: la ruta llega por la opción 121 de DHCP, que Windows
  admite; confirmarlo con la plantilla real de una maqueta.

- **CHR en el CI**: si los runners de GitHub tienen KVM (sin él funciona, pero
  más lento).
