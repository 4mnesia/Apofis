#!/usr/bin/env bash
# Prueba de arranque del stack (issue #26). Arranca el server con la
# configuración del repo, comprueba que funciona, lo apaga y lo recrea.
#
# Solo para la CI: crea un mundo de prueba en ./data. Nunca debe ejecutarse
# en la PC del server.
set -euo pipefail

if [ "${CI:-}" != "true" ]; then
  echo "Este script solo se ejecuta en la CI (crea un mundo de prueba en ./data)." >&2
  exit 1
fi
if [ -e data ]; then
  echo "Ya existe ./data: la prueba necesita empezar sin mundo." >&2
  exit 1
fi

fallos=0

terminar() {
  local codigo=$?
  if [ "$codigo" -ne 0 ] || [ "$fallos" -gt 0 ]; then
    echo "::group::Últimas líneas del log de mc"
    docker compose logs mc --tail 120 || true
    echo "::endgroup::"
  fi
  docker compose down --remove-orphans >/dev/null 2>&1 || true
}
trap terminar EXIT

# Quita los códigos de color ANSI (\e[..m) y de Minecraft (§x) que devuelve rcon-cli
rcon() { docker compose exec -T mc rcon-cli "$@" | tr -d '\r' | sed -E 's/\x1b\[[0-9;]*m//g; s/§.//g'; }

# Busca un patrón (ERE) en el log completo de mc. El log se lee entero antes de
# buscar: con pipefail, "docker compose logs | grep -q" falla al azar si grep
# termina antes de que el log acabe de escribirse (SIGPIPE).
en_log() { grep -qE "$1" <<<"$(docker compose logs mc 2>/dev/null || true)"; }

propiedad() {
  docker compose exec -T mc sh -c "grep -m1 '^$1=' /data/server.properties | cut -d= -f2-" | tr -d '\r'
}

comprobar() { # <qué> <obtenido> <esperado>
  if [ "$2" = "$3" ]; then
    echo "✔ $1: $2"
  else
    echo "::error::$1: se esperaba '$3' y se obtuvo '$2'"
    fallos=$((fallos + 1))
  fi
}

esperar_arranque() {
  local i
  for i in $(seq 1 120); do
    if en_log 'Done \('; then
      echo "✔ Paper listo en ~$((i * 3)) s"
      return 0
    fi
    # Con restart: unless-stopped, un fallo no deja el contenedor parado sino
    # reiniciándose en bucle: cualquier reinicio durante el arranque es un fallo
    if [ "$(docker inspect -f '{{.RestartCount}}' "$(docker compose ps -aq mc)")" -gt 0 ] \
      || [ "$(docker compose ps -a --format '{{.State}}' mc)" = "exited" ]; then
      echo "::error::El server falló al arrancar (el contenedor se detuvo o se reinició)"
      return 1
    fi
    sleep 3
  done
  echo "::error::Paper no terminó de arrancar en 6 minutos"
  return 1
}

semilla() { rcon seed | grep -oE '\[-?[0-9]+\]'; }

echo "== 1. Primer arranque (descarga Paper y genera el mundo) =="
docker compose up -d mc
esperar_arranque

echo "== 2. Configuración aplicada =="
# minecraft:list porque EssentialsX reemplaza "list" con su propio formato
comprobar "RCON responde" "$(rcon minecraft:list | grep -oE 'max of [0-9]+')" "max of 20"
# Server abierto (ADR-010, #85): sin whitelist y con launchers no oficiales
comprobar "white-list" "$(propiedad white-list)" "false"
comprobar "enforce-whitelist" "$(propiedad enforce-whitelist)" "false"
comprobar "online-mode" "$(propiedad online-mode)" "false"
comprobar "enforce-secure-profile" "$(propiedad enforce-secure-profile)" "false"
# El .env de la CI trae WHITELIST y OPS, como uno viejo: no deben llegar al server (#87)
comprobar "sin OPs aunque el .env tenga OPS (#87)" "$(docker compose exec -T mc cat /data/ops.json | tr -d ' \n')" "[]"
comprobar "difficulty" "$(propiedad difficulty)" "hard"
comprobar "gamemode" "$(propiedad gamemode)" "survival"
comprobar "view-distance" "$(propiedad view-distance)" "10"
comprobar "simulation-distance" "$(propiedad simulation-distance)" "8"
comprobar "spawn-protection" "$(propiedad spawn-protection)" "0"
comprobar "max-players" "$(propiedad max-players)" "20"
# Ícono de la lista de servidores (#72): la imagen lo copia a data/; el PNG debe medir 64x64
comprobar "ícono del server en 64x64 (#72)" \
  "$(docker compose exec -T mc od -An -tu1 -j16 -N8 /data/server-icon.png 2>/dev/null | tr -s ' ' | sed 's/^ //')" "0 0 0 64 0 0 0 64"
