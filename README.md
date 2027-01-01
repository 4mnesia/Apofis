# Apofis

[![CI](https://github.com/4mnesia/Apofis/actions/workflows/ci.yml/badge.svg)](https://github.com/4mnesia/Apofis/actions/workflows/ci.yml)

Servidor de Minecraft Java (Paper) para una comunidad de 5–15 jugadores, desplegado con Docker en una PC Linux.

> **Listo para desplegar.** Paper 26.3 con 6 plugins, túnel de playit, backups automáticos y CLI de administración, todo probado en la CI en cada cambio. Lo que queda (probar con jugadores reales y la copia remota de backups) está en los [issues](https://github.com/4mnesia/Apofis/issues) y en el [tablero](https://github.com/users/4mnesia/projects/4).

- [docs/REQUISITOS.md](docs/REQUISITOS.md): qué se construye y por qué
- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): cómo se construye (servicios, datos, despliegue, decisiones)
- [docs/CONFIGURACION.md](docs/CONFIGURACION.md): valores base del server, Paper y plugins
- [docs/PLAYIT.md](docs/PLAYIT.md): cómo configurar el túnel por el que entran los jugadores
- [docs/BACKUPS.md](docs/BACKUPS.md): backups automáticos y cómo restaurar
- [docs/ACTUALIZACIONES.md](docs/ACTUALIZACIONES.md): cómo llegan las builds nuevas de Paper y las demás actualizaciones
- [docs/REGLAS.md](docs/REGLAS.md): normas y comandos para los jugadores (borrador)
- [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md): cómo ponerlo en marcha en la PC del server, sin tocar el server que ya existe
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md): cómo trabajamos (trunk-based, ramas, PRs)
- [CLAUDE.md](CLAUDE.md): contexto y reglas para trabajar con IA

## Ponerlo en marcha

Sigue [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md), que empieza con un instalador de un solo comando: revisar la PC, Docker, la clave SSH para la CLI, clonar, configurar `.env` y `secrets/`, primer arranque y seguridad mínima. La guía respeta el otro server de Minecraft que ya hay en esa PC.

El server no publica ningún puerto: los jugadores entran por el túnel de playit ([docs/PLAYIT.md](docs/PLAYIT.md)).

## Uso diario: la CLI `apofis` (desde tu PC con Windows o Linux, o en el propio server)

| Comando | Qué hace |
|---|---|
| `apofis` | **Menú interactivo** con la botella en la portada: servidor, jugadores, mundo y backups, y red. Solo opera; la configuración sigue yendo por PR |
| `apofis start` | Despierta la PC si está apagada (Wake-on-LAN, si configuraste la MAC), levanta el stack y espera a que Paper esté listo |
| `apofis stop` | Avisa en el chat (30 s, ajustable con `--aviso`), hace un backup final, **lo copia a tu PC** y apaga el server. Con `--apagar-pc` apaga también la PC |
| `apofis restart` | Avisa en el chat (30 s, ajustable con `--aviso`) y reinicia el server |
| `apofis status` | Estado, jugadores, TPS, RAM, tamaño del mundo, disco libre, último backup y túnel |
| `apofis console` | Terminal del server: el log en vivo y, debajo, tus comandos (sin `/`). Sal con `exit` o Ctrl+C; el server sigue encendido |
| `apofis logs` | Logs del server en vivo |
| `apofis backup` | Backup manual inmediato en el server |
| `apofis actualizar` | Trae lo último de `main` al server y lo aplica, con una copia del mundo antes. Lo hace solo cada madrugada si no hay nadie jugando ([docs/ACTUALIZACIONES.md](docs/ACTUALIZACIONES.md)) |
| `apofis backups` | Copia a tu PC el último backup del server (se guarda solo uno, que reemplaza al anterior) |
| `apofis wake` | Solo enciende la PC (Wake-on-LAN) |
| `apofis pregenerar` | Pregenera el centro del mapa con Chunky: radio 3000 alrededor del spawn y su parte del Nether (`--radio N`, `--pausar`, `--continuar`). Lánzalo sin nadie jugando; el progreso sale en `apofis logs` |

**Configurarla (una vez).** Necesitas Python 3.10 o posterior y el cliente OpenSSH; Windows 10/11 trae OpenSSH, y Linux suele traer los dos.

1. Entra por SSH con clave a la PC del server, sin contraseña ([DESPLIEGUE.md, paso 3](docs/DESPLIEGUE.md)).
2. Copia `scripts/apofis.config.example.json` a `~/.apofis.json` (en Windows, `%USERPROFILE%\.apofis.json`) y rellena la IP, tu usuario de Ubuntu y la ruta del repo en el server. `Mac` es opcional (Wake-on-LAN); `CarpetaBackups` es dónde se guardan las copias en tu PC.
3. Crea el comando `apofis`, desde la carpeta del repo en tu PC:

   | Sistema | Cómo |
   |---|---|
   | **Linux / macOS** | `mkdir -p ~/.local/bin && ln -sf "$PWD/scripts/apofis" ~/.local/bin/apofis` (con `~/.local/bin` en el `PATH`) |
   | **Windows** (PowerShell) | `$p = [Environment]::GetEnvironmentVariable('Path','User'); [Environment]::SetEnvironmentVariable('Path', "$p;$PWD\scripts", 'User')`, y abre una terminal nueva |

   Sin instalar nada también funciona: `python scripts/apofis.py status`.

**En la propia PC del server** funciona igual y sin configurar nada: el instalador crea el comando `apofis`, y la CLI usa Docker directamente en lugar de SSH. Ahí no aplican `apofis backups` ni `apofis wake`, que son para tu PC.

**Otras operaciones (en la PC del server, desde la carpeta del repo):**

| Operación | Cómo |
|---|---|
| Actualizar a lo último de `main` | Solo, cada madrugada. Al momento: `apofis actualizar` |
| Restaurar un backup | [docs/BACKUPS.md](docs/BACKUPS.md) |
| Dar rango de mod a alguien | `apofis console` → `lp user <nombre> parent add mod` |
| Expulsar o banear a alguien | Menú `apofis` → Jugadores, o `apofis console` → `kick <nombre>` / `ban <nombre>`. No uses `ban-ip`: sin Proxy Protocol, todos los jugadores llegan con la misma IP |
