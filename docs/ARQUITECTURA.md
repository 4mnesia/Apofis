# Arquitectura — Apofis

Versión 0.1 · 2026-12-04 · Requisitos: [REQUISITOS.md](REQUISITOS.md)

## 1. Estilo: compose modular + panel de operaciones

Un solo host, un solo repo y dos stacks de Docker Compose. Cada contenedor tiene **una única responsabilidad** y usa una **imagen existente y mantenida**. No escribimos servicios propios: el "código" del proyecto es configuración y algunos scripts.

No son microservicios. No hay servicios propios que dividir, escalar ni comunicar entre sí. Son piezas estándar (server, backups, túnel, panel) conectadas por Compose.

### Principios

1. **Piezas existentes antes que código propio.**
2. **Git es la fuente de verdad de la configuración.** El host solo guarda estado (el mundo) y secretos (`.env`).
3. **Un contenedor = una responsabilidad.** Cambiar el túnel no toca el server, y viceversa.
4. **Desde internet solo entra Minecraft, y por el túnel.** Todo lo demás (SSH, panel) es solo LAN.
5. **Lo simple primero.** Se añade complejidad (proxy, monitoreo) solo cuando un requisito lo pida.
6. **El panel opera, el PR configura.** Encender, apagar y mirar logs se hace desde el panel; cambiar versión, plugins o reglas, con un PR.

## 2. Contexto

```mermaid
flowchart LR
    J([Jugadores]) -->|"Minecraft"| P["playit.gg<br/>(nube)"]
    P <-->|"túnel saliente"| H["PC Linux<br/>Docker"]
    A([Admin]) -->|"SSH y panel web<br/>(solo LAN)"| H
    GH[("GitHub<br/>4mnesia/Apofis")] -->|"git pull"| H
    H -->|"copia de backups"| R[("Almacenamiento<br/>remoto")]
```

## 3. Componentes

```mermaid
flowchart TB
    subgraph host["PC Linux · Ubuntu Server + Docker"]
        subgraph panel["Stack panel · siempre activo con la PC"]
            D["dockge<br/>panel web"]
        end
        subgraph apofis["Stack apofis · bajo demanda"]
            T["tunnel<br/>agente playit"]
            M["mc<br/>Paper + plugins"]
            B["backup<br/>mc-backup"]
        end
        DATA[("data/<br/>SSD")]
        BK[("backups/<br/>otro disco")]
    end
    T -->|"mc:25565"| M
    B -->|"RCON: pausar y forzar guardado"| M
    M --- DATA
    B -->|"lee"| DATA
    B --> BK
    BK -->|"rclone / restic"| REM[("Remoto")]
    D -->|"docker.sock: start, stop, logs, consola"| apofis
```

| Servicio | Stack | Imagen | Responsabilidad | Puertos | Volúmenes |
|---|---|---|---|---|---|
| `mc` | apofis | `itzg/minecraft-server` (tag fijo) | Ejecutar Paper y plugins | 25565 publicado solo en la LAN; RCON 25575 solo en la red interna | `data/` → `/data`; `config/` (se copia a `/data`) |
| `backup` | apofis | `itzg/mc-backup` (tag fijo) | Backups periódicos y copia remota | Ninguno | `data/` (lectura), `backups/` |
| `tunnel` | apofis | Agente oficial de playit.gg (tag fijo) | Túnel saliente hacia playit.gg | Ninguno entrante | Ninguno (clave en `.env`) |
| `dockge` | panel | `louislam/dockge` (tag fijo) | Panel web: encender/apagar stacks, logs, consola, uso de recursos | 5001 publicado solo en la LAN | `docker.sock`, carpeta de stacks, `panel/data/` |

El panel va en un **stack separado** para que apagar el server no apague el panel.

## 4. Datos

| Qué | Dónde | ¿En git? | Si se pierde |
|---|---|---|---|
| Compose, `config/`, scripts, docs | Repo | Sí | `git clone` |
| Secretos (`.env`) | Host | No | Copia en el gestor de contraseñas del admin |
| Mundo, plugins descargados, logs | `data/` (SSD) | No | Restaurar el último backup |
| Backups | `backups/` (otro disco) + remoto | No | Copia remota |
| Datos del panel | `panel/data/` | No | Se recrea; no es crítico |

## 5. Despliegue

```mermaid
flowchart LR
    I["Issue"] --> BR["Rama"] --> PR["PR + CI"] --> MG["Squash merge<br/>en main"]
    MG --> PULL["git pull<br/>en el host"] --> UP["docker compose up -d"] --> V["Verificar<br/>logs y TPS"]
```