# En 26.3 el PvP es también una regla de juego, y es la que manda
comprobar "regla de juego pvp (#11)" "$(rcon gamerule pvp | grep -oE '(true|false)$')" "true"
comprobar "puertos publicados en el host (ADR-006)" "$(docker port "$(docker compose ps -q mc)")" ""
if en_log 'Error occurred while enabling|Could not load .plugins/'; then
  echo "::error::Algún plugin no cargó (ver el log)"
  fallos=$((fallos + 1))
else
  echo "✔ Ningún plugin con errores de carga"
fi
# Plugins esenciales (#8)
plugins=$(rcon plugins)
for p in Essentials EssentialsSpawn LuckPerms CoreProtect GriefPrevention ViaVersion Chunky Vault QuickShop-Hikari; do
  if grep -qw "$p" <<<"$plugins"; then
    echo "✔ Plugin cargado: $p"
  else
    echo "::error::Falta el plugin $p. Lista recibida: $(tr '\n' ' ' <<<"$plugins")"
    fallos=$((fallos + 1))
  fi
done
# spark responde de forma asíncrona (su salida no llega por RCON): se comprueba en el log
if en_log 'bundles the spark profiler'; then
  echo "✔ spark disponible, incluido en Paper (RF-07)"
else
  echo "::error::No se encontró spark en el log de arranque (RF-07)"
  fallos=$((fallos + 1))
fi
# Ajustes de Paper aplicados por los parches de config/patches/ (#34)
paper=$(docker compose exec -T mc cat /data/config/paper-world-defaults.yml)
valor_paper() { yq "$1" <<<"$paper"; }
comprobar "anti-xray (RF-29)" "$(valor_paper '.anticheat."anti-xray".enabled')" "true"
comprobar "optimize-explosions" "$(valor_paper '.environment."optimize-explosions"')" "true"
comprobar "max-entity-collisions" "$(valor_paper '.collisions."max-entity-collisions"')" "2"
comprobar "límite de flechas por chunk" "$(valor_paper '.chunks."entity-per-chunk-save-limit".arrow')" "16"
comprobar "perlas de ender sin límite (cámaras de perlas)" "$(valor_paper '.chunks."entity-per-chunk-save-limit".ender_pearl')" "-1"
comprobar "prevent-moving-into-unloaded-chunks" "$(valor_paper '.chunks."prevent-moving-into-unloaded-chunks"')" "true"
# Proxy Protocol (#48, ADR-006). El healthcheck de la imagen se conecta con cabecera
# PROXY: si el contenedor queda "healthy", Paper acepta las conexiones del túnel
comprobar "proxy-protocol en paper-global.yml" "$(docker compose exec -T mc cat /data/config/paper-global.yml | yq '.proxies."proxy-protocol"')" "true"
for _ in $(seq 1 30); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q mc)")" = "healthy" ] && break
  sleep 3
done
comprobar "acepta conexiones con cabecera PROXY (healthcheck)" "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q mc)")" "healthy"
# Y una conexión directa, sin cabecera, debe fallar. Primero se confirma que mc-monitor
# existe, para que un "comando no encontrado" no pase por un rechazo
if ! docker compose exec -T mc sh -c 'command -v mc-monitor' >/dev/null 2>&1; then
  directa="no comprobable (falta mc-monitor)"
elif timeout 20 docker compose exec -T mc mc-monitor status --host localhost --port 25565 >/dev/null 2>&1; then
  directa="aceptada"
else
  directa="rechazada"
fi
comprobar "conexión directa sin cabecera PROXY" "$directa" "rechazada"

# RCON_CMDS_STARTUP se ejecuta unos segundos después de "Done": se reintenta
regla_dormir() { rcon gamerule players_sleeping_percentage | grep -oE '[0-9]+$' || true; }
for _ in 1 2 3 4 5 6; do [ "$(regla_dormir)" = "30" ] && break; sleep 2; done
comprobar "regla players_sleeping_percentage (#11)" "$(regla_dormir)" "30"
# Rangos de LuckPerms (#37), creados por RCON_CMDS_STARTUP. LuckPerms responde de forma
# asíncrona (su salida no llega por RCON), así que se exporta su configuración a un
# archivo y se lee. Se reintenta hasta que los comandos de arranque hayan terminado
lp_json=""
for i in $(seq 1 10); do
  rcon lp export "prueba-$i" >/dev/null
  sleep 3
  if lp_json=$(docker compose exec -T mc cat "/data/plugins/LuckPerms/prueba-$i.json.gz" 2>/dev/null | gunzip 2>/dev/null) \
    && [ "$(jq -r '[.groups.admin.nodes[]? | select(.key == "*")] | length' <<<"$lp_json" 2>/dev/null || echo 0)" -gt 0 ]; then
    break
  fi
  lp_json=""
