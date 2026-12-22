# Apofis

[![CI](https://github.com/4mnesia/Apofis/actions/workflows/ci.yml/badge.svg)](https://github.com/4mnesia/Apofis/actions/workflows/ci.yml)

Servidor de Minecraft Java (Paper) para una comunidad de 5–15 jugadores, desplegado con Docker en una PC Linux.

> En construcción. El trabajo pendiente está en los [issues](https://github.com/4mnesia/Apofis/issues) y en el tablero del proyecto.

- [docs/REQUISITOS.md](docs/REQUISITOS.md): qué se construye y por qué
- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): cómo se construye (servicios, datos, despliegue, decisiones)
- [docs/CONFIGURACION.md](docs/CONFIGURACION.md): valores base del server, Paper y plugins
- [docs/PLAYIT.md](docs/PLAYIT.md): cómo configurar el túnel por el que entran los jugadores
- [docs/BACKUPS.md](docs/BACKUPS.md): backups automáticos y cómo restaurar
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md): cómo trabajamos (trunk-based, ramas, PRs)
- [CLAUDE.md](CLAUDE.md): contexto y reglas para trabajar con IA

## Primer arranque (en la PC del server)

Requiere Docker con el plugin de Compose (#5).

```sh
git clone https://github.com/4mnesia/Apofis.git && cd Apofis
cp .env.example .env                       # ajusta TZ, MEMORY, WHITELIST y OPS
mkdir -p secrets && chmod 700 secrets
openssl rand -base64 24 > secrets/rcon_password && chmod 600 secrets/rcon_password
nano secrets/playit_secret_key             # la clave del agente de playit (docs/PLAYIT.md)
chmod 600 secrets/playit_secret_key
docker compose up -d                       # sin clave de playit todavía: docker compose up -d mc backup
docker compose logs -f mc                  # espera a ver "Done"
docker compose restart mc                  # solo la primera vez: aplica la config de plugins
docker compose exec mc rcon-cli minecraft:list   # comprueba que responde
```

La primera vez hay que reiniciar una vez: los plugins crean su config al arrancar, y los parches de `config/patches/` se aplican a partir del siguiente arranque.

El server no publica ningún puerto: los jugadores entran por el túnel de playit ([docs/PLAYIT.md](docs/PLAYIT.md)).

## Uso diario: la CLI `apofis` (desde tu PC con Windows)

| Comando | Qué hace |
|---|---|
| `apofis start` | Despierta la PC si está apagada (Wake-on-LAN, si configuraste la MAC), levanta el stack y espera a que Paper esté listo |
| `apofis stop` | Avisa en el chat (30 s, ajustable con `-Aviso`), hace un backup final y apaga el server. Con `-ApagarPC` apaga también la PC |
| `apofis status` | Estado, jugadores, TPS, RAM, tamaño del mundo, disco libre, último backup y túnel |
| `apofis console` | Consola del server (RCON). Sal con Ctrl+C |
| `apofis logs` | Logs del server en vivo |
| `apofis backup` | Backup manual inmediato |
| `apofis wake` | Solo enciende la PC (Wake-on-LAN) |

**Configurarla (una vez):**

1. Necesitas entrar por SSH con clave a la PC del server, sin contraseña. Lo explica la guía de despliegue.
2. Copia `scripts/apofis.config.example.json` a `%USERPROFILE%\.apofis.json` y rellena la IP, tu usuario de Ubuntu y la ruta del repo en el server. `Mac` es opcional, para Wake-on-LAN.
3. En PowerShell, permite ejecutar scripts locales y crea el comando `apofis`:

   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   Add-Content $PROFILE "function apofis { & '$PWD\scripts\apofis.ps1' @args }"
   ```

   Ejecútalo desde la carpeta del repo en tu PC y abre una terminal nueva.

**Otras operaciones (en la PC del server, desde la carpeta del repo):**

| Operación | Cómo |
|---|---|
| Actualizar a lo último de `main` | `git pull && docker compose up -d` (Compose recrea solo lo que cambió) |
| Restaurar un backup | [docs/BACKUPS.md](docs/BACKUPS.md) |
| Dar rango de mod a alguien | `apofis console` → `lp user <nombre> parent add mod` |
| Añadir a alguien a la whitelist | `apofis console` → `whitelist add <nombre>` |
