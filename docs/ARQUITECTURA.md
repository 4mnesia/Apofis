# Arquitectura — Apofis

Versión 0.2 · 2026-12-04 · Requisitos: [REQUISITOS.md](REQUISITOS.md)

## 1. Estilo: compose modular + CLI de administración

Un solo host, un solo repo y un stack de Docker Compose. En Fase 2 se podrá añadir un segundo stack opcional para **un** panel web. Cada contenedor tiene **una única responsabilidad** y usa una **imagen existente y mantenida**. No escribimos servicios propios: el "código" del proyecto es configuración y el comando de administración `apofis`.

No son microservicios. No hay servicios propios que dividir, escalar ni comunicar entre sí. Son piezas estándar (server, backups, túnel) conectadas por Compose y operadas desde la PC del admin con un comando.

### Principios

1. **Piezas existentes antes que código propio.**
2. **Git es la fuente de verdad de la configuración.** El host solo guarda estado (el mundo) y secretos (`.env`).
3. **Un contenedor = una responsabilidad.** Cambiar el túnel no toca el server, y viceversa.
4. **Desde internet solo entra Minecraft, y por el túnel.** Todo lo demás (SSH y, si llega, el panel) es solo LAN.
5. **Lo simple primero.** Se añade complejidad (panel, proxy, monitoreo) solo cuando un requisito lo pida.
6. **Los scripts operan, el PR configura.** Encender, apagar y mirar logs se hace con `apofis`; cambiar versión, plugins o reglas, con un PR.

## 2. Contexto

```mermaid
flowchart LR
    J([Jugadores]) -->|"Minecraft"| P["playit.gg<br/>(nube)"]
    P <-->|"túnel saliente"| H["PC Linux<br/>Docker"]
    A([Admin]) -->|"CLI apofis por SSH<br/>(solo LAN)"| H
    GH[("GitHub<br/>4mnesia/Apofis")] -->|"git pull"| H
    H -->|"copia de backups"| R[("Almacenamiento<br/>remoto")]
```

## 3. Componentes

```mermaid
flowchart TB
    subgraph admin["PC del admin · Windows o Linux"]
        CLI["apofis<br/>Python"]
    end
    subgraph host["PC Linux · Ubuntu Server + Docker"]
        subgraph apofis["Stack apofis · bajo demanda"]
            T["tunnel<br/>agente playit"]
            M["mc<br/>Paper + plugins"]
            B["backup<br/>mc-backup"]
        end
        subgraph panel["Stack panel · Fase 2, opcional"]
            D["dockge"]
        end
        DATA[("data/<br/>SSD")]
        BK[("backups/<br/>otro disco")]
    end
    CLI -->|"Wake-on-LAN"| host
    CLI -->|"SSH: docker compose, rcon-cli"| apofis
    T -->|"127.0.0.1:25565 + Proxy Protocol<br/>(red compartida con mc)"| M
    B -->|"RCON: pausar y forzar guardado"| M
    M --- DATA
    B -->|"lee"| DATA
    B --> BK
    BK -->|"rclone / restic"| REM[("Remoto")]
    D -.->|"docker.sock"| apofis
    style panel stroke-dasharray: 5 5
```

| Servicio | Stack | Imagen | Responsabilidad | Puertos | Volúmenes |
|---|---|---|---|---|---|
| `mc` | apofis | `itzg/minecraft-server` (tag fijo) | Ejecutar Paper y plugins | Ninguno publicado: se entra solo por el túnel (ADR-006); RCON 25575 solo en la red interna | `data/` → `/data`; `config/` (se copia a `/data`) |
| `backup` | apofis | `itzg/mc-backup` (tag fijo) | Backups periódicos y copia remota | Ninguno | `data/` (lectura), `backups/` |
| `tunnel` | apofis | `ghcr.io/playit-cloud/playit-agent` (tag fijo; imagen firmada con cosign) | Túnel saliente hacia playit.gg. Comparte la red de `mc` (`network_mode: service:mc`), así que el origen del túnel es `127.0.0.1:25565` | Ninguno entrante | Clave del agente como *secret* de Compose (`secrets/`, fuera de git, solo lectura) |
| `dockge` | panel (Fase 2, opcional) | `louislam/dockge` (tag fijo) | Panel web: encender/apagar stacks, logs, consola, uso de recursos | 5001 publicado solo en la LAN | `docker.sock`, carpeta de stacks, `panel/data/` |

