# Agente de ReMaKET. Lo instala el alta del gateway y lo actualiza su configuración; no se edita a mano.
# 1) Envía el estado del gateway a ReMaKET, con un ping a cada equipo de la maqueta (la lista llega
#    en la respuesta del heartbeat anterior y se guarda en remaket-devices).
# 2) Si ReMaKET pide otra versión de la configuración, la descarga, la importa y comprueba que
#    sigue hablando con ReMaKET. Si algo falla, vuelve a la última que funcionó (remaket-good.rsc)
#    y no reintenta esa versión. Si se cortó a mitad (p. ej. sin luz), vuelve a la buena al arrancar.
#    Si no hay ninguna buena (falla la primera), deshace lo que añadió y reactiva lo que desactivó.
#    Los ficheros van en flash/ si el equipo la tiene (hEX): fuera de ella están en RAM.
# 3) Si ReMaKET le pide una acción (reiniciar, reintentar la configuración que falló, enviar su
#    registro o una copia de su configuración), la ejecuta. Llega una vez, en la respuesta del heartbeat.
# 4) Justo antes y justo después de aplicar una configuración nueva, envía su /export: así ReMaKET
#    distingue los cambios hechos a mano de los de la configuración.
# El estado se guarda en scripts remaket-*: secret, applied, pending, failed, error, devices.
# Una sola ejecución a la vez (el alta y el scheduler pueden coincidir).
:if ([:len [/system script job find where script="remaket-heartbeat"]] > 1) do={ :return "" }
:local api "{{API_URL}}"
:local st do={ :local v ""; :do { :set v [/system script get [find where name=$1] source] } on-error={}; :return $v }
:local put do={ :if ([:len [/system script find where name=$1]] = 0) do={ /system script add name=$1 policy=read comment="ReMaKET: no editar" source=$2 } else={ /system script set [find where name=$1] source=$2 } }
:local del do={ /system script remove [find where name=$1] }
# Copia de la configuracion (/export no incluye contrasenas ni claves privadas).
:local backup do={
  :do {
    /export file=remaket-export
    :local f [/file find where name="remaket-export.rsc"]
    :local c [/file get $f contents]
    /file remove $f
    /tool fetch{{FETCH_OPTIONS}} url=($api . "/gateways/backup") http-method=post http-header-field=$auth http-data=[:serialize to=json value={"export"=$c}] output=none
  } on-error={
    :log warning "remaket: no se ha podido enviar la copia de la configuracion a ReMaKET"
    /file remove [find where name="remaket-export.rsc"]
  }
}
:local secret [$st "remaket-secret"]
:if ([:len $secret] = 0) do={ :log error "remaket: falta el secreto del gateway (repite el alta)"; :return "" }
:local auth ("Authorization: Bearer " . $secret . ",Content-Type: application/json")
:local dir ""
:if ([:len [/file find where name="flash"]] > 0) do={ :set dir "flash/" }
:local good ($dir . "remaket-good.rsc")
:local incoming ($dir . "remaket-new.rsc")
# Vuelta atras: a la ultima buena o, si no la hay, a como estaba antes de la primera.
:local rollback do={
  :if ([:len [/file find where name=$good]] > 0) do={ :do { /import $good } on-error={}; :return "" }
  :do {
    /ip firewall filter remove [find where comment="remaket"]
    /ip firewall nat remove [find where comment="remaket"]
    /ip route remove [find where comment="remaket"]
    /ip address remove [find where comment="remaket"]
    /interface wireguard peers remove [find where comment="remaket"]
    /interface wireguard remove [find where name="remaket-isard"]
    /ip dhcp-server remove [find where name="remaket-dhcp"]
    /ip dhcp-server network remove [find where comment="remaket"]
    /ip pool remove [find where name="remaket-lan"]
    /ip address set [find where disabled and !dynamic] disabled=no
    /ip dhcp-server set [find where disabled] disabled=no
  } on-error={ :log error "remaket: no se ha podido deshacer la configuracion" }
}
:local pending [$st "remaket-pending"]
:if ([:len $pending] > 0) do={
  :log warning "remaket: la ultima configuracion quedo a medias; se vuelve a la anterior"
  $rollback good=$good
  $put "remaket-failed" $pending
  $put "remaket-error" ($pending . ": se interrumpio al aplicarla")
  $del "remaket-pending"
}
:local serial ""
:do { :set serial [/system routerboard get serial-number] } on-error={ :set serial [/system license get system-id] }
:local model ""
:do { :set model [/system routerboard get model] } on-error={ :set model [/system resource get board-name] }
:local wan ""
:do { :set wan [/ip dhcp-client get [find where interface="ether1"] address] } on-error={}
:local wg [:toarray ""]
# Por cada peer, ademas, lo que explica un tunel caido: si resuelve el endpoint y si su IP responde al ping.
:foreach p in=[/interface wireguard peers find] do={
  :local pe [/interface wireguard peers get $p]
  :local host [:tostr ($pe->"endpoint-address")]
  :local ip ""
  :local pong false
  :if ([:len $host] > 0) do={
    :if (([:typeof [:toip $host]] = "ip") or ([:typeof [:toip6 $host]] = "ip6")) do={ :set ip $host } else={
      :do { :set ip [:tostr [:resolve $host]] } on-error={}
    }
  }
  :if ([:len $ip] > 0) do={ :do { :set pong ([/ping $ip count=1] > 0) } on-error={} }
  :set wg ($wg, {{"interface"=($pe->"interface"); "last-handshake"=[:tonum ($pe->"last-handshake")]; "endpoint"=$host; "resolved"=$ip; "ping"=$pong}})
}
:local checks [:toarray ""]
:foreach ip in=[:toarray [$st "remaket-devices"]] do={
  :local up false
  :do { :set up ([/ping $ip count=1] > 0) } on-error={}
  :set checks ($checks, {{"ip"=$ip; "up"=$up}})
}
:local res [/system resource get]
:local error [$st "remaket-error"]
:local body [:serialize to=json value={"serial"=$serial; "model"=$model; "version"=($res->"version"); "uptime"=[:tonum ($res->"uptime")]; "cpu-load"=[:tonum ($res->"cpu-load")]; "free-memory"=[:tonum ($res->"free-memory")]; "wan-address"=$wan; "wireguard"=$wg; "agent-version"={{AGENT_VERSION}}; "config"=[$st "remaket-applied"]; "config-error"=$error; "devices"=$checks}]
:local r
:do {
  :set r [/tool fetch{{FETCH_OPTIONS}} url=($api . "/gateways/heartbeat") http-method=post http-header-field=$auth http-data=$body output=user as-value]
} on-error={
  :log warning "remaket: no se ha podido enviar el estado a ReMaKET"
  :return ""
}
:if ([:len $error] > 0) do={ $del "remaket-error" }
:local d [:deserialize from=json value=($r->"data")]
:local iv ($d->"interval")
:if ([:typeof $iv] = "num") do={
  :local every [:totime $iv]
  :if ([/system scheduler get remaket-heartbeat interval] != $every) do={ /system scheduler set remaket-heartbeat interval=$every }
}
:local dl ($d->"devices")
:if ([:typeof $dl] = "array") do={
  :local joined ""
  :foreach ip in=$dl do={ :if ([:len $joined] > 0) do={ :set joined ($joined . ",") }; :set joined ($joined . $ip) }
  :if ($joined != [$st "remaket-devices"]) do={ :if ([:len $joined] = 0) do={ $del "remaket-devices" } else={ $put "remaket-devices" $joined } }
}
:local act ($d->"action")
:if ($act = "reboot") do={
  :log warning "remaket: reinicio pedido desde ReMaKET"
  /system reboot
  :return ""
}
:if ($act = "retry-config") do={
  :log info "remaket: se reintenta la configuracion que fallo"
  $del "remaket-failed"
}
:if ($act = "send-log") do={
  # Las ultimas lineas, sin las que lleven el secreto (RouterOS registra el codigo de los scripts).
  :local ids [/log find]
  :local n [:len $ids]
  :local from 0
  :if ($n > 100) do={ :set from ($n - 100) }
  :local lines [:toarray ""]
  :foreach i in=[:pick $ids $from $n] do={
    :local l [/log get $i]
    :local m ($l->"message")
    :if ([:typeof [:find $m $secret]] = "nil") do={
      :set lines ($lines, {{"time"=($l->"time"); "topics"=($l->"topics"); "message"=[:pick $m 0 300]}})
    }
  }
  :do {
    /tool fetch{{FETCH_OPTIONS}} url=($api . "/gateways/log") http-method=post http-header-field=$auth http-data=[:serialize to=json value={"lines"=$lines}] output=none
  } on-error={ :log warning "remaket: no se ha podido enviar el registro a ReMaKET" }
}
:if ($act = "backup") do={ $backup api=$api auth=$auth }
:local want ($d->"config")
:if (([:typeof $want] != "str") or ($want = [$st "remaket-applied"]) or ($want = [$st "remaket-failed"])) do={ :return "" }
:log info ("remaket: aplicando la configuracion " . $want)
:do {
  /tool fetch{{FETCH_OPTIONS}} url=($api . "/gateways/config") http-header-field=$auth dst-path=$incoming
} on-error={
  :log warning "remaket: no se ha podido descargar la configuracion"
  :return ""
}
:delay 1s
$backup api=$api auth=$auth
$put "remaket-pending" $want
:local ok true
:local why ""
:do { /import $incoming } on-error={ :set ok false; :set why "error al importarla" }
:if ($ok) do={
  :do {
    /tool fetch{{FETCH_OPTIONS}} url=($api . "/gateways/config/applied") http-method=post http-header-field=$auth http-data=[:serialize to=json value={"config"=$want}] output=none
  } on-error={ :set ok false; :set why "sin conexion con ReMaKET tras aplicarla" }
}
:if ($ok) do={
  /file remove [find where name=$good]
  /file set [find where name=$incoming] name=$good
  $put "remaket-applied" $want
  $del "remaket-failed"
  :log info ("remaket: configuracion " . $want . " aplicada")
  $backup api=$api auth=$auth
} else={
  :log error ("remaket: configuracion " . $want . " no aplicada (" . $why . "); se vuelve a la anterior")
  $rollback good=$good
  /file remove [find where name=$incoming]
  $put "remaket-failed" $want
  $put "remaket-error" ($want . ": " . $why)
}
$del "remaket-pending"
