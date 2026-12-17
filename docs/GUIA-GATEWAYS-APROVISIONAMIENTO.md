# Guía de aprovisionamiento: preparar un gateway

Esta guía es para la administración de ReMaKET. Describe cómo se prepara (se
aprovisiona) cada gateway, un MikroTik hEX S con RouterOS 7, antes de enviarlo
al centro, y cómo se atiende después. El diseño y los detalles técnicos están en
[GATEWAYS.md](GATEWAYS.md); la guía para el profesorado, en
[GUIA-GATEWAYS-PROFESORADO.md](GUIA-GATEWAYS-PROFESORADO.md).

---

## Índice

1. [Qué hace falta](#1-qué-hace-falta)
2. [Preparar el MikroTik](#2-preparar-el-mikrotik)
3. [Darlo de alta en ReMaKET](#3-darlo-de-alta-en-remaket)
4. [Conectarlo con IsardVDI](#4-conectarlo-con-isardvdi)
5. [Asignarlo a un centro y enviarlo](#5-asignarlo-a-un-centro-y-enviarlo)
6. [Seguimiento](#6-seguimiento)
7. [Entrar en el gateway in situ](#7-entrar-en-el-gateway-in-situ)
8. [Repetir el alta, cambiar de centro o retirar un gateway](#8-repetir-el-alta-cambiar-de-centro-o-retirar-un-gateway)
9. [Solución de problemas](#9-solución-de-problemas)

---

## 1. Qué hace falta

| Qué | Para qué |
|---|---|
| MikroTik hEX S con RouterOS 7 | El gateway. Con su configuración de fábrica basta. |
| Red con Internet y DHCP | Para conectar el puerto 1 (`ether1`) del gateway mientras se prepara. |
| Un portátil con WinBox o un navegador | Para abrir el terminal del gateway (WinBox o WebFig). |
| Cuenta de administración en ReMaKET | Para crear el gateway y seguirlo. |
| Un admin de la plataforma IsardVDI | Para crear su Remote VPN (paso 4). Un Manager de la categoría de ReMaKET no puede. |

Pon en el gateway una etiqueta con su nombre (por ejemplo `hex-01`): es el que
se usará en ReMaKET y el que verá el profesorado.

## 2. Preparar el MikroTik

1. Si el gateway ya se ha usado, devuélvelo a la configuración de fábrica
   (*System → Reset Configuration*, sin marcar *No Default Configuration*).
2. Conecta su **puerto 1** (`ether1`) a una red con Internet y
   el portátil a cualquiera de los **puertos 2 a 5**.
3. Entra con WinBox o con el navegador en `192.168.88.1` (usuario `admin`; la
   contraseña de fábrica viene en la etiqueta del equipo) y abre el terminal
   (*New Terminal*).
4. Comprueba que RouterOS es la versión 7 y que su `device-mode` permite
   `scheduler` y `fetch`, que usa el agente de ReMaKET:

   ```
   /system resource print
   /system device-mode print
   ```

   Los hEX S nuevos vienen en modo `home`, que **no** los permite (sin cambiarlo,
   el alta lo dice y se detiene sin tocar nada). Para permitirlos hay que pasar
   al modo `advanced` y confirmarlo físicamente: tras la orden, antes de que
   pasen 5 minutos, pulsa el botón *reset* **con un toque breve** (mantenerlo
   pulsado borra la configuración) o apaga y enciende el equipo. Se reinicia y,
   al volver, `/system device-mode print` muestra `scheduler: yes` y
   `fetch: yes`.

   ```
   /system device-mode update mode=advanced
   ```

## 3. Darlo de alta en ReMaKET

1. En ReMaKET, **Administración → Gateways → Nuevo gateway**. Pon su nombre (el
   de la etiqueta: letras sin acentos, números, `-`, `_` y `.`, sin espacios) y,
   si ya lo sabes, su centro.
2. ReMaKET muestra una **orden de alta** con un código que solo sirve una vez y
   caduca en 72 horas. Cópiala (*Copiar orden*): no se vuelve a mostrar. Si se
   pierde o caduca, *Nuevo código de alta* en la lista genera otra.
3. Pégala en el terminal del gateway y pulsa Intro. El gateway descarga el
   script de alta, instala el agente de ReMaKET y responde
   `ReMaKET: gateway dado de alta`.
4. En unos segundos el gateway aplica su configuración. Entre otras cosas,
   cambia la contraseña de `admin` por una que solo conoce ReMaKET, así que **la
   sesión de WinBox o WebFig puede cerrarse**. Es lo esperado: el alta sigue en
   segundo plano.
5. En la lista, el gateway pasa a *Aplicando configuración* y luego a *Falta
   conectar con IsardVDI*: ya está dado de alta y le queda el paso 4.
   La columna *Equipo* muestra su modelo, versión de RouterOS y número de serie.

## 4. Conectarlo con IsardVDI

Se hace **una sola vez por gateway** y lo tiene que hacer un admin de la
plataforma IsardVDI. En la lista de gateways, *Conectar* (debajo de *Falta
conectar con IsardVDI*) o *Conexión con IsardVDI* en el menú `⋯` abre la ficha
con los datos exactos:

1. En IsardVDI, **Remote VPN → Add VPN client** con el **Name** y las
   **Optional extra Routed Hosts/Networks** que indica la ficha (la subred
   publicada del gateway, que no cambia nunca).
2. Edita los permisos de esa VPN y **compártela solo con el grupo** que indica
   la ficha (`Gateway <nombre>`). Si la ficha dice que el grupo aún no existe,
   espera: en cuanto ReMaKET lo crea, la ficha se actualiza sola.
3. Descarga el `.conf` de la VPN y **súbelo** en la ficha (o pega su
   contenido). ReMaKET lo guarda cifrado y no lo vuelve a mostrar.

Con el `.conf` subido, el gateway recibe una configuración nueva con el túnel
hacia IsardVDI. La lista pasa a *Aplicando configuración* y, cuando el túnel
funciona, a *Funcionando*. Quién puede usar la VPN lo mantiene ReMaKET solo: solo
las máquinas de la maqueta a la que esté asignado el gateway.

## 5. Asignarlo a un centro y enviarlo

1. Si no lo hiciste al crearlo, **edita** el gateway y elige su centro. El
   profesorado del centro lo verá en su página *Gateways* y lo asignará a una de
   sus maquetas.
2. Desconéctalo y envíalo al centro con la
   [guía para el profesorado](GUIA-GATEWAYS-PROFESORADO.md). En el centro solo
   hay que conectar el puerto 1 a la red del centro y los equipos de la
   maqueta a los puertos 2 a 5.

**Qué necesita la red del centro.** Que el puerto 1 reciba una IP por DHCP y
pueda salir a Internet hacia ReMaKET (HTTPS, puerto 443) y hacia el servidor
VPN de IsardVDI (UDP, el puerto del `Endpoint` del `.conf`). No hace falta abrir
ningún puerto de entrada: el gateway siempre llama, nunca recibe conexiones.

## 6. Seguimiento

**La lista de gateways** (*Administración → Gateways*) muestra un solo estado
por gateway: si hay varias cosas a la vez, la más importante (en el orden de la
tabla). Debajo, qué hacer o, si no tiene conexión, la hora de su última señal.
En la columna del equipo, desde cuándo está encendido.

| Estado | Qué significa |
|---|---|
| ⚪ *Pendiente de alta* | Aún no se ha pegado la orden de alta. Debajo, hasta cuándo vale el código. |
| 🔴 *Sin conexión* | Tres minutos sin noticias (envía su estado cada minuto). |
| 🔴 *Error al aplicar* | La última configuración falló y volvió sola a la anterior (si era la primera, a su LAN de fábrica). Debajo, el motivo. |
| 🔴 *Configuración no disponible* | ReMaKET no puede generarla (ver el apartado 9). |
| 🔴 *Sin conexión con IsardVDI* | El gateway da señal, pero su túnel con IsardVDI no funciona. Casi nunca es IsardVDI: debajo, la causa probable; *Ver diagnóstico* muestra en qué se basa y qué revisar (apartado 9). |
| 🟡 *Aplicando configuración* | Tiene una configuración nueva pendiente; la aplica en su siguiente aviso de estado. |
| 🟡 *Falta conectar con IsardVDI* | Aún no se ha subido su Remote VPN. *Conectar* abre la ficha (apartado 4). |
| 🟢 *Funcionando* | En línea, con su configuración y conectado con IsardVDI. |

Aparte del estado, con ⚠, lo que pide revisión:

- **Cambio manual sin revisar**: alguien ha cambiado su configuración a mano.
  Abre sus *Copias de la configuración*.
- **Agente antiguo: repite el alta**: su agente es tan viejo que no se
  actualiza solo (ver el apartado 8).

**Acciones.** El lápiz edita el gateway; el resto está en el menú `⋯` de cada
fila: *Conexión con IsardVDI* (la ficha de su Remote VPN), *Acceso de administración*,
*Acciones remotas*, *Copias de la configuración*, *Nuevo código de alta* y
*Eliminar*.

**Correos.** La administración recibe un aviso cuando un gateway deja de dar
señal, cuando pierde el túnel con IsardVDI, cuando falla al aplicar una
configuración y cuando alguien lo cambia a mano; y otro cuando se recupera. El
profesorado de su centro recibe los dos primeros, con qué comprobar.

**Acciones remotas** (menú `⋯`): *Reiniciar el gateway*, *Reintentar
la configuración* (solo si falló) y *Pedir el registro* (sus últimas 100
líneas). ReMaKET no entra en el gateway: la acción le llega con su siguiente
aviso de estado, en menos de un minuto, y se entrega una sola vez.

**Copias de la configuración** (menú `⋯`): ReMaKET guarda la
configuración del gateway cada vez que cambia. Cada copia se puede descargar y
comparar con la anterior (*Ver cambios*). Si un cambio no lo hizo ReMaKET, la
copia queda marcada como *Cambio manual* hasta que alguien la revisa y pulsa
*Marcar como revisado*.

## 7. Entrar en el gateway in situ

Si hace falta entrar en el gateway (por ejemplo, desde el centro para ver qué
pasa con un equipo de la maqueta):

1. **Acceso de administración** (menú `⋯`) → *Mostrar*. Cada consulta
   queda registrada, con quién y cuándo.
2. Conecta el portátil a uno de los **puertos 2 a 5** (la LAN de la maqueta) y
   entra con WinBox, SSH o WebFig con el usuario `admin` y esa contraseña.
   Desde la red del centro (puerto 1) no se puede entrar, salvo desde las redes
   que estén en `GATEWAY_MANAGEMENT_NETWORKS`.
3. Evita cambiar la configuración a mano: ReMaKET vuelve a poner la suya cada
   vez que la cambia, y cualquier cambio se marca como *Cambio manual*. Si
   hiciste un cambio a propósito, revisa su copia y márcala como revisada.
4. Al terminar, si quieres, *Generar una nueva* contraseña: el gateway la
   aplica en su siguiente aviso de estado. Hasta que lo confirme, la ficha
   muestra también la anterior, por si es la que sigue valiendo; cuando lo
   confirma, la ficha deja de mostrarla sin tener que volver a abrirla.

## 8. Repetir el alta, cambiar de centro o retirar un gateway

- **Repetir el alta** (gateway reseteado o *Agente antiguo*): *Nuevo código de
  alta* en la lista y vuelve a pegar la orden en el gateway (apartado 3). El
  gateway conserva su subred publicada y su Remote VPN.
- **Cambiar de centro**: edítalo y elige el nuevo centro. Deja de estar
  asignado a la maqueta del centro anterior, y no se puede hacer mientras esa
  maqueta tenga una reserva en curso.
- **Cambiar cada cuánto da señal**: edítalo y, en *Opciones avanzadas*, elige
  el *Intervalo de heartbeat* (30 s, 1, 2 o 5 minutos; *Predeterminado* es el
  del servidor). Con uno corto, los cambios y las acciones se aplican antes
  (útil mientras se prepara); con uno largo, el gateway gasta menos datos, pero
  todo tarda más y la falta de conexión se detecta más tarde (tres intervalos).
- **Retirarlo**: elimínalo en la lista. Deja de poder enviar su estado y
  ReMaKET borra su grupo de IsardVDI. Su **Remote VPN hay que borrarla a mano**
  en IsardVDI (Remote VPN → borrar el cliente).
- **Se ha borrado su Remote VPN en IsardVDI**: en *Conexión con IsardVDI*,
  *Quitar .conf* y repite el apartado 4.

## 9. Solución de problemas

| Síntoma | Qué mirar |
|---|---|
| El alta dice que se necesita RouterOS 7 | Actualiza RouterOS (*System → Packages → Check For Updates*). |
| El alta dice que el `device-mode` no permite scheduler o fetch | Apartado 2, paso 4. |
| La orden de alta da *failure: closing connection* o un error de certificado | El gateway no llega a ReMaKET por HTTPS: comprueba que el puerto 1 tiene Internet y que la hora del gateway es correcta (*System → Clock*). Si todo está bien, actualiza RouterOS: las versiones antiguas no traen las CA para validar el certificado. |
| El código ya no vale (404) | Caducó o ya se usó: *Nuevo código de alta*. |
| *Sin conexión* | El gateway está apagado, desconectado del puerto 1 o la red del centro no le deja salir a ReMaKET por HTTPS. |
| *Sin conexión con IsardVDI* | Abre *Ver diagnóstico*: dice la causa probable (el gateway no resuelve el endpoint, la red del centro no llega a IsardVDI o no deja salir UDP a su puerto, el gateway ha cambiado de red, la Remote VPN ya no vale, o ningún gateway conecta y el fallo está en IsardVDI), los datos en que se basa y qué revisar. |
| *Aplicando configuración* durante más de un par de minutos | El gateway no la ha podido descargar o aplicar: *Pedir el registro* en *Acciones remotas*. |
| *Error al aplicar* | El mensaje dice por qué. Corrige la causa (por ejemplo, la red de la maqueta) y ReMaKET generará otra versión; si fue algo pasajero, *Reintentar la configuración*. |
| *Error al aplicar* en la primera configuración | Lo mismo, y además: el gateway vuelve a su LAN de fábrica, pero la contraseña de `admin` ya puede ser la custodiada (*Acceso de administración*). |
| *Configuración no disponible* | ReMaKET no puede generarla: falta `GATEWAY_SECRETS_KEY` en el servidor o hay un dato no válido. Mira los logs de la API. |
| *Cambio manual sin revisar* que nadie esperaba | *Copias de la configuración → Ver cambios*, y pregunta en el centro quién ha entrado. |
| Un equipo de la maqueta *No responde* | Puede estar apagado o con otra IP, o tener bloqueado el ping. Es una ayuda, no un diagnóstico. |
