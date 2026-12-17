# Gateways de las maquetas

Las maquetas que no están en la red de IsardVDI se conectan a través de un
**gateway**: la puerta entre la maqueta y la aplicación, instalada junto a la
maqueta. Hoy es un equipo MikroTik (hEX S 2025, RouterOS 7). El gateway une la
LAN de la maqueta con IsardVDI mediante una **Remote VPN** (WireGuard), y las
máquinas de las reservas llegan por ella a la maqueta.

Este documento recoge el diseño, las decisiones tomadas y su porqué, y cómo
se trabaja con los gateways. Se actualiza junto con el código. Para el día a
día hay dos guías sin detalles técnicos: la de
[aprovisionamiento](GUIA-GATEWAYS-APROVISIONAMIENTO.md), para la administración que
prepara y atiende los gateways, y la del
[profesorado](GUIA-GATEWAYS-PROFESORADO.md), para quien los conecta y los
asigna en el centro.

## Estado

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Pruebas previas | Hechas con gateways virtuales (CHR), un hEX físico e IsardVDI 17.81 (ver [Pendiente de probar](#pendiente-de-probar)) |
| 1 | Inventario de gateways, alta con código, heartbeats, asignación (centro → maqueta) y estado visible | **Implementada** |
| 2 | Remote VPN de cada gateway (paso manual del admin de IsardVDI), subred publicada y grupo de IsardVDI por gateway | **Implementada** |
| 3 | Configuración completa del gateway desde ReMaKET (túnel, NAT 1:1, cortafuegos), con vuelta atrás | **Implementada** (probada con CHR e IsardVDI real) |
| 4 | El profesorado define la red local de su maqueta (subred, IP del gateway, DHCP, equipos) | **Implementada** (probada con CHR e IsardVDI real) |
| 5 | Estado de los equipos de la maqueta | **Implementado** |
| 6 | Avisos por correo | **Implementado** |
| 7 | Acciones remotas: reiniciar, reintentar la configuración y pedir el registro | **Implementadas** (probadas con CHR) |
| 8 | Copias de la configuración y detección de cambios manuales | **Implementadas** (probadas con CHR) |
| 9 | Endurecimiento: servicios y cortafuegos del gateway, límites de peticiones en nginx | **Implementado** (probado con CHR) |
| 10 | Test de punta a punta con MikroTik virtuales (CHR), también en el CI | **Implementado** |
| 11 | Guías para personas: aprovisionamiento y profesorado | **Hechas** |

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

- **El gateway llama a ReMaKET; nunca al revés.** Cada minuto (o el intervalo
  que se le haya elegido, ver *Estado que se muestra*) envía su estado
  (`POST /api/gateways/heartbeat`) y recibe en la respuesta lo que tiene que
  cambiar: la versión de la configuración, los equipos a los que hacer ping y
  las acciones que pida la administración. No hay túnel de gestión, ni servidor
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
El gateway puede prepararse sin que la maqueta exista todavía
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

**El gateway solo se administra desde la LAN de la maqueta,** como con la
configuración de fábrica de MikroTik: desde la red del centro solo entran las
respuestas a lo que abre el propio gateway y el ping. Para administrarlo in
situ (WinBox, SSH o WebFig, con la contraseña custodiada) hay que conectarse a
la LAN de la maqueta. `GATEWAY_MANAGEMENT_NETWORKS` permite abrirlo a redes
concretas de los centros (ver [Endurecimiento](#endurecimiento)).

**Contraseña del usuario `admin` de cada gateway custodiada en ReMaKET,**
cifrada y visible solo para la administración, para poder entrar en el gateway
en el centro si hace falta (ver [Contraseña de admin](#contraseña-de-admin)).

## Alta de un gateway

Sin endpoints anónimos: el gateway demuestra quién es con un secreto que se
establece durante el aprovisionamiento.

1. La administración crea el gateway en ReMaKET (*Administración → Gateways*) y
   obtiene una orden con un **código de un solo uso** que caduca en
   `GATEWAY_ENROLLMENT_HOURS` (72 h por defecto). Solo se muestra una vez.
2. Durante el aprovisionamiento se conecta `ether1` del gateway a una red con Internet, se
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
NTP. Con una URL `http://` (solo en desarrollo) no hay nada que validar. El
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

En *Administración → Gateways*, *Conectar* (o *Conexión con IsardVDI* en el
menú `⋯` de la fila) abre su ficha, con los pasos para un admin de IsardVDI, una
sola vez por gateway:

1. En IsardVDI, *Remote VPN → Add VPN client*: **Name** `remaket-<nombre>` y
   **Optional extra Routed Hosts/Networks** la subred publicada.
2. Editar los permisos de la VPN y compartirla **solo** con el grupo
   `Gateway <nombre>`. (Si la ficha avisa de que el grupo aún no existe, el
   worker lo crea en la siguiente vuelta.)
3. Descargar el `.conf` de la VPN y subirlo (o pegarlo) en la ficha.

ReMaKET valida el `.conf` (IP /32, claves WireGuard, endpoint, AllowedIPs),
rechaza uno que ya sea de otro gateway y lo guarda **cifrado** con
`GATEWAY_SECRETS_KEY` (Fernet), porque contiene la clave privada WireGuard del
gateway. Ni la API ni la web vuelven a mostrarla. Hasta que se sube, la lista
indica *Falta conectar con IsardVDI*, y la ficha si los permisos de IsardVDI
están al día. Si se borra la Remote VPN en IsardVDI, se quita el `.conf` en la ficha; si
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

### Avisos por correo

El `gateway-monitor-worker` revisa los gateways cada
`GATEWAY_MONITOR_INTERVAL_SECONDS` (60 s) y avisa por correo; cada incidencia
una vez y, al resolverse, con un aviso de recuperación (el estado se guarda en
el gateway, `alert_*`):

- **Sin conexión** (tres heartbeats sin llegar) y **túnel con IsardVDI
  caído**: siempre, porque los gateways están siempre encendidos y cualquier
  caída es una incidencia. Al profesorado del centro del gateway, en lenguaje
  sencillo y con qué comprobar, y a la administración, con el detalle técnico.
  El túnel tiene 5 minutos de margen tras aplicar una configuración y no se
  vigila mientras el gateway no da señal.
- **Fallo al aplicar una configuración**: siempre, solo a la administración,
  una vez por versión fallida.
- **Cambio manual de la configuración** (ver [Copias de la
  configuración](#copias-de-la-configuración)): solo a la administración, una
  vez por cambio, con las secciones que cambiaron.

No carga más credenciales que las de la base de datos y el SMTP, y solo
trabaja uno a la vez (bloqueo de PostgreSQL), para no repetir avisos.

### Acciones remotas

La administración puede pedir, en *Gateways → Acciones remotas*:

- **Reiniciar el gateway** (con confirmación).
- **Reintentar la configuración**, solo si la última falló. El gateway olvida
  que esa versión falló y la vuelve a aplicar, con la misma vuelta atrás.
  Sirve para fallos pasajeros, como perder la conexión con ReMaKET justo al
  aplicarla.
- **Pedir el registro**: el gateway envía sus últimas 100 líneas
  (`POST /gateways/log`, cada una cortada a 300 caracteres) y la ficha las
  muestra.

ReMaKET nunca entra en el gateway, ni siquiera para esto. La acción queda a la
espera en la base de datos (`pending_action`, con quién la pidió y cuándo) y
viaja en la respuesta del siguiente heartbeat (`"action"`), que la entrega una
sola vez y la anota como la última entregada. Si esa respuesta se pierde, la
acción no se ejecuta y no se repite sola: la ficha muestra que no ha surtido
efecto y se vuelve a pedir. Una acción nueva sustituye a la pendiente, y la
pendiente se puede anular.

Para reiniciar, el script del agente tiene la política `reboot`, que le dan el
alta y la configuración.

**El registro y los secretos.** RouterOS anota el código de los scripts al
crearlos o cambiarlos, así que el secreto del gateway queda en su registro
desde el alta. En cambio, la contraseña de `admin` y la clave privada de
WireGuard no aparecen. El agente no envía ninguna línea que contenga el
secreto, y la API tacha el secreto por si acaso antes de guardar el registro.
Solo la administración puede verlo.

### Copias de la configuración

ReMaKET pide al gateway su `/export` con la acción `backup`, que viaja en la
respuesta del heartbeat igual que las demás acciones. La pide:

- cada `GATEWAY_BACKUP_MINUTES` (60);
- en cuanto el gateway aplica una configuración nueva;
- cuando la administración pulsa *Hacer una copia ahora*.

Si la copia no llega, la vuelve a pedir a los 10 minutos. El gateway la envía
a `POST /gateways/backup`.

- **Qué se guarda:** `/export` no incluye contraseñas ni claves privadas,
  porque RouterOS las oculta. Sí incluye el código de los scripts, así que la
  API quita los scripts y tareas programadas de ReMaKET (`remaket-*`): son del
  agente, y uno guarda el secreto del gateway. Por si acaso, también tacha el
  secreto.
- **Cuándo:** solo se guarda una copia nueva si la configuración ha cambiado.
  Se compara sin la cabecera, que lleva la fecha. Se conservan las últimas
  `GATEWAY_BACKUP_KEEP` (30) por gateway.
- **Dónde:** en PostgreSQL, no en Garage. El bucket se sirve sin
  autenticación en `/api/uploads/…`, y una copia ocupa pocos KB.
- **Cambio manual:** la configuración cambió desde la copia anterior sin que
  ReMaKET aplicara una configuración en medio y con la misma versión de
  RouterOS (una actualización cambia el formato del export). Es decir, alguien
  entró en el gateway y lo tocó a mano. La copia queda marcada con las
  secciones que cambiaron, la lista de gateways muestra *Cambio manual sin revisar* y
  `gateway-monitor-worker` avisa por correo a la administración. La marca
  desaparece cuando alguien la da por revisada.
  - El agente también envía su `/export` justo antes y justo después de
    aplicar una configuración nueva. Así, un cambio hecho a mano poco antes o
    poco después no se atribuye a la configuración.
- **En la ficha** *Gateways → Copias de la configuración*, cada copia se puede
  descargar (`.rsc`) y comparar con la anterior (diff).

### Endurecimiento

**En el gateway.** La configuración no depende de que el gateway conserve el
cortafuegos de fábrica:

- **Red del centro (`ether1`) → gateway:** solo entran las respuestas a lo que
  abre el propio gateway (`established`, `related`, `untracked`) y el ping. El
  resto se descarta, salvo desde las redes de `GATEWAY_MANAGEMENT_NETWORKS`
  (vacía por defecto).
  - Las salidas del gateway (heartbeat, túnel WireGuard, DHCP, DNS, NTP)
    siguen funcionando.
  - La configuración no toca ni la dirección de `ether1` ni su cliente DHCP.
  - Si una regla dejara al gateway sin hablar con ReMaKET, el agente volvería
    a la configuración anterior.
- **Servicios que no se usan, apagados:** telnet, ftp, api, api-ssl,
  bandwidth-server y mac-telnet. SSH pasa a `strong-crypto`. WinBox, SSH y
  WebFig siguen disponibles para la gestión in situ desde la LAN.
- **Desde IsardVDI:** como hasta ahora, solo se llega a la maqueta (ver
  [Configuración del gateway](#configuración-del-gateway)).

**En ReMaKET.** Los endpoints de los gateways están en Internet, así que el
nginx del contenedor `web` los limita y devuelve 429:

| Endpoint | Límite |
|---|---|
| Alta (`/api/gateways/enroll/…`) | 20 por minuto y por IP |
| Agente (`heartbeat`, `config`, `config/applied`, `log`, `backup`) | 30 por minuto y por gateway (según su secreto) y 600 por minuto y por IP |

El límite por IP del agente es holgado porque muchos gateways de un centro
pueden salir por la misma IP; frena a quien pruebe secretos al azar. Un
gateway normal hace unas pocas peticiones por minuto. Para limitar por la IP
real, el nginx del contenedor toma `X-Real-IP` cuando la petición llega desde
una red privada, que es lo que hace el nginx del host (ver
`docs/DESPLIEGUE.md`).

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

### Comprobado en pruebas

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
9. Avisos: el gateway apagado provoca el aviso de *no da señal* al
   profesorado del centro y a la administración;
   al encenderlo llega *vuelve a funcionar* y, como su Remote VPN ya no existía,
   *no está conectada con IsardVDI*.
10. Acciones remotas:
    - *Pedir el registro* trae 100 líneas sin el secreto;
    - *Reintentar* (con una interfaz LAN inexistente) aplica la versión fallida
      una vez más, vuelve atrás y no entra en bucle;
    - *Reiniciar* reinicia el gateway, que vuelve en línea en un minuto con el
      uptime a cero. En su registro queda *router rebooted by
      scheduler:remaket-heartbeat*.
11. Copias:
    - el gateway envía su primera copia (3,3 KB, sin el secreto ni los scripts
      de ReMaKET);
    - después se añade a mano una regla de cortafuegos y se cambia la
      identidad, y se pide una copia: queda marcada como *cambio manual*
      (`/ip firewall filter`, `/system identity`, …), el diff muestra la regla
      y la administración recibe el correo; el profesorado, no.
12. Endurecimiento:
    - con la configuración nueva, el gateway apaga telnet, ftp, api, api-ssl,
      el bandwidth-server y mac-telnet, y pone las reglas en `ether1`;
    - el cliente DHCP de `ether1` renueva su concesión sin problema;
    - sin `GATEWAY_MANAGEMENT_NETWORKS`, su REST deja de responder desde el
      equipo (red del centro) y el gateway sigue en línea, con heartbeats y la
      configuración aplicada;
    - con `10.0.2.2/32`, vuelve a responder;
    - nginx devuelve 429 al alta a partir de la petición 21 de una IP, y al
      agente a partir de la 31 con el mismo secreto. Con otro secreto y en el
      resto de la API, no.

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

### Comprobado con un MikroTik físico

Con un hEX (RB750Gr3, RouterOS 7.24.5) reseteado a su configuración de fábrica,
contra ReMaKET en staging (HTTPS con Let's Encrypt) y un IsardVDI 17.81.10 de
pruebas:

1. **Alta:** `device-mode` `advanced` con `scheduler` y `fetch` (tras un reset
   no se sabe si venía así: el reset no lo cambia). La orden pegada en el
   terminal de WebFig valida el certificado, instala el agente y el gateway
   informa de modelo, versión y número de serie.
2. **Primera configuración contra la de fábrica real.** Destapó tres fallos que
   el CHR, sin configuración de fábrica, no podía mostrar; los tres están
   corregidos y `scripts/chr-dev.sh lan` reproduce ahora la configuración de
   fábrica de un hEX:
   - la red DHCP de fábrica (`192.168.88.0/24`) chocaba con la que añadía
     ReMaKET (RouterOS no admite dos iguales); ahora se reutiliza;
   - al fallar la primera configuración no había una anterior a la que volver;
     ahora el agente deshace lo que añadió y reactiva lo de fábrica;
   - en el hEX los ficheros fuera de `flash/` están en RAM; ahora el agente
     guarda ahí su copia buena.
3. **Actualización sin repetir el alta:** con el arreglo desplegado, el agente
   antiguo aplicó la configuración nueva (con el agente nuevo dentro) al
   cambiar su versión; la siguiente la aplicó el agente nuevo, con su copia en
   `flash/`. La rotación de la contraseña custodiada se confirmó en un
   heartbeat.
4. **Remote VPN real:** subida en la ficha, el túnel hace handshake en segundos.
   El `Endpoint` del `.conf` tiene que ser alcanzable por UDP desde la red del
   gateway. Si el nombre del IsardVDI resuelve a un proxy inverso que solo
   reenvía TCP, el `Endpoint` debe apuntar directamente a IsardVDI (su IP o un
   nombre que llegue a él).
5. **Reserva real:** con el gateway asignado a la maqueta de demo, el
   `isard-worker` metió a su usuario de IsardVDI en el grupo del gateway; una
   reserva del alumnado creó su VM, y desde dentro (agente de invitado) llegó
   por ping al gateway (`10.3.0.1`) y a un equipo de su LAN por la IP publicada
   (`10.3.0.199` → `192.168.88.199`). Web, SSH y WinBox del gateway, cerradas
   desde la VM.
6. **Cambio manual:** unas pruebas hechas a mano en el gateway antes de aplicar
   la configuración quedaron marcadas como *cambio manual* (`/ip service`,
   `/ip ssh`, NTP…), como debía ser.
7. **Cambio del intervalo de heartbeat:** de 1 a 2 minutos, los heartbeats
   llegaron a los 57, 124 y 119 s. RouterOS no reprograma la ejecución que ya
   tenía pendiente al cambiar el `interval` del scheduler: el primero tras el
   cambio llega aún al ritmo anterior. Por eso ReMaKET espera el mayor de los
   dos intervalos hasta recibirlo; el gateway no llegó a pasar a *Sin conexión*.
8. **hEX S nuevo, de fábrica:** informa del modelo `E60iUGS` (`hEX S`), trae
   RouterOS 7.20.8 (*long-term*) y viene en `device-mode` `home`, con
   `scheduler` y `fetch` desactivados: el alta se detendría. Con
   `/system device-mode update mode=advanced` y un toque al botón *reset*
   quedan permitidos (junto con lo demás del modo `advanced`; `container`,
   `traffic-gen`, `install-any-version`, `partitions` y `routerboard` siguen
   desactivados).

## Estado que se muestra

El agente envía número de serie, modelo, versión de RouterOS, versión del
agente, tiempo encendido, CPU, memoria libre, IP en `ether1` y, por cada peer
WireGuard, los segundos desde su último handshake y, para el diagnóstico del
túnel (agente v2), su endpoint, la IP a la que lo resuelve (vacía si no lo
resuelve) y si esa IP le responde a un ping.

- **Conexión**: *Pendiente de alta*, *En línea* o *Sin conexión* (tres
  heartbeats sin llegar: tres veces su intervalo).

El intervalo es `GATEWAY_HEARTBEAT_SECONDS` (60 s por defecto) salvo que la
administración elija otro para ese gateway en *Editar gateway → Opciones
avanzadas*: 30 s, 1, 2 o 5 minutos. Un intervalo mayor ahorra tráfico (p. ej.
con datos móviles), pero los cambios, las acciones y la falta de conexión
tardan más en notarse; uno menor agiliza el aprovisionamiento. El nuevo llega
al gateway en la respuesta de su siguiente heartbeat, y el agente ajusta su
scheduler. Como ese siguiente puede llegar aún con el intervalo anterior,
ReMaKET espera el mayor de los dos hasta recibirlo
(`gateways.heartbeat_expected_gap`): acortarlo no da falsos *Sin conexión*.
- **Túnel con IsardVDI** (solo si está en línea): *conectado* si el handshake
  más reciente tiene menos de 3 minutos (WireGuard lo renueva cada 2), *caído*
  si no, o *sin túnel* si el gateway no tiene peers WireGuard.

La web no muestra un chip por dato, sino **un solo estado por gateway**: el
más importante (`frontend/src/utils/gatewayHealth.ts`), por este orden:
*Pendiente de alta*, *Sin conexión*, *Error al aplicar*, *Configuración no
disponible*, *Sin conexión con IsardVDI*, *Aplicando configuración*, *Falta conectar con
IsardVDI* (sin Remote VPN) y *Funcionando*. Debajo va qué hacer (el motivo
del error, *Conectar*, la causa probable del túnel caído con *Ver diagnóstico*)
o, *Sin conexión*, la hora de la última señal; lo que pide revisión (*Cambio manual
sin revisar*, *Agente antiguo*) va aparte, con un aviso que abre lo que
corresponde.

### Diagnóstico del túnel caído

*Sin conexión con IsardVDI* es un estado **de ese gateway**: da señal, pero no
mantiene su túnel con IsardVDI. Casi nunca es que IsardVDI no funcione (por eso
no se llama *IsardVDI caído*): lo normal es que la red del centro no le deje
llegar al endpoint de la Remote VPN. Para no buscar el fallo donde no está, la
API calcula la causa probable (`app/services/gateway_tunnel.py`) y la
administración la ve debajo del estado; *Ver diagnóstico* abre los datos en
que se basa y qué revisar. Cruza tres fuentes:

- lo que comprueba el agente en cada heartbeat: si resuelve el nombre del
  endpoint, a qué IP y si esa IP le responde al ping (`gateways.tunnel_dns_ok`,
  `tunnel_endpoint_ip`, `tunnel_ping_ok`);
- cuándo funcionó el túnel por última vez con esta Remote VPN (su último
  handshake) y qué IP tenía entonces el gateway en la red del centro
  (`tunnel_last_up_at`, `tunnel_last_up_wan`); subir otro `.conf` lo borra;
- los demás gateways en línea con el mismo endpoint: cuántos tienen túnel y si
  a alguno le responde el endpoint al ping.

La primera regla que se cumple da la causa:

| Causa | Cuándo | Qué revisar |
|---|---|---|
| El gateway no resuelve el endpoint | El agente no resuelve el nombre | DNS del gateway y del centro |
| Ningún gateway conecta | Hay otros gateways con ese endpoint y ninguno tiene túnel | Servicio de VPN de IsardVDI y su puerto UDP; la Remote VPN |
| La red del centro no llega a IsardVDI | El endpoint no responde al ping de este gateway, pero sí al de otros | Salida de la red del centro hacia esa IP; UDP; NAT reflection |
| Ha cambiado de red | Su IP en la red del centro no es la que tenía cuando funcionaba | UDP desde la red nueva; NAT reflection; la Remote VPN |
| Llega a IsardVDI, pero no al puerto | El endpoint responde a su ping y otros gateways tienen túnel | Salida UDP al puerto del endpoint; la Remote VPN |
| No ha conectado nunca | Ningún handshake con esta Remote VPN | Salida UDP; que el `.conf` sea el de la Remote VPN actual; NAT reflection; IsardVDI |
| Ha dejado de conectar | Funcionaba, sin más pistas | Cambios en el cortafuegos del centro; la Remote VPN (borrada o regenerada); IsardVDI |

Es la causa *probable*: RouterOS no puede probar UDP desde un script (y
WireGuard solo usa UDP), e IsardVDI puede no contestar al ping (por eso el
ping fallido solo cuenta si a otro gateway sí le contestan). El profesorado no
ve el diagnóstico: su ayuda le dice que avise a la administración. El correo de
aviso (`tunnel_down`) usa la misma terminología: la maqueta *no está conectada
con IsardVDI*.

La administración ve todos los datos. El profesorado del centro ve solo la
conexión, el túnel y la maqueta asignada (su estado se calcula solo con esos
dos datos): en *Gateways* (todos los del centro, con una marca verde si están
asignados), en *Mis maquetas* y en la ficha de cada maqueta.

Cada cambio de este estado se avisa en tiempo real (`gateway.changed`, ver
«Actualización en tiempo real» en `docs/APLICACION.md`), pero no cada
heartbeat: solo si cambia lo que se ve (conexión, túnel, equipos que
responden) o algo de la configuración del gateway. Las fichas que se abren
desde la lista (*Conexión con IsardVDI*, *Acceso de administración*,
*Acciones remotas*, *Copias de la configuración*) se actualizan con el mismo
aviso, sin cerrarlas. La telemetría (última
señal, tiempo encendido, CPU, memoria) no genera eventos, así que la web no
muestra nada que cambie con cada heartbeat: la última señal solo *Sin
conexión* (ahí ya no cambia) y, en vez del tiempo encendido, la hora de
arranque (*encendido desde…*, calculada con `last_seen_at − uptime_seconds`).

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
# en .env: GATEWAY_API_URL=http://10.0.2.2:${WEB_BIND_PORT}/api
#          GATEWAY_MANAGEMENT_NETWORKS=10.0.2.2/32   (si no, tras la configuración el REST del CHR se cierra)
# y make up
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

### CHR en el CI

`tests/integration/test_chr.py` prueba ReMaKET con un RouterOS de verdad, no
haciendo de gateway por HTTP como el resto de tests de integración. Comprueba
lo que los tests unitarios no pueden: que RouterOS acepta tal cual los scripts
que genera ReMaKET. El recorrido:

1. Pega la orden de alta en el gateway.
2. Comprueba que el gateway queda en línea con la configuración aplicada, que
   la contraseña de `admin` es la custodiada y que el gateway está endurecido.
3. El profesorado asigna el gateway a la maqueta y define su red; el gateway
   informa de que el "PLC" responde.
4. Con una Remote VPN subida, RouterOS acepta el túnel, el NAT 1:1 y el
   cortafuegos.
5. Llega el registro.
6. Un cambio hecho a mano se detecta como tal.
7. El reinicio remoto funciona.

```bash
# en .env: GATEWAY_API_URL=http://10.0.2.2:3003/api, GATEWAY_MANAGEMENT_NETWORKS=10.0.2.2/32
#          y GATEWAY_HEARTBEAT_SECONDS=10; luego make up
make chr        # gateway y equipo de fábrica (borra los discos de los CHR anteriores)
GATEWAY_HEARTBEAT_SECONDS=10 make test-chr
```

En el CI lo hace el job `chr`, con la versión de RouterOS fijada en
`CHR_VERSION` y su imagen en caché. Tarda unos 90 s con KVM y unos 3 min y
medio sin él (`CHR_KVM=0` lo simula en local); usa KVM si el runner lo tiene.
`make test-integration` no lo ejecuta (marcador `chr`).

Este test explica tres decisiones del agente y de las copias:

- **El alta lanza el primer heartbeat en segundo plano** (`:execute`). La
  configuración cambia la contraseña de `admin` y RouterOS cierra la sesión
  desde la que se pegó la orden; un agente que corriera en esa sesión moriría a
  mitad de la aplicación. Además, el agente no se ejecuta dos veces a la vez.
- **El agente envía su `/export` justo antes y justo después de aplicar una
  configuración**, para que un cambio hecho a mano poco antes o poco después
  no se atribuya a la configuración.
- **`/system keymat-provider` no cuenta como cambio**: RouterOS 7.25 añade ahí
  una entrada por su cuenta poco después de arrancar.

## Pendiente de probar

- **NAT 1:1** con equipos reales (TIA Portal contra un PLC, RTSP de cámara).
- **Plantillas Windows**: la ruta llega por la opción 121 de DHCP, que Windows
  admite; confirmarlo con la plantilla real de una maqueta.

