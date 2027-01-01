# Despliegue — Apofis

Guía para poner Apofis en marcha en la PC con Ubuntu Server. Se sigue una vez; después el día a día es con la CLI `apofis` ([README](../README.md)).

## 0. Convivencia con el server que ya existe

Esa PC ya tiene otro server de Minecraft, que **no se toca**. Apofis está diseñado para convivir con él:

| Recurso | Cómo se evita el choque |
|---|---|
| Carpeta | Apofis vive en su propia carpeta (`~/apofis`). No entres en la del otro server ni la muevas |
| Puertos | Apofis **no publica ningún puerto** (ADR-006): ni el 25565 ni RCON. Los jugadores entran por el túnel |
| Procesos | Apofis son contenedores propios (`apofis-mc-1`, `apofis-backup-1`, `apofis-tunnel-1`). No pares ni reinicies nada que no empiece por `apofis-` |
| RAM y CPU | **Es lo único que comparten.** Revisa el paso 1 antes de elegir `MEMORY` |
| Firewall | Si activas `ufw` (paso 7), primero comprueba qué puertos usa el otro server, o lo dejarías sin jugadores |

## Camino rápido: el instalador

En la consola de la PC del server (con teclado y pantalla), entra con tu usuario y escribe:

```sh
git clone https://github.com/4mnesia/Apofis.git ~/apofis && bash ~/apofis/scripts/instalar-servidor.sh
```

Pide tu contraseña de sudo y hace por ti los pasos 1, 2 y 4 de esta guía, y la parte automática del 7:

| Hace | No hace |
|---|---|
| Muestra CPU, RAM, discos, red, IP, MAC y si la PC admite Wake-on-LAN (paso 1) | Parar, mover ni tocar el otro server |
| Instala SSH, y Docker desde el repositorio oficial si falta (paso 2) | Publicar puertos |
| Activa las actualizaciones de seguridad automáticas (paso 7) | Cambiar la configuración de SSH o el firewall: eso va a mano, después de entrar con clave (paso 7) |
| Crea `.env` (zona horaria y memoria según la RAM), la contraseña de RCON (paso 4), el comando `apofis` en el server y la actualización nocturna ([ACTUALIZACIONES.md](ACTUALIZACIONES.md)) | Poner la clave de playit ni arrancar el server |

Se puede repetir sin peligro: no reinstala Docker ni cambia un `.env` o una contraseña que ya existan. Al terminar muestra la IP para conectarte por SSH y lo que falta. Si responde `git: command not found`, instala git antes: `sudo apt-get install -y git`.

Después sigue en el paso 3 (clave SSH desde tu PC), y en el 4 solo te queda la clave de playit. Luego, los pasos 5, 6 y 7.

## 1. Revisar la PC (#2)

Comandos de solo lectura:

```sh
lsb_release -ds                                   # versión de Ubuntu
nproc && lscpu | grep 'Model name'                # núcleos y CPU
free -h                                           # RAM total y libre
lsblk -d -o NAME,SIZE,ROTA,MODEL                  # discos (ROTA=0 es SSD)
df -h ~                                           # espacio libre en tu carpeta
id -u                                             # tu UID (lo normal es 1000)
```

- **RAM:** con el otro server **encendido**, mira cuánta queda libre. Si los dos van a funcionar a la vez, `MEMORY` (paso 4) + la RAM del otro server + unos 2 GB para el sistema no debe superar la RAM total. Si no cabe, baja `MEMORY` a 4G o 5G, o no los tengas encendidos a la vez.
- **Disco:** compara con [REQUISITOS.md §6](REQUISITOS.md). El mundo no tiene borde y crece al explorar.
- **UID:** si `id -u` no es `1000`, avísame: la imagen escribe `data/` con el UID 1000 y habría que ajustarlo.

## 2. Docker (#5)

Primero comprueba si ya está instalado (puede que el otro server lo use):

```sh
docker --version && docker compose version
```