## 4. CLI `apofis`

Un script de Python en la PC del admin (`scripts/apofis.py`, solo biblioteca estándar), con lanzadores para Linux/macOS (`scripts/apofis`) y Windows (`scripts/apofis.cmd`). Habla con el host por SSH. Del lado del server no hay agentes ni servicios extra: todo son comandos de `docker compose` y `rcon-cli`. Sus tests se ejecutan en la CI en Linux y en Windows.

| Comando | Qué hace |
|---|---|
| `apofis start` | Si la PC no responde, la despierta con Wake-on-LAN; espera a SSH; ejecuta `docker compose up -d`; espera a que Paper esté listo y muestra el estado |
| `apofis stop` | Avisa en el chat → backup final → copia los backups nuevos a la PC del admin → `docker compose down`. Con `--apagar-pc` también apaga la máquina |
| `apofis status` | En línea o no, jugadores conectados, TPS, RAM, tamaño del mundo, disco libre, último backup y túnel |
| `apofis console` | Consola RCON interactiva |
| `apofis logs` | Logs del server en vivo |
| `apofis backup` | Backup manual inmediato en el server |
| `apofis backups` | Copia a la PC del admin las copias nuevas por `scp` (RF-15) y conserva las más recientes |

Los datos de conexión (host, usuario SSH, MAC para Wake-on-LAN, carpeta local de backups) van en `~/.apofis.json`, fuera de git.

## 5. Datos

| Qué | Dónde | ¿En git? | Si se pierde |
|---|---|---|---|
| Compose, `config/`, scripts, docs | Repo | Sí | `git clone` |
| Secretos (`.env` y `secrets/`) | Host | No | Copia en el gestor de contraseñas del admin |
| Mundo, plugins descargados, logs | `data/` (SSD) | No | Restaurar el último backup |
| Backups | `backups/` (otro disco) + remoto | No | Copia remota |
| Config local de la CLI | PC del admin | No | Se vuelve a escribir (no tiene secretos) |

## 6. Despliegue

```mermaid
flowchart LR
    I["Issue"] --> BR["Rama"] --> PR["PR + CI"] --> MG["Squash merge<br/>en main"]
    MG --> PULL["git pull<br/>en el host"] --> UP["docker compose up -d"] --> V["Verificar<br/>logs y TPS"]
```

- Compose recrea solo los servicios cuya configuración cambió.
- **Sin despliegue automático (CD)** por ahora: los cambios son poco frecuentes, y un runner self-hosted en un repo público permitiría ejecutar código ajeno en tu PC.
- Antes de un cambio que toque el mundo (versión de Minecraft, plugins que migran datos), se hace un backup manual.

## 7. Operación bajo demanda

| Acción | Cómo |
|---|---|
| **Encender** | `apofis start` (despierta la PC si hace falta y levanta el stack) |
| **Apagar** | `apofis stop` (guardado + backup final + apagado limpio) |
| **Estado** | `apofis status` |
| **Consola** | `apofis console` |
| **Logs** | `apofis logs` |
| **Backup manual** | `apofis backup` |
| **Actualizar** | Solo, cada madrugada (ADR-009). Al momento: `apofis actualizar` |

## 8. Seguridad

| Superficie | Expuesta a | Control |
|---|---|---|
| Minecraft vía túnel | Internet | **Abierto** (ADR-010): sin whitelist ni verificación de cuentas. Nadie tiene OP por nombre (se administra por RCON). Claims, rollback de CoreProtect y backups. Sin Proxy Protocol no se puede banear por IP |
| Minecraft 25565 | Nadie: no se publica en el host | Solo accesible por el túnel; Paper exige la cabecera Proxy Protocol |
| Clave del agente playit | — | *Secret* de Compose fuera de git. Quien la tenga controla los túneles: si se filtra, se rota ([PLAYIT.md](PLAYIT.md)) |
| SSH 22 | LAN y Tailscale | La usa la CLI. Solo clave y sin root; `ufw` solo para la LAN y Tailscale; fail2ban (`scripts/asegurar-servidor.sh`) |
| RCON 25575 | Red interna de Docker | No se publica |
| Panel 5001 (Fase 2, si se implementa) | LAN | Contraseña fuerte; `ufw` solo para la LAN. **Quien entra al panel controla el host** (usa `docker.sock`) |

