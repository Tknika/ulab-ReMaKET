# Alta del gateway en ReMaKET.
# Lo descarga el gateway con el código de un solo uso y lo ejecuta con /import.
# Es idempotente: si se repite (con un código nuevo), sustituye al anterior.
:local ver [/system resource get version]
:if ([:tonum [:pick $ver 0 [:find $ver "."]]] < 7) do={ :error "ReMaKET: se necesita RouterOS 7" }
:local dm [/system device-mode get]
:if ((($dm->"scheduler") != true) or (($dm->"fetch") != true)) do={ :error "ReMaKET: el device-mode del gateway no permite scheduler o fetch" }
/system scheduler remove [find where name="remaket-heartbeat"]
/system script remove [find where name~"^remaket-"]
/system script add name=remaket-secret policy=read comment="ReMaKET: no editar" source="{{SECRET}}"
/system script add name=remaket-heartbeat policy=read,write,test,policy,sensitive,reboot comment="ReMaKET: no editar" source="{{AGENT_SOURCE}}"
/system scheduler add name=remaket-heartbeat interval={{INTERVAL}}s start-time=startup comment="ReMaKET: no editar" on-event="/system script run remaket-heartbeat"
# En segundo plano: el primer heartbeat ya aplica la configuración, que cambia la contraseña de
# admin, y RouterOS cierra la sesión desde la que se ha pegado la orden (y lo que se ejecute en ella).
:execute script="/system script run remaket-heartbeat"
:put "ReMaKET: gateway dado de alta"