Si los dos comandos responden, **no reinstales nada**: pasa al punto 3. Si falta, instálalo desde el repositorio oficial de Docker ([instrucciones oficiales](https://docs.docker.com/engine/install/ubuntu/)):

```sh
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Después, para usar Docker sin `sudo`: `sudo usermod -aG docker $USER`, y cierra la sesión SSH y vuelve a entrar.

## 3. Clave SSH desde tu PC (para la CLI)

En **tu PC de administración** (sustituye `USUARIO` e `IP`):

| Sistema | Comandos |
|---|---|
| **Linux / macOS** | `ssh-keygen -t ed25519 -f ~/.ssh/apofis -C "apofis-admin"` y después `ssh-copy-id -i ~/.ssh/apofis.pub USUARIO@IP` |
| **Windows** (PowerShell) | `ssh-keygen -t ed25519 -f $HOME\.ssh\apofis -C "apofis-admin"` y después `type $HOME\.ssh\apofis.pub \| ssh USUARIO@IP "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"` |

El segundo comando pide tu contraseña de Ubuntu una última vez. Después añade a `~/.ssh/config` (en Windows, `$HOME\.ssh\config`; créalo si no existe):

```
Host apofis
    HostName IP
    User USUARIO
    IdentityFile ~/.ssh/apofis
```

Comprueba que entra **sin pedir contraseña**: `ssh apofis true`. En `~/.apofis.json` (ver README) pon `"Host": "apofis"`.

> La CLI se conecta sin interacción, así que la clave no puede pedir frase de paso, salvo que la cargues en un agente con `ssh-add`. En Windows eso requiere activar el servicio "OpenSSH Authentication Agent"; en Linux suele estar ya activo con la sesión gráfica. Si la clave no tiene frase de paso, protégela: es solo para esta PC y esta red.

## 4. Clonar y configurar

En la PC del server:

```sh
cd ~
git clone https://github.com/4mnesia/Apofis.git apofis
cd apofis
cp .env.example .env && nano .env          # TZ y MEMORY (paso 1); OPS vacío (ADR-010)
mkdir -p secrets && chmod 700 secrets
openssl rand -base64 24 > secrets/rcon_password && chmod 600 secrets/rcon_password
nano secrets/playit_secret_key             # la clave del agente (docs/PLAYIT.md)
chmod 600 secrets/playit_secret_key
```

El server está abierto (ADR-010): `WHITELIST` no se usa, y `OPS` se deja vacío, porque sin verificación de cuentas cualquiera podría usar el nombre de un OP. Se administra con `apofis console`.

## 5. Primer arranque

```sh
docker compose up -d
docker compose logs -f mc                  # espera a "Done" y sal con Ctrl+C
docker compose restart mc                  # solo esta vez: aplica la config de plugins
```

Desde tu PC: `apofis status`. Debe mostrar el estado `running (healthy)`, el TPS y el túnel en `running`.

## 6. Comprobaciones

- [ ] `apofis status` responde y el estado es *healthy*
- [ ] `docker compose logs tunnel` muestra que el agente conectó con playit
- [ ] A los 5 minutos aparece un backup: `ls backups/`
- [ ] Un amigo **fuera de casa** entra con la dirección del túnel (#7)
- [ ] El otro server sigue funcionando igual que antes
- [ ] Las pruebas en el juego de #39 (claims, homes, rollback, PvP, cliente 26.4.1)

## 7. Seguridad y disco (#4, #84)

Hazlo **después** de comprobar que entras con la clave (`ssh apofis true`), para no quedarte fuera. Un solo comando, que se puede repetir sin peligro:

```sh
ssh -t apofis "sudo bash ~/apofis/scripts/asegurar-servidor.sh"    # desde tu PC; pide tu contraseña de sudo
```

| Paso | Qué hace |
|---|---|
| **Disco** | Amplía `/` con todo el espacio libre del grupo LVM, en caliente (`lvextend -r`). El instalador de Ubuntu deja la mitad del disco sin asignar. El disco de 1 TB no se toca |
| **SSH** | Solo claves y sin entrar como root (`/etc/ssh/sshd_config.d/10-apofis.conf`). Va antes que `50-cloud-init.conf`, que dejaba la contraseña activa. Si tu usuario no tiene ninguna clave autorizada, no lo cambia |
| **Firewall** (`ufw`) | Entrante cerrado, salvo el SSH desde tu red, el 25565 desde tu red (para el otro server) y todo lo que llega por Tailscale. Apofis no necesita reglas: no publica puertos y el túnel sale hacia playit. Lo que solo escucha en `127.0.0.1` no se ve afectado |
| **fail2ban** | Bloquea temporalmente las IP que fuerzan el SSH. Nunca bloquea tu red ni Tailscale |

Al terminar, comprueba desde tu PC que `ssh apofis true` sigue entrando. Si no entraras, en la PC del server con teclado y pantalla: `sudo ufw disable`.

**Queda a mano:** reservar la IP de la PC del server en el router (DHCP estático), para que no cambie.

**Otras PCs o celulares** que entraban por SSH con contraseña necesitan una clave (paso 3). Los usuarios del grupo `equipo` ya entraban solo con clave.