- Los moderadores **no** reciben acceso SSH ni al panel: moderan desde el juego con sus permisos de LuckPerms.
- Si algún día hace falta administrar desde fuera de casa: Tailscale solo en la PC del admin y en el servidor, nunca abrir SSH ni el panel al túnel.

## 9. Evolución prevista

El diseño permite crecer sin rehacer nada:

| Necesidad futura | Cambio |
|---|---|
| Panel web (RF-27) | Añadir el stack `panel/` con Dockge; la CLI sigue funcionando igual |
| Segundo mundo o lobby (RF-25) | Añadir servicio `velocity` y otro `mc-*`; el túnel apunta a Velocity |
| Jugadores de Bedrock (RF-26) | Plugins Geyser + Floodgate en Paper y túnel UDP 19132 |
| 24/7 o VPS (RF-24) | Mismo repo en la otra máquina + restaurar un backup en `data/` |
| Mods | `TYPE=FABRIC` o `NEOFORGE` en la misma imagen (mundo aparte) |
| Métricas | Prometheus + Grafana, solo si spark y los logs se quedan cortos |

## 10. Estructura del repo

```
Apofis/
├─ .github/
│  ├─ ISSUE_TEMPLATE/      plantillas: tarea, bug, solicitud de plugin
│  ├─ workflows/           CI (GitHub Actions) y búsqueda diaria de builds de Paper
│  ├─ scripts/             prueba de arranque y buscador de Paper (buscar_paper.py)
│  └─ pull_request_template.md
├─ config/
│  ├─ patches/             parches JSON sobre la configuración por defecto (Paper, plugins)
│  └─ server-icon.png      ícono de la lista de servidores
├─ docs/                   toda la documentación
├─ panel/                  (Fase 2, opcional) stack del panel
├─ scripts/
│  ├─ apofis.py            CLI de administración y menú (PC del admin o el propio server)
│  ├─ apofis / apofis.cmd  lanzadores para Linux/macOS y Windows
│  ├─ apofis.config.example.json
│  ├─ instalar-servidor.sh instalador de un comando para la PC del server
│  └─ asegurar-servidor.sh SSH solo con clave, firewall, fail2ban y todo el disco
├─ tests/                  tests de la CLI y del buscador de Paper
├─ docker-compose.yml      stack apofis: mc, backup, tunnel
├─ .env.example            plantilla sin secretos
├─ .gitattributes          fuerza LF
├─ .gitignore              excluye .env, secrets/, data/, backups/, panel/data/
├─ CLAUDE.md               contexto y reglas para la IA
└─ README.md               portada y comandos de operación
```

Solo existen en el host, fuera de git: `.env`, `secrets/`, `data/`, `backups/` (y `panel/data/` si se añade el panel).

## 11. Decisiones