done
echo "Exportación de LuckPerms (rango mod): $(jq -c '.groups.mod' <<<"$lp_json" 2>/dev/null | cut -c1-300)"
for g in default mod admin; do
  comprobar "rango de LuckPerms: $g" "$(jq -r --arg g "$g" '.groups | has($g)' <<<"$lp_json" 2>/dev/null)" "true"
done
permiso() { # <grupo> <permiso>: valor del permiso en el grupo, o "false" si no lo tiene
  jq -r --arg g "$1" --arg p "$2" \
    '[.groups[$g].nodes[]? | select(.key == $p) | .value] | if length > 0 then (.[0] | tostring) else "false" end' \
    <<<"$lp_json" 2>/dev/null
}
comprobar "mod hereda de jugador" "$(permiso mod group.default)" "true"
comprobar "jugador puede /home" "$(permiso default essentials.home)" "true"
comprobar "jugador puede /tpa" "$(permiso default essentials.tpa)" "true"
comprobar "jugador puede /spawn" "$(permiso default essentials.spawn)" "true"
comprobar "jugador puede /back al lugar de su muerte (#11)" "$(permiso default essentials.back.ondeath)" "true"
comprobar "mod puede revertir con CoreProtect" "$(permiso mod coreprotect.rollback)" "true"
comprobar "jugador NO puede revertir con CoreProtect" "$(permiso default coreprotect.rollback)" "false"
comprobar "admin tiene todos los permisos" "$(permiso admin '*')" "true"
comprobar "jugador puede /pay (#12)" "$(permiso default essentials.pay)" "true"
comprobar "jugador puede crear tiendas de venta (#12)" "$(permiso default quickshop.create.sell)" "true"
comprobar "jugador NO puede crear tiendas de admin" "$(permiso default quickshop.create.admin)" "false"
# Economía (#12): EssentialsX debe registrarse como proveedor de Vault, que usa QuickShop
echo "Vault: $(rcon vault-info 2>/dev/null | tr '\n' ' ' | cut -c1-200)"
if grep -qi 'essentials' <<<"$(rcon vault-info 2>/dev/null)"; then
  echo "✔ Economía de EssentialsX registrada en Vault"
else
  echo "::error::La economía de EssentialsX no aparece en Vault (vault-info)"
  fallos=$((fallos + 1))
fi

# Pausa nativa (#15). En la CI PAUSE_WHEN_EMPTY_SECONDS es corto: se espera a que el
# server vacío se pause, y lo que sigue (RCON, Chunky, backups) se prueba ya en pausa
comprobar "pause-when-empty-seconds" "$(propiedad pause-when-empty-seconds)" "20"
for _ in $(seq 1 40); do en_log 'pausing' && break; sleep 3; done
if en_log 'pausing'; then
  echo "✔ El server vacío se pausa: $(grep -m1 -oE '[^]]*pausing.*' <<<"$(docker compose logs mc 2>/dev/null)" | sed 's/^: //' | cut -c1-100)"
else
  echo "::error::El server vacío no se pausó"
  fallos=$((fallos + 1))
fi
comprobar "RCON responde con el server pausado" "$(rcon minecraft:list | grep -oE 'max of [0-9]+')" "max of 20"

# Pregeneración con Chunky (#13): un radio pequeño con el server vacío (y pausado), como
# cuando se lanza sin nadie jugando, y debe terminar
for c in "chunky world world" "chunky spawn" "chunky radius 64" "chunky start"; do rcon "$c" >/dev/null; done
for _ in $(seq 1 40); do en_log 'Task finished for' && break; sleep 3; done
if en_log 'Task finished for'; then
  echo "✔ Chunky pregenera con el server vacío: $(grep -m1 -oE 'Task finished for.*' <<<"$(docker compose logs mc 2>/dev/null)" | cut -c1-120)"
else
  echo "::error::Chunky no terminó la pregeneración de prueba en 2 minutos"
  grep -iE 'chunky|pausing|empty' <<<"$(docker compose logs mc 2>/dev/null)" | tail -8 || true
  fallos=$((fallos + 1))
fi

semilla_inicial=$(semilla)
echo "Semilla del mundo de prueba: $semilla_inicial"
echo "PvP de GriefPrevention por defecto (antes del parche): $(docker compose exec -T mc cat /data/plugins/GriefPreventionData/config.yml | yq -o=json -I=0 '.GriefPrevention.PvP' || true)"

