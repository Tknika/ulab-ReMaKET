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
| 0 | Pruebas de laboratorio | Hechas con gateway virtual (CHR) e IsardVDI 17.81; faltan las del hEX físico (ver [Pendiente de probar](#pendiente-de-probar)) |
| 1 | Inventario de gateways, alta con código, heartbeats, asignación (centro → maqueta) y estado visible | **Implementada** |
| 2 | Remote VPN de cada gateway (paso manual del admin de IsardVDI), subred publicada y grupo de IsardVDI por gateway | **Implementada** |
| 3 | Configuración completa del gateway desde ReMaKET (túnel, NAT 1:1, cortafuegos), con vuelta atrás | Pendiente |
| 4 | El profesorado define la red local de su maqueta (subred, IP del gateway, DHCP, equipos) | Pendiente |
| 5 | Logs, reinicio remoto, avisos por correo, copias de la configuración | Pendiente |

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

**Contraseña del usuario `admin` de cada gateway custodiada en ReMaKET (fase 3),**
cifrada y visible solo para la administración, para poder entrar en el gateway
en el centro si hace falta.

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
`admin` se custodia (fase 3) y el acceso de gestión desde el túnel de IsardVDI
se cerrará en el cortafuegos del gateway (fase 3), porque las VM con permiso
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

La configuración WireGuard llega al gateway en la fase 3, junto con el resto de
su configuración (túnel, NAT 1:1 y cortafuegos).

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
scripts/chr-dev.sh            # descarga CHR (estable) y lo arranca en QEMU/KVM
# en .env: GATEWAY_API_URL=http://10.0.2.2:${WEB_BIND_PORT}/api  y  make up
# crea el gateway en ReMaKET y ejecuta su orden de alta en el CHR:
scripts/chr-dev.sh exec '<orden de alta>'
scripts/chr-dev.sh stop
```

Dentro de QEMU, `10.0.2.2` es el propio equipo. La API REST del CHR queda en
`http://127.0.0.1:8780/rest` (usuario `admin` sin contraseña; es una VM local
desechable).

## Pendiente de probar

- **hEX S 2025 físico**: `device-mode` y versión de RouterOS de fábrica,
  número de serie y modelo que informa, y la orden de alta en WebFig.
- **NAT 1:1** con equipos reales (TIA Portal contra un PLC, RTSP de cámara).
- **Ruta de las VM** hacia la subred publicada (`10.3.0.0/16`) en una VM real
  de IsardVDI, y el paso 2 de la ficha (compartir la Remote VPN con el grupo)
  en la interfaz de IsardVDI, de punta a punta con un gateway real (fase 3).
- **CHR en el CI**: si los runners de GitHub tienen KVM (sin él funciona, pero
  más lento).
