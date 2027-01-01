#!/usr/bin/env bash
# Instalador de Apofis para la PC con Ubuntu (#62; sirve a #2, #4 y #5).
# Guía completa y pasos manuales: docs/DESPLIEGUE.md
#
# Uso, en la consola de la PC del server, con tu usuario (no con sudo):
#   git clone https://github.com/4mnesia/Apofis.git ~/apofis && bash ~/apofis/scripts/instalar-servidor.sh
#
# Pide la contraseña de sudo cuando la necesita y se puede repetir sin peligro.
# No toca el otro server de Minecraft: no para contenedores, no publica puertos y no
# cambia la configuración de SSH ni el firewall (DESPLIEGUE.md §7, a mano y después).
set -euo pipefail

DIR=$(cd "$(dirname "$0")/.." && pwd)
YO=$(id -un)
RELOGIN=false

paso() { printf '\n== %s\n' "$*"; }
aviso() { printf '   AVISO: %s\n' "$*"; }
instalar() { sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$@" >/dev/null; }
# En un contenedor o una PC sin systemd no hay servicios que activar
con_systemd() { [ -d /run/systemd/system ]; }
trap 'echo "Falló la línea $LINENO. Vuelve a ejecutar el script; si se repite, pasa el mensaje de error a quien te ayuda." >&2' ERR

if [ "$(id -u)" -eq 0 ]; then
  echo "Ejecútalo con tu usuario, sin sudo: el script pide la contraseña cuando la necesita." >&2
  exit 1
fi
# shellcheck source=/dev/null
. /etc/os-release
if [ "${ID:-}" != ubuntu ]; then
  echo "Este instalador es para Ubuntu (encontrado: ${PRETTY_NAME:-desconocido})." >&2
  exit 1
fi

IFACE=$(ip route show default 2>/dev/null | awk '{print $5; exit}')
if [ -z "$IFACE" ]; then
  echo "La PC no tiene conexión de red. Conecta el cable de red y vuelve a ejecutar el script." >&2
  exit 1
fi

echo "Instalador de Apofis en $DIR. Te pedirá la contraseña de $YO para sudo."
sudo -v

paso "1/5 Paquetes base"
sudo apt-get update -q >/dev/null
instalar ca-certificates curl git openssl ethtool openssh-server
if con_systemd; then sudo systemctl enable --now ssh >/dev/null 2>&1 || aviso "No se pudo activar SSH"; fi
echo "   SSH, git, curl y ethtool listos"

paso "2/5 La PC (#2)"
CPU=$(lscpu 2>/dev/null | awk -F': *' '/^Model name/ {print $2; exit}' || true)
echo "   Sistema:  ${PRETTY_NAME}"
echo "   CPU:      ${CPU:-desconocida} · $(nproc) hilos"
RAM_GB=$(awk '/^MemTotal/ {printf "%d", $2 / 1048576 + 0.5}' /proc/meminfo)
awk '/^MemTotal/ {t=$2} /^MemAvailable/ {a=$2}
     END {printf "   RAM:      %.1f GB en total, %.1f GB disponibles ahora\n", t/1048576, a/1048576}' /proc/meminfo
lsblk -d -n -e 1,7,11 -o NAME,SIZE,ROTA,MODEL 2>/dev/null | while read -r nombre tam rota modelo; do
  tipo=HDD; [ "$rota" = 0 ] && tipo=SSD
  echo "   Disco:    $nombre $tam $tipo ${modelo:-}"
done || true
df -h "$DIR" | awk 'NR==2 {print "   Libre:    " $4 " en " $6}'
IP=$(ip -4 -o addr show "$IFACE" | awk '{print $4; exit}' | cut -d/ -f1)
MAC=$(cat "/sys/class/net/$IFACE/address")
TIPO=cable; [ -d "/sys/class/net/$IFACE/wireless" ] && TIPO=Wi-Fi
echo "   Red:      $IFACE por $TIPO · IP $IP · MAC $MAC"
WOL_SOPORTE=$(sudo ethtool "$IFACE" 2>/dev/null | sed -n 's/^[[:space:]]*Supports Wake-on: *//p' || true)
if [[ "$WOL_SOPORTE" == *g* ]]; then
  echo "   Wake-on-LAN: lo admite (se configura en #14)"
else
  echo "   Wake-on-LAN: no lo admite o no se pudo comprobar"
fi
[ "$TIPO" = cable ] || aviso "Va por Wi-Fi: con cable el ping es más estable y funciona Wake-on-LAN"
[ "$(id -u)" = 1000 ] || aviso "Tu UID es $(id -u), no 1000: avisa antes del primer arranque (DESPLIEGUE.md §1)"
if ss -tln 2>/dev/null | grep -q ':25565 '; then
  echo "   El puerto 25565 ya está en uso (tu otro server): no hay choque, Apofis no publica puertos"
fi

paso "3/5 Docker (#5)"
if command -v docker >/dev/null 2>&1; then
  if ! docker compose version >/dev/null 2>&1; then
    aviso "Hay un Docker instalado sin el plugin de Compose (¿instalado con snap?). No lo toco:"
    aviso "revisa DESPLIEGUE.md §2 y vuelve a ejecutar el script."
    exit 1
  fi
  echo "   Ya estaba instalado, no se reinstala: $(docker --version)"
else
  # Repositorio oficial de Docker (https://docs.docker.com/engine/install/ubuntu/)
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${UBUNTU_CODENAME:-$VERSION_CODENAME} stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -q >/dev/null
  instalar docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  echo "   Instalado: $(docker --version)"
fi
if con_systemd && systemctl cat docker.service >/dev/null 2>&1; then
  if sudo systemctl enable --now docker >/dev/null 2>&1; then
    echo "   Docker arranca solo al encender la PC"
  else
    aviso "No se pudo activar el arranque automático de Docker"
  fi
fi
getent group docker >/dev/null || sudo groupadd docker
if ! id -nG "$YO" | tr ' ' '\n' | grep -qx docker; then
  sudo usermod -aG docker "$YO"
  RELOGIN=true
fi
echo "   $YO puede usar Docker sin sudo"

paso "4/5 Actualizaciones de seguridad automáticas (#4)"
instalar unattended-upgrades
echo 'unattended-upgrades unattended-upgrades/enable_auto_updates boolean true' | sudo debconf-set-selections
sudo DEBIAN_FRONTEND=noninteractive dpkg-reconfigure -f noninteractive unattended-upgrades >/dev/null 2>&1 || true
if apt-config dump APT::Periodic::Unattended-Upgrade | grep -q '"1"'; then
  echo "   Activas: Ubuntu instala solo los parches de seguridad (sin reiniciar)"
else
  aviso "No se pudieron activar; hazlo a mano (DESPLIEGUE.md §7)"
fi

paso "5/5 Configuración de Apofis"
cd "$DIR"
if [ -f .env ]; then
  echo "   .env ya existe: no se cambia"
else
  cp .env.example .env
  ZONA=$(timedatectl show -p Timezone --value 2>/dev/null || true)
  [ -n "$ZONA" ] && sed -i "s|^TZ=.*|TZ=$ZONA|" .env
  # Memoria según la RAM total (CONFIGURACION §2): heap y heap + 1,5 GB para el contenedor
  if [ "$RAM_GB" -ge 14 ]; then MEM=6; elif [ "$RAM_GB" -ge 7 ]; then MEM=5; else MEM=3; fi
  sed -i "s|^MEMORY=.*|MEMORY=${MEM}G|; s|^MEM_LIMIT=.*|MEM_LIMIT=$((MEM * 1024 + 1536))m|" .env
  echo "   .env creado: zona horaria ${ZONA:-UTC}, ${MEM} GB para Minecraft"
  [ "$MEM" -ge 5 ] || aviso "Con ${RAM_GB} GB de RAM la PC está por debajo del mínimo (REQUISITOS §6)"
fi
mkdir -p secrets
chmod 700 secrets
if [ -s secrets/rcon_password ]; then
  echo "   La contraseña de RCON ya existe: no se cambia"
else
  (umask 077 && openssl rand -base64 24 > secrets/rcon_password)
  echo "   Contraseña de RCON generada en secrets/rcon_password"
fi
# Comando apofis en el server (#70). Ubuntu añade ~/.local/bin al PATH al iniciar sesión
mkdir -p "$HOME/.local/bin"
ln -sf "$DIR/scripts/apofis" "$HOME/.local/bin/apofis"
echo "   Comando apofis disponible en el server (desde la próxima sesión)"
# Actualización nocturna (#80, ADR-009): 08:00 UTC, las 05:00 en Chile en verano. Solo
# reinicia si no hay nadie jugando; la salida va al journal
tarea="0 8 * * * \"$DIR/scripts/apofis\" actualizar --solo-sin-jugadores 2>&1 | logger -t apofis-actualizar"
(crontab -l 2>/dev/null | grep -v 'apofis-actualizar' || true; echo "$tarea") | crontab -
echo "   Actualización nocturna programada (ver: journalctl -t apofis-actualizar)"

paso "Listo"
echo "   Para seguir desde tu PC, conéctate con:  ssh $YO@$IP"
echo
echo "   Falta:"
if [ "$RELOGIN" = true ]; then
  echo "   - Cerrar sesión y volver a entrar, para usar Docker sin sudo"
fi
[ -s secrets/playit_secret_key ] || echo "   - La clave del agente de playit en secrets/playit_secret_key (docs/PLAYIT.md)"
echo "   - La clave SSH de tu PC y la seguridad de SSH y firewall (DESPLIEGUE.md §3 y §7)"
echo "   - Reservar la IP $IP en el router para la MAC $MAC, así no cambia"
echo "   - Revisar MEMORY en .env si el otro server va a estar encendido a la vez (DESPLIEGUE.md §1)"
