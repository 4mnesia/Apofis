# Apofis

[![CI](https://github.com/4mnesia/Apofis/actions/workflows/ci.yml/badge.svg)](https://github.com/4mnesia/Apofis/actions/workflows/ci.yml)

Servidor de Minecraft Java (Paper) para una comunidad de 5–15 jugadores, desplegado con Docker en una PC Linux.

> **Listo para desplegar.** Paper 26.3 con 6 plugins, túnel de playit, backups automáticos y CLI de administración, todo probado en la CI en cada cambio. Lo que queda (probar con jugadores reales y la copia remota de backups) está en los [issues](https://github.com/4mnesia/Apofis/issues) y en el [tablero](https://github.com/users/4mnesia/projects/4).

- [docs/REQUISITOS.md](docs/REQUISITOS.md): qué se construye y por qué
- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): cómo se construye (servicios, datos, despliegue, decisiones)
- [docs/CONFIGURACION.md](docs/CONFIGURACION.md): valores base del server, Paper y plugins
- [docs/PLAYIT.md](docs/PLAYIT.md): cómo configurar el túnel por el que entran los jugadores
- [docs/BACKUPS.md](docs/BACKUPS.md): backups automáticos y cómo restaurar
- [docs/REGLAS.md](docs/REGLAS.md): normas y comandos para los jugadores (borrador)
- [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md): cómo ponerlo en marcha en la PC del server, sin tocar el server que ya existe
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md): cómo trabajamos (trunk-based, ramas, PRs)
- [CLAUDE.md](CLAUDE.md): contexto y reglas para trabajar con IA

## Ponerlo en marcha

Sigue [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md): revisar la PC, Docker, la clave SSH para la CLI, clonar, configurar `.env` y `secrets/`, primer arranque y seguridad mínima. La guía respeta el otro server de Minecraft que ya hay en esa PC.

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

1. Necesitas entrar por SSH con clave a la PC del server, sin contraseña ([DESPLIEGUE.md, paso 3](docs/DESPLIEGUE.md)).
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
