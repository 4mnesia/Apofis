#!/usr/bin/env bash
# Seguridad y disco de la PC del server (#4, #84). Guía: docs/DESPLIEGUE.md §7
#
# Uso, en la PC del server desde la carpeta del repo (o desde tu PC: ssh -t apofis ...):
#   sudo bash scripts/asegurar-servidor.sh
#
# Se puede repetir sin peligro. Para no dejarte fuera, comprueba que tu usuario tenga una
# clave SSH antes de quitar las contraseñas, y abre el SSH desde tu red antes de activar el
# firewall. No toca el otro server de Minecraft ni el disco de 1 TB.
set -euo pipefail

paso() { printf '\n== %s\n' "$*"; }
aviso() { printf '   AVISO: %s\n' "$*"; }
trap 'echo "Falló la línea $LINENO. Nada queda a medias: vuelve a ejecutar el script o pasa el error a quien te ayuda." >&2' ERR

if [ "$(id -u)" -ne 0 ] || [ -z "${SUDO_USER:-}" ] || [ "$SUDO_USER" = root ]; then
  echo "Ejecútalo con sudo desde tu usuario: sudo bash scripts/asegurar-servidor.sh" >&2
  exit 1
fi
USUARIO=$SUDO_USER
CASA=$(getent passwd "$USUARIO" | cut -d: -f6)
IFACE=$(ip route show default | awk '{print $5; exit}')
RED=$(ip route show dev "$IFACE" scope link proto kernel | awk '{print $1; exit}')

paso "1/4 Disco: usar todo el espacio del sistema (#84)"
RAIZ=$(findmnt -no SOURCE /)
if lvs "$RAIZ" >/dev/null 2>&1; then
  GRUPO=$(lvs --noheadings -o vg_name "$RAIZ" | tr -d ' ')
  LIBRE=$(vgs --noheadings --units b --nosuffix -o vg_free "$GRUPO" | tr -d ' ')
  if [ "$LIBRE" -gt $((1024 * 1024 * 1024)) ]; then
    echo "   Antes: $(df -h / | awk 'NR==2 {print $2 " en total, " $4 " libres"}')"
    # -r amplía también el sistema de archivos, en caliente y sin apagar nada
    lvextend -q -r -l +100%FREE "$RAIZ" >/dev/null
    echo "   Ahora: $(df -h / | awk 'NR==2 {print $2 " en total, " $4 " libres"}')"
  else
    echo "   Ya usa todo el grupo LVM $GRUPO: $(df -h / | awk 'NR==2 {print $2 " en total, " $4 " libres"}')"
  fi
else
  aviso "/ no está en LVM: no se amplía nada"
fi

paso "2/4 SSH solo con clave (#4)"
if ! grep -qE '^(ssh-|ecdsa-|sk-)' "$CASA/.ssh/authorized_keys" 2>/dev/null; then
  aviso "$USUARIO no tiene ninguna clave en $CASA/.ssh/authorized_keys: no se quitan las"
  aviso "contraseñas, porque te quedarías fuera. Añade tu clave (DESPLIEGUE.md §3) y repite."
else
  # 10-: va antes que 50-cloud-init.conf, y en sshd manda el primer valor que se lee
  cat > /etc/ssh/sshd_config.d/10-apofis.conf <<'EOF'
# Apofis (#4): solo claves SSH y sin entrar como root. Lo escribe scripts/asegurar-servidor.sh
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
EOF
  if ! sshd -t; then
    rm -f /etc/ssh/sshd_config.d/10-apofis.conf
    echo "La configuración de SSH no es válida; se deshizo el cambio." >&2
    exit 1
  fi
  systemctl reload ssh 2>/dev/null || systemctl restart ssh
  efectivo=$(sshd -T -C "user=$USUARIO,host=prueba,addr=${RED%/*}" | grep -E '^(passwordauthentication|pubkeyauthentication|permitrootlogin) ' | tr '\n' ' ')
  echo "   Activo: $efectivo"
fi

paso "3/4 Firewall: solo SSH desde tu red y Tailscale (#4)"
command -v ufw >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q ufw >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw allow from "$RED" to any port 22 proto tcp comment 'SSH desde la LAN (Apofis)' >/dev/null
# El otro server de Minecraft, por si alguien de casa entra directo por la LAN
ufw allow from "$RED" to any port 25565 proto tcp comment 'Otro server de Minecraft, LAN' >/dev/null
if ip link show tailscale0 >/dev/null 2>&1; then
  ufw allow in on tailscale0 comment 'Tailscale (red privada del admin)' >/dev/null
fi
ufw --force enable >/dev/null
ufw status verbose | sed 's/^/   /'
echo "   Apofis no necesita reglas: no publica puertos y el túnel sale hacia playit."

paso "4/4 fail2ban: bloquear a quien fuerce el SSH (#4)"
# python3-systemd: fail2ban lee el SSH del journal (Ubuntu ya no escribe /var/log/auth.log)
DEBIAN_FRONTEND=noninteractive apt-get install -y -q fail2ban python3-systemd >/dev/null
cat > /etc/fail2ban/jail.d/apofis.local <<EOF
# Apofis (#4): no banear nunca la LAN ni Tailscale, para no dejar fuera al admin
[DEFAULT]
ignoreip = 127.0.0.1/8 ::1 $RED 100.64.0.0/10

[sshd]
enabled = true
backend = systemd
EOF
systemctl enable -q fail2ban
systemctl restart fail2ban
sleep 2
fail2ban-client status sshd | sed 's/^/   /'

paso "Listo"
echo "   Desde tu PC, comprueba que sigues entrando: ssh apofis true"
echo "   Si no entraras, en esta PC con teclado y pantalla: sudo ufw disable"
