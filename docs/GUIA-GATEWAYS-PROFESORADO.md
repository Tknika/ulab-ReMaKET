# Guía para el profesorado: el gateway de una maqueta

Esta guía es para el profesorado de un centro que tiene una maqueta remota en
ReMaKET. Explica cómo se conecta el gateway, cómo se asigna a la maqueta, cómo
se define su red y qué hacer si algo falla. La preparación del gateway la hace
la administración de ReMaKET ([guía de aprovisionamiento](GUIA-GATEWAYS-APROVISIONAMIENTO.md)).

---

## Índice

1. [Qué es el gateway](#1-qué-es-el-gateway)
2. [Conectarlo en el centro](#2-conectarlo-en-el-centro)
3. [Asignarlo a la maqueta](#3-asignarlo-a-la-maqueta)
4. [Definir la red de la maqueta](#4-definir-la-red-de-la-maqueta)
5. [Qué ve el alumnado](#5-qué-ve-el-alumnado)
6. [Estado y avisos](#6-estado-y-avisos)
7. [Preguntas frecuentes](#7-preguntas-frecuentes)

---

## 1. Qué es el gateway

Es un pequeño router (un MikroTik) que se instala junto a la maqueta. Une la
red de los equipos de la maqueta (PLC, pantallas, cámaras…) con IsardVDI, de
modo que el alumnado llega a ellos desde la máquina virtual de su reserva.

- Lo prepara y lo envía la administración de ReMaKET, ya configurado. En el
  centro no hay que configurar nada en él.
- **Solo pueden usarlo las máquinas virtuales de las reservas de su maqueta.**
  Desde IsardVDI no se llega ni a la red del centro ni al propio gateway.
- No hay que abrir ningún puerto en el cortafuegos del centro: es el gateway
  el que se conecta a ReMaKET y a IsardVDI.

## 2. Conectarlo en el centro

1. **Puerto 1** (`ether1`): a la red del centro, con salida a Internet. El
   gateway obtiene su IP por DHCP.
2. **Puertos 2 a 5**: a los equipos de la maqueta, directamente o a través de
   un switch.
3. Enchúfalo. En uno o dos minutos aparecerá *Funcionando* en ReMaKET.

Si la red del centro filtra el tráfico de salida, el gateway necesita salir a
ReMaKET por HTTPS (puerto 443) y al servidor VPN de IsardVDI. La administración
de ReMaKET puede darte los datos exactos para el servicio informático del
centro.

**No cambies la configuración del gateway ni lo resetees.** Si alguien lo
cambia a mano, ReMaKET avisa a la administración. Si lo resetea, deja de
funcionar y hay que devolverlo a la administración para volver a darlo de alta.

## 3. Asignarlo a la maqueta

La administración asigna cada gateway a un centro; el profesorado del centro
decide en qué maqueta está. Hay dos formas:

- **Desde *Gateways del centro***, el enlace del bloque *De tu centro* en la
  página *Maquetas*: lista los gateways del centro. En el que está junto a tu
  maqueta, pulsa *Configurar* y elige la maqueta.
- **Desde la ficha de la maqueta**: en *Gateway (conexión de la maqueta con
  IsardVDI)*, elige el gateway. Solo aparecen los gateways del centro que aún
  no están en otra maqueta.

Una maqueta tiene como mucho un gateway, y el gateway solo puede estar en una
maqueta. No se puede poner, quitar ni cambiar el gateway de una maqueta mientras
tiene una reserva en curso: la máquina de esa reserva no lo notaría hasta
reiniciarse.

## 4. Definir la red de la maqueta

En la ficha de la maqueta, el apartado **Red de la maqueta** define la red de
sus equipos. El gateway la aplica solo en uno o dos minutos. Si no defines
nada, usa la de fábrica de MikroTik: `192.168.88.0/24`, con el gateway en
`192.168.88.1` y repartiendo IP por DHCP.

| Campo | Qué poner |
|---|---|
| **Subred local** | La red de tus equipos, por ejemplo `192.168.0.0/24`. Tiene que ser privada y /24. |
| **IP del gateway en esa red** | Una IP libre de esa subred, que no use ningún equipo (por ejemplo `192.168.0.254`). |
| **El gateway reparte IP por DHCP** | Actívalo si algún equipo toma su IP por DHCP, e indica el rango (*Desde* / *Hasta*). Desactívalo si todos tienen IP fija. |
| **Equipos con IP fija** | Cada equipo de la maqueta con su nombre (por ejemplo *PLC S7-1200*) y su IP. |

Reglas:
- La IP del gateway y las IP fijas tienen que estar dentro de la subred y
  fuera del rango DHCP, y no pueden repetirse.
- La subred no puede coincidir con la red del centro en la que está conectado
  el gateway (su puerto 1), ni con las redes de IsardVDI.
- No se puede cambiar mientras la maqueta tiene una reserva en curso.
- Si algo no cumple estas reglas, al guardar aparece un aviso que explica qué
  falla y no se cambia nada. Por eso, al cambiar la subred hay que cambiar a la
  vez la IP del gateway y el rango DHCP.

**Al cambiar la subred cambia la red física de la maqueta.** A los equipos con
IP fija hay que cambiársela a mano a la nueva subred (y actualizarla en
*Equipos con IP fija*); los que la toman por DHCP reciben una nueva al volver a
conectarse.

Tus equipos **no necesitan puerta de enlace** para que el alumnado llegue a
ellos.

**Cómo se ven desde IsardVDI.** Desde las máquinas virtuales, la maqueta se ve
en otra subred, la del gateway, con cada equipo en la misma posición. Por
ejemplo, si el gateway tiene la subred `10.3.5.0/24`, el PLC en `192.168.0.10`
se ve como `10.3.5.10`. La ficha muestra esta dirección junto a cada equipo
(*IP desde IsardVDI*); es la que tiene que usar el alumnado, por ejemplo en TIA
Portal.

## 5. Qué ve el alumnado

En su reserva, el alumnado ve los equipos de la maqueta con su **IP desde
IsardVDI** y si responden (*Responde* / *No responde* / *Sin datos*). Desde la
máquina virtual de su reserva llega a esas direcciones mientras dura la
reserva.

## 6. Estado y avisos

**En *Gateways del centro***, cada gateway del centro muestra un solo estado
y, si no tiene conexión, la hora de su última señal debajo:

| Estado | Qué significa |
|---|---|
| 🟢 *Funcionando* | El gateway envía su estado y está conectado con IsardVDI. |
| 🔴 *Sin conexión* | No da señal desde hace más de tres minutos. |
| 🔴 *IsardVDI caído* | Da señal, pero su conexión con IsardVDI no funciona. |
| 🟡 *Falta conectar con IsardVDI* | La administración aún no lo ha conectado con IsardVDI. |
| ⚪ *Pendiente de alta* | La administración aún no lo ha preparado. |

En la columna *Maqueta*, un tick verde y su nombre indican a qué maqueta está
asignado; *2 de 3 equipos responden*, cuántos de sus equipos responden al
ping.

La ficha de la maqueta y el bloque *De tu centro* de *Maquetas* muestran también
el estado del gateway y de cada equipo (o *Sin gateway* si la maqueta aún no
tiene uno).

**Correos.** El profesorado del centro recibe un aviso cuando el gateway de una
de sus maquetas:
- **deja de dar señal**: comprueba que está encendido y conectado por su
  puerto 1 a la red del centro;
- **pierde la conexión con IsardVDI**: puede que la red del centro la bloquee.
  La administración de ReMaKET ya está avisada.

Cuando se recupera, llega otro aviso. Mientras dura la incidencia, el
alumnado no puede llegar a la maqueta desde su máquina.

## 7. Preguntas frecuentes

**Un equipo aparece como *No responde*.** Puede estar apagado, tener otra IP o
tener bloqueado el ping (algunos PLC lo bloquean). Si responde a otras
conexiones, el alumnado podrá usarlo igualmente: el indicador es una ayuda, no
un diagnóstico.

**He cambiado la IP de un equipo.** Cámbiala también en *Equipos con IP fija*,
para que el alumnado vea la dirección correcta.

**Quiero mover el gateway a otra maqueta del centro.** Cámbialo en *Gateways →
Configurar* (o en las fichas de las dos maquetas), cuando ninguna de ellas
tenga una reserva en curso. El gateway aplica la red de la nueva maqueta solo.

**El gateway tiene que ir a otro centro.** Pídeselo a la administración de
ReMaKET.

**Necesito entrar en el gateway.** No hace falta para usar la maqueta. Si hay
que revisarlo, lo hace la administración de ReMaKET.