echo "== 3. Apagado limpio (RF-13) =="
docker compose stop mc
comprobar "código de salida al apagar" "$(docker inspect -f '{{.State.ExitCode}}' "$(docker compose ps -aq mc)")" "0"
if en_log 'Saving chunks for level|All dimensions are saved'; then
  echo "✔ El mundo se guardó al apagar"
else
  echo "::error::No se ve el guardado del mundo en el log de apagado"
  fallos=$((fallos + 1))
fi

echo "== 4. Recrear el contenedor conserva el mundo (RF-22) =="
docker compose rm -f mc >/dev/null
docker compose up -d mc
esperar_arranque
comprobar "misma semilla tras recrear el contenedor" "$(semilla)" "$semilla_inicial"

# PvP de GriefPrevention (#38). Su config la crea el plugin en el primer arranque, así
# que el parche de config/patches/ se aplica a partir del segundo: se comprueba aquí
gp=$(docker compose exec -T mc cat /data/plugins/GriefPreventionData/config.yml)
valor_gp() { yq "$1" <<<"$gp"; }
comprobar "PvP: sin protección de novatos" "$(valor_gp '.GriefPrevention.PvP.ProtectFreshSpawns')" "false"
comprobar "PvP: sin castigo por desconectarse en combate" "$(valor_gp '.GriefPrevention.PvP.PunishLogout')" "false"
comprobar "PvP: sin comandos bloqueados en combate" "$(valor_gp '.GriefPrevention.PvP.BlockedSlashCommands')" ""
comprobar "PvP: permitido en claims de jugadores" "$(valor_gp '.GriefPrevention.PvP.ProtectPlayersInLandClaims.PlayerOwnedClaims')" "false"
comprobar "PvP: spawn seguro (claims de admin)" "$(valor_gp '.GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeClaims')" "true"
# Saldo inicial de EssentialsX (#12): otro parche que actúa desde el segundo arranque
comprobar "saldo inicial de la economía (#12)" "$(docker compose exec -T mc cat /data/plugins/Essentials/config.yml | yq '."starting-balance"')" "100"

echo "== 5. Backup y restauración (RF-14, RF-16, RNF-04) =="
# Una sola copia (#64): el backup debe borrar la copia anterior. Como root, igual que
# si la crease Docker
copia_vieja=backups/world-20000101-000000.tar.zst
sudo mkdir -p backups
sudo touch "$copia_vieja"
# Backup único: con BACKUP_INTERVAL=0 el contenedor hace una copia y termina
if ! salida_backup=$(docker compose run --rm -e BACKUP_INTERVAL=0 -e INITIAL_DELAY=0 backup 2>&1); then
  echo "::group::Log del backup"; echo "$salida_backup" | tail -30; echo "::endgroup::"
fi
automaticas=$(find backups -maxdepth 1 -type f -name 'world-*' | sort)
comprobar "copias automáticas tras el backup (#64)" "$(grep -c . <<<"$automaticas" || true)" "1"
comprobar "la copia anterior se reemplaza (#64)" "$([ -e "$copia_vieja" ] && echo sigue || echo borrada)" "borrada"
copia=$(tail -1 <<<"$automaticas")
[ "$copia" != "$copia_vieja" ] || copia=""
# La restauración de docs/BACKUPS.md usa latest.tar.zst
comprobar "latest.tar.zst apunta a la copia nueva" "$(readlink backups/latest.tar.zst)" "${copia##*/}"
if [ -z "$copia" ]; then
  echo "::error::No se creó ningún backup en ./backups"
  echo "$salida_backup" | tail -15
  fallos=$((fallos + 1))
else
  echo "✔ Backup creado: $copia ($(du -h "$copia" | cut -f1)) · contenido de backups/: $(ls backups | tr '\n' ' ')"
  inicio=$(date +%s)
  # Restauración completa, como en docs/BACKUPS.md: se aparta data/ y se extrae la copia
  docker compose stop mc
  sudo mv data data.antes-de-restaurar
  mkdir data
  sudo tar -xf "$copia" -C data
  docker compose up -d --force-recreate mc
  esperar_arranque
  comprobar "misma semilla tras restaurar el backup" "$(semilla)" "$semilla_inicial"
  echo "Restauración completa en $(($(date +%s) - inicio)) s (RNF-04: ≤ 30 min)"
fi

echo "== Diagnóstico (informativo) =="
grep -m1 -oE 'running Paper version .*' <<<"$(docker compose logs mc 2>/dev/null)" || true

if [ "$fallos" -gt 0 ]; then
  echo "::error::$fallos comprobaciones fallaron"
  exit 1
fi
echo "✔ Prueba de arranque superada"