| ID | Decisión | Alternativas descartadas | Motivo |
|---|---|---|---|
| ADR-001 | Compose modular | Monolito mínimo; red con proxy Velocity; microservicios | El monolito deja backups y túnel fuera de git (rompe RF-20/RF-24). Velocity sobra para un solo survival. Microservicios no aplican: no hay código propio. |
| ADR-002 | Administración con la CLI `apofis` (Python + SSH, para Windows y Linux) en el MVP; panel Dockge opcional en Fase 2 | Panel web desde el MVP (Dockge o Portainer); panel de Minecraft completo (Crafty, Pelican) | Con el server bajo demanda, la PC está apagada casi siempre y un panel no puede encenderla. Además solo funciona en la LAN y da control total del host. La CLI enciende con Wake-on-LAN, vive en git y no añade servicios. Si llega el panel, será Dockge, porque trabaja sobre los archivos de Compose y no compite con git. Crafty y Pelican reemplazan `mc` y guardan la configuración en su base de datos. |
| ADR-003 | Imagen `itzg/minecraft-server` en vez de Dockerfile propio | Dockerfile propio con Paper | Imagen muy usada y mantenida, trae el Java adecuado y descarga Paper y plugins por variables. Un Dockerfile propio es mantenimiento extra sin beneficio. |
| ADR-004 | Túnel playit.gg, plan gratis (decidido el 2026-12-05) | IP pública + abrir puertos; VPN para jugadores | El ISP usa CGNAT; playit funciona igual haya CGNAT o no, sin tocar el router. Detalle en [REQUISITOS.md §8](REQUISITOS.md#8-red-y-conexión). |
| ADR-005 | ~~Despliegue manual~~ (sustituida por ADR-009) (`git pull` + `compose up`) | CD con runner self-hosted | Pocos cambios; un runner en repo público es un riesgo de seguridad. |
| ADR-006 | Proxy Protocol v2 y ningún puerto de Minecraft publicado: todos entran por el túnel | Sin Proxy Protocol y 25565 publicado en la LAN | Paper ve la IP real (bans por IP, multicuentas, logs) y el server no expone ningún puerto. A cambio, el admin también entra por el túnel y nadie puede jugar si se cae internet. Si el plan gratis no permite Proxy Protocol, se revisa esta decisión. |
| ADR-007 | Server en la última versión **estable** de Paper (26.3) con ViaVersion para clientes más nuevos (decidido el 2026-12-21) | Subir ya a 26.4.1; obligar a los jugadores a elegir 26.3 en el launcher | Paper 26.4.1 solo tiene builds alpha y LuckPerms, CoreProtect y GriefPrevention aún no lo soportan. Pedir a cada jugador que cambie de versión es fricción y fuente de errores. ViaVersion es un plugin muy extendido y su 5.13.2 añade explícitamente soporte para clientes 26.4.1. Se sube de versión cuando Paper y los plugins sean estables en la nueva. |
| ADR-008 | Builds nuevas de Paper propuestas por un workflow diario, con issue, PR y prueba de arranque. Los saltos de versión de Minecraft solo se avisan con un issue (decidido el 2027-01-01, #78) | Descargar siempre la última build al arrancar; actualizar solo a mano | Cumple RF-01 (seguir la última versión) sin trabajo manual y respeta RF-23: cada build queda fijada en git y pasa por PR y CI antes de llegar al server. Subir de versión de Minecraft no tiene vuelta atrás para el mundo y depende de que los plugins la soporten, así que lo decide el admin. El PR se abre con un token del admin (`ACTUALIZADOR_TOKEN`), porque GitHub no lanza la CI en los PR creados con el token del workflow. |
| ADR-009 | El server aplica `main` solo cada madrugada (`cron` + `apofis actualizar --solo-sin-jugadores`), con copia del mundo antes de reiniciar (decidido el 2027-01-01, #80) | Seguir con el despliegue manual (ADR-005); CD con runner self-hosted | El server **tira** de GitHub: no hay runner ni puertos de entrada, así que no aplica el riesgo que descartó ADR-005. `main` solo recibe cambios por PR con CI y merge del admin, así que lo que llega ya pasó la prueba de arranque. Nunca reinicia con jugadores conectados, no enciende un server apagado y no toca un repo con cambios locales. |
| ADR-010 | Server abierto: `online-mode=false`, sin whitelist y sin plugin de contraseña; nadie tiene OP por nombre (decidido por el admin el 2027-01-01, #85) | Whitelist + `online-mode=true` (RF-02 original); `online-mode=false` con AuthMe, con whitelist (propuesta recomendada) o sin ella | Algunos amigos usan launchers no oficiales y el admin prefiere no pedir registro. **Riesgos aceptados:** cualquiera con la dirección entra, también bots que rastrean servers abiertos, y cualquiera puede usar el nombre de otro jugador. **Mitigaciones:** sin OP ni rango de admin dentro del juego (se administra con `apofis console`); claims, CoreProtect y backups; norma contra la suplantación. Si hay suplantaciones o destrozos, el siguiente paso es AuthMe (la 6.1.0 ya soporta Paper 26.3), y activar Proxy Protocol para poder banear por IP. |
