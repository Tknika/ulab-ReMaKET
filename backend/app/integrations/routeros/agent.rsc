# Agente de ReMaKET: envía el estado del gateway a ReMaKET.
# Lo instala el alta del gateway (enrollment.rsc); no se edita a mano.
:local url "{{API_URL}}/gateways/heartbeat"
:local secret "{{SECRET}}"
:local serial ""
:do { :set serial [/system routerboard get serial-number] } on-error={ :set serial [/system license get system-id] }
:local model ""
:do { :set model [/system routerboard get model] } on-error={ :set model [/system resource get board-name] }
:local wan ""
:do { :set wan [/ip dhcp-client get [find where interface="ether1"] address] } on-error={}
:local wg [:toarray ""]
:foreach p in=[/interface wireguard peers find] do={
  :local pe [/interface wireguard peers get $p]
  :set wg ($wg, {{"interface"=($pe->"interface"); "last-handshake"=[:tonum ($pe->"last-handshake")]}})
}
:local res [/system resource get]
:local body [:serialize to=json value={"serial"=$serial; "model"=$model; "version"=($res->"version"); "uptime"=[:tonum ($res->"uptime")]; "cpu-load"=[:tonum ($res->"cpu-load")]; "free-memory"=[:tonum ($res->"free-memory")]; "wan-address"=$wan; "wireguard"=$wg; "agent-version"={{AGENT_VERSION}}}]
:local r
:do {
  :set r [/tool fetch{{FETCH_OPTIONS}} url=$url http-method=post http-header-field=("Authorization: Bearer " . $secret . ",Content-Type: application/json") http-data=$body output=user as-value]
} on-error={
  :log warning "remaket: no se ha podido enviar el estado a ReMaKET"
  :return ""
}
:local d [:deserialize from=json value=($r->"data")]
:local iv ($d->"interval")
:if ([:typeof $iv] = "num") do={
  :local want [:totime $iv]
  :if ([/system scheduler get remaket-heartbeat interval] != $want) do={ /system scheduler set remaket-heartbeat interval=$want }
}