- Compose recrea solo los servicios cuya configuración cambió.
- **Sin despliegue automático (CD)** por ahora: los cambios son poco frecuentes, y un runner self-hosted en un repo público permitiría ejecutar código ajeno en tu PC.
- Antes de un cambio que toque el mundo (versión de Minecraft, plugins que migran datos), se hace un backup manual.

## 6. Operación bajo demanda

| Acción | Pasos |
|---|---|
| **Encender** | (Wake-on-LAN) → la PC arranca → el stack `panel` arranca solo → "Start" en el panel o script por SSH → stack `apofis` arriba |
| **Apagar** | Script de apagado: guardado forzado → backup final → `docker compose down`. El botón "Stop" del panel también apaga limpio, pero sin backup final (RPO ≤ 1 h igualmente) |
| **Consola** | Terminal del panel o `docker compose exec mc rcon-cli` |
| **Logs** | Panel o `docker compose logs mc` |

## 7. Seguridad

| Superficie | Expuesta a | Control |
|---|---|---|
| Minecraft vía túnel | Internet | Whitelist + `online-mode=true` |
| Minecraft 25565 | LAN | `ufw` solo para la LAN |
| SSH 22 | LAN | Solo clave; `ufw` solo para la LAN |
| Panel 5001 | LAN | Contraseña fuerte; `ufw` solo para la LAN. **Quien entra al panel controla el host** (usa `docker.sock`) |
| RCON 25575 | Red interna de Docker | No se publica |

- Los moderadores **no** reciben acceso al panel: moderan desde el juego con sus permisos de LuckPerms.
- Si algún día hace falta administrar desde fuera de casa: Tailscale solo en la PC del admin y en el servidor, nunca abrir el panel al túnel.

## 8. Evolución prevista

El diseño permite crecer sin rehacer nada:

| Necesidad futura | Cambio |
|---|---|
| Segundo mundo o lobby (RF-25) | Añadir servicio `velocity` y otro `mc-*`; el túnel apunta a Velocity |
| Jugadores de Bedrock (RF-26) | Plugins Geyser + Floodgate en Paper y túnel UDP 19132 |
| 24/7 o VPS (RF-24) | Mismo repo en la otra máquina + restaurar un backup en `data/` |
| Mods | `TYPE=FABRIC` o `NEOFORGE` en la misma imagen (mundo aparte) |
| Métricas | Prometheus + Grafana, solo si spark y los logs se quedan cortos |

## 9. Estructura del repo

```
Apofis/
├─ .github/
│  ├─ ISSUE_TEMPLATE/      plantillas: tarea, bug, solicitud de plugin
│  ├─ workflows/           CI (GitHub Actions)
│  └─ pull_request_template.md
├─ config/                 configs del server y plugins (se copian a data/)
├─ docs/                   toda la documentación
├─ panel/
│  └─ docker-compose.yml   stack del panel (siempre activo)
├─ scripts/                encender / apagar / backup (finales LF)
├─ docker-compose.yml      stack apofis: mc, backup, tunnel
├─ .env.example            plantilla sin secretos
├─ .gitattributes          fuerza LF
├─ .gitignore              excluye .env, data/, backups/, panel/data/
├─ CLAUDE.md               contexto y reglas para la IA
└─ README.md               portada y comandos de operación
```

Solo existen en el host, fuera de git: `.env`, `data/`, `backups/` y `panel/data/`.

## 10. Decisiones

| ID | Decisión | Alternativas descartadas | Motivo |
|---|---|---|---|
| ADR-001 | Compose modular | Monolito mínimo; red con proxy Velocity; microservicios | El monolito deja backups y túnel fuera de git (rompe RF-20/RF-24). Velocity sobra para un solo survival. Microservicios no aplican: no hay código propio. |
| ADR-002 | Panel de operaciones Dockge en stack separado | Portainer CE; Crafty Controller; Pelican | Dockge trabaja sobre los archivos de Compose del disco, así que no compite con git. Portainer es válido pero más pesado (alternativa si Dockge deja de mantenerse). Crafty y Pelican reemplazan el contenedor `mc` y guardan la configuración en su base de datos: se pierde la trazabilidad. |
| ADR-003 | Imagen `itzg/minecraft-server` en vez de Dockerfile propio | Dockerfile propio con Paper | Imagen muy usada y mantenida, trae el Java adecuado y descarga Paper y plugins por variables. Un Dockerfile propio es mantenimiento extra sin beneficio. |
| ADR-004 | Túnel playit.gg | IP pública + abrir puertos; VPN para jugadores | El ISP usa CGNAT. Detalle en [REQUISITOS.md §8](REQUISITOS.md#8-red-y-conexión). |
| ADR-005 | Despliegue manual (`git pull` + `compose up`) | CD con runner self-hosted | Pocos cambios; un runner en repo público es un riesgo de seguridad. |
