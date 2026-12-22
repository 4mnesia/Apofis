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

El server no publica ningún puerto: los jugadores entran por el túnel de playit ([docs/PLAYIT.md](docs/PLAYIT.md)). Los comandos del día a día llegarán con la CLI `apofis` (#10).
