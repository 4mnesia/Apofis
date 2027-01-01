# Requisitos — Apofis (servidor de Minecraft)

Versión 0.3 · 2026-12-04 · Estado: **borrador** · Arquitectura: [ARQUITECTURA.md](ARQUITECTURA.md) · Configuración: [CONFIGURACION.md](CONFIGURACION.md)

## 1. Resumen

Servidor de **Minecraft Java Edition** con **Paper**, modo **survival con extras**, para una comunidad de **5–15 jugadores simultáneos**. Corre en una **PC Linux en casa**, dentro de **Docker**, y se enciende **bajo demanda**.

## 2. Decisiones tomadas

| Tema | Decisión | Motivo |
|---|---|---|
| Edición | Java | Mayor ecosistema de plugins |
| Software del server | Paper | Mejor rendimiento que vanilla y admite plugins; los jugadores no instalan nada |
| Estilo | Survival + protección, homes, tpa, economía | Típico de server de comunidad |
| Reglas de juego | Difícil, PvP en todo el mundo salvo el spawn, sin `keepInventory`, sin borde | Decidido en #11; detalle en [CONFIGURACION.md](CONFIGURACION.md) §5 |
| Versión del server | Última estable de Paper (26.3) + ViaVersion para que entren clientes más nuevos | Decidido el 2026-12-21: Paper 26.4.1 está en alpha y 3 de los 5 plugins aún no lo soportan (ADR-007) |
| Jugadores | 5–15 simultáneos, sin whitelist y con cualquier launcher (ADR-010) | Algunos amigos usan launchers no oficiales. La dirección solo se comparte con el grupo |
| Hosting | PC dedicada en casa con Linux | Sin coste mensual; Linux consume menos que Windows |
| Disponibilidad | Bajo demanda | Se enciende cuando se va a jugar |
| Despliegue | Docker + Docker Compose | Flexibilidad: cambiar versión/plugins/máquina sin reinstalar |
| Conexión externa | Túnel playit.gg (plan gratis) con Proxy Protocol; todos los jugadores entran por el túnel (ver §8) | El ISP usa CGNAT: abrir puertos no funciona. Decidido el 2026-12-05 |
| Arquitectura | Compose modular + CLI de administración ([ARQUITECTURA.md](ARQUITECTURA.md)) | Simple, todo en git, puede crecer sin rehacerse |
| Administración | CLI `apofis` en la PC del admin; panel web (Dockge) opcional en Fase 2 | Un panel no puede encender una PC apagada; los scripts viven en git |
| Repositorio | [4mnesia/Apofis](https://github.com/4mnesia/Apofis), público | La protección de `main` es gratis en repos públicos |

## 3. Alcance

**Dentro:** un servidor survival Paper, plugins de comunidad, backups, operación remota, configuración versionada.

**Fuera (por ahora), pero el diseño no debe impedirlo:**
- Jugadores de Bedrock (Geyser)
- Mods (Fabric/NeoForge) o modpacks
- Minijuegos o varios servidores enlazados por proxy (Velocity)
- Disponibilidad 24/7
- Anunciar el server en listas públicas: la dirección solo se comparte con el grupo, aunque quien la tenga puede entrar (ADR-010)

### MVP (v1.0)

**Objetivo:** un survival que la comunidad puede jugar desde fuera de casa, que se recupera de un desastre y que se opera con un comando.

**Entra:** todos los requisitos **Debe**.

| Área | Requisitos |
|---|---|
| Juego | RF-01 a RF-07, RF-29, RF-30 |
| Operación | RF-12 a RF-17, RF-28 |
| Flexibilidad | RF-20 a RF-23 |
| No funcionales | RNF-01 a RNF-09 |
| Flujo de trabajo | RP-01 a RP-07, RP-11 a RP-14 |

**Queda para después:** economía (RF-08), pregeneración (RF-09), mapa web (RF-10), Discord (RF-11), Wake-on-LAN (RF-18), pausa automática (RF-19), migración y crecimiento (RF-24 a RF-26) y panel web (RF-27).

**Criterios de salida.** El MVP está terminado cuando:

1. Al menos 5 jugadores de fuera de casa juegan una sesión de 1 h o más por el túnel, sin desconexiones causadas por el server.
2. Durante esa sesión el TPS se mantiene ≥ 19,5 (informe de spark enlazado en el issue).
3. Un backup se restaura en un mundo de prueba en ≤ 30 min.
4. `apofis start` deja el server jugable en < 2 min con la PC encendida, y `apofis stop` deja un backup final.
5. Un jugador con launcher no oficial entra, y nadie tiene OP dentro del juego (ADR-010).
6. No hay ningún puerto abierto en el router y SSH solo acepta clave.
7. Las reglas están publicadas en `docs/REGLAS.md` y la configuración aplicada según [CONFIGURACION.md](CONFIGURACION.md).
8. `main` está etiquetado como `v1.0.0`.

## 4. Requisitos funcionales

Prioridad: **Debe** = imprescindible para lanzar · **Debería** = importante, puede llegar después · **Podría** = opcional.

### 4.1 Juego

| ID | Requisito | Prioridad |
|---|---|---|
| RF-01 | Survival en la última versión de Minecraft con soporte de Paper. Si un plugin "Debe" aún no tiene versión estable para ella, se usa una build de desarrollo fijada y probada por la CI (decidido el 2026-12-05) | Debe |
| RF-02 | Acceso abierto: `online-mode=false` y sin whitelist, para que entren launchers no oficiales. Sin OP ni rango de admin por nombre: se administra por RCON (cambiado por el admin el 2027-01-01, ADR-010; antes, whitelist y `online-mode=true`) | Debe |
| RF-03 | Protección de terreno por jugador (GriefPrevention) | Debe |
| RF-04 | Registro y rollback de bloques/cofres para deshacer griefing (CoreProtect) | Debe |
| RF-05 | Comandos de calidad de vida: `/home`, `/spawn`, `/tpa`, `/back` (EssentialsX) | Debe |
| RF-06 | Rangos y permisos: jugador, moderador, admin (LuckPerms) | Debe |
| RF-07 | Diagnóstico de lag (spark) | Debe |
| RF-29 | Anti-xray activo (motor nativo de Paper) para evitar trampas de minería | Debe |
| RF-30 | Los jugadores pueden entrar con la última versión de Minecraft aunque el server use una anterior (ViaVersion) | Debe |
| RF-08 | Economía básica y tiendas de jugadores (Vault + EssentialsX Economy + ChestShop o QuickShop) | Debería |
| RF-09 | Pregenerar un radio central alrededor del spawn para evitar lag al explorar (Chunky). El mundo no tiene borde | Debería |
| RF-10 | Mapa web del mundo (BlueMap o squaremap) | Podría |
| RF-11 | Puente de chat con Discord (DiscordSRV) | Podría |

### 4.2 Operación

| ID | Requisito | Prioridad |
|---|---|---|
| RF-12 | Encender y apagar con un solo comando desde la PC del admin (`apofis start` / `apofis stop`) | Debe |
| RF-13 | Apagado limpio: el mundo se guarda antes de detener el contenedor | Debe |
| RF-14 | Backups automáticos cada hora mientras está encendido, y uno al apagar | Debe |
| RF-15 | Copia de los backups **fuera** de la PC del server (otra PC o nube) | Debe |
| RF-16 | Procedimiento de restauración documentado y probado al menos una vez | Debe |
| RF-17 | Consola de admin sin entrar al juego (RCON por `docker exec`) | Debe |
| RF-18 | Encender la PC del server en remoto (Wake-on-LAN) | Debería |
| RF-19 | Pausa automática del server cuando no hay jugadores conectados (pausa nativa de Minecraft, `pause-when-empty-seconds`) | Debería |
| RF-27 | Panel web de gestión: encender/apagar el server, ver logs, abrir la consola y ver uso de recursos | Podría |
| RF-28 | Comando `apofis` en la PC del admin con `status` (jugadores, TPS, RAM, tamaño del mundo, disco libre, último backup), `console`, `logs` y `backup` | Debe |

### 4.3 Flexibilidad (Docker)

| ID | Requisito | Prioridad |
|---|---|---|
| RF-20 | Toda la configuración (`docker-compose.yml`, configs del server y de plugins) versionada en git; los secretos solo en `.env`, fuera de git, con plantilla `.env.example` | Debe |
| RF-21 | Versión de Minecraft, tipo de server, RAM y plugins se cambian editando variables, sin instalar nada en el host | Debe |
| RF-22 | Datos del mundo en una carpeta/volumen separado: se puede recrear el contenedor sin perder el mundo | Debe |
| RF-23 | Imágenes Docker con versión fija (nunca `latest`) para que las actualizaciones sean deliberadas | Debe |
| RF-24 | Migrar a otra máquina o a un VPS copiando la carpeta del proyecto y los datos | Debería |
| RF-25 | Añadir un segundo server (creativo o de pruebas) como otro servicio del mismo compose | Podría |
| RF-26 | Añadir Geyser para Bedrock sin rehacer el proyecto | Podría |

## 5. Requisitos no funcionales

| ID | Requisito |
|---|---|
| RNF-01 | **Rendimiento:** TPS ≥ 19,5 (MSPT < 50 ms) con 15 jugadores en juego normal, medido con spark |
| RNF-02 | **Arranque:** < 2 min desde el comando de encendido hasta poder entrar (con mundo existente) |
| RNF-03 | **Pérdida máxima de datos (RPO):** ≤ 1 h de juego |
| RNF-04 | **Tiempo de restauración (RTO):** ≤ 30 min |
| RNF-05 | **Seguridad de red:** cero puertos entrantes abiertos en el router; el server de Minecraft no publica puertos en el host (solo se entra por el túnel); SSH solo con clave y solo desde la LAN; RCON nunca expuesto fuera de Docker |
| RNF-06 | **Seguridad de host:** contenedores sin root; firewall (ufw) activo; actualizaciones de seguridad automáticas del SO |
| RNF-07 | **Secretos:** contraseña de RCON y clave del túnel en `.env`, excluido de git |
| RNF-08 | **Mantenibilidad:** README con los comandos de encender, apagar, backup, restaurar y actualizar |
| RNF-09 | **Coste:** solo herramientas gratuitas; cualquier gasto (dominio, plan de pago del túnel, IP pública) requiere aprobación |
| RNF-10 | **Panel (si se implementa):** accesible solo desde la LAN, nunca por el túnel; contraseña fuerte; sin acceso para moderadores (entrar al panel = controlar el host) |

## 6. Requisitos de hardware (PC del servidor)

| Componente | Mínimo | Recomendado |
|---|---|---|
| CPU | 4 núcleos, buen rendimiento por núcleo (≈ Intel 8.ª gen / Ryzen 2000) | 6+ núcleos, generación más reciente |
| RAM | 8 GB (5 GB para Minecraft) | 16 GB (6–8 GB para Minecraft) |
| Disco | SSD de 120 GB | SSD de 250 GB+ y un segundo disco para backups |
| Red | Ethernet por cable (no Wi-Fi) | Ethernet; ~1 Mbps de subida por jugador (~15 Mbps para 15) |
| Otros | — | SAI/UPS para que un corte de luz no corrompa el mundo |

Notas:
- La lógica del mundo de Minecraft corre sobre todo en **un núcleo**: importa más la frecuencia/IPC que la cantidad de núcleos.
- Un **HDD no sirve** para el mundo: provoca lag al cargar chunks.

## 7. Requisitos de software

| Pieza | Elección | Notas |
|---|---|---|
| Sistema operativo | Ubuntu Server LTS (24.04 o 26.04), sin entorno gráfico | Debian 12/13 es alternativa válida |
| Contenedores | Docker Engine + plugin Docker Compose | No Docker Desktop: en Linux no hace falta |
| Imagen del server | `itzg/minecraft-server` con `TYPE=PAPER` | Trae el Java correcto, descarga Paper y plugins |
| Backups | `itzg/mc-backup` en contenedor aparte | Soporta envío remoto (rclone/restic) para RF-15 |
| Túnel | Agente de playit.gg en contenedor | Ver §8 |
| CLI de administración | `apofis` en Python (Windows o Linux), en la PC del admin, vía SSH | Ver §4 de [ARQUITECTURA.md](ARQUITECTURA.md) |
| Panel web | Dockge (Fase 2, opcional) | Stack separado; ver ADR-002 en [ARQUITECTURA.md](ARQUITECTURA.md) |
| Acceso al host | OpenSSH (solo clave), git | |
| Java en el host | **No hace falta** | Paper 26.3 usa Java 25, que va dentro de la imagen; el Java 17 de tu PC no influye |

## 8. Red y conexión

**Hallazgo (2026-12-04):** el segundo salto hacia internet es `100.92.0.1`, dentro del rango `100.64.0.0/10` reservado para **CGNAT**. Tu proveedor comparte una IP pública entre varios clientes, así que **abrir puertos en el router no funcionará**.

**Decisión (2026-12-05):** se usa el **túnel de playit.gg** independientemente del CGNAT, así que ya no hace falta confirmarlo ni consultar al ISP.

| Opción | Pros | Contras | Veredicto |
|---|---|---|---|
| **Túnel playit.gg** | Funciona con CGNAT; sin tocar el router; oculta tu IP; corre como contenedor | Puede sumar algo de latencia; el plan gratis da una dirección genérica | **Elegida** |
| Pedir IP pública al ISP | Conexión directa, mínima latencia | Puede tener coste; expone tu IP; requiere abrir el puerto 25565 | Descartada |
| VPN (Tailscale/ZeroTier) | Muy segura | Cada uno de los 5–15 jugadores debe instalarla | Descartada para jugadores; útil solo para admin |

**Configuración elegida:**
- **Plan gratis.** Incluye túneles de Minecraft Java, con una dirección tipo `nombre.joinmc.link` sin puerto.
- **Proxy Protocol v2:** Paper ve la IP real de cada jugador, de modo que funcionan los bans por IP, la detección de multicuentas y los logs.
- **Todos entran por el túnel, también desde casa.** Paper rechaza las conexiones sin la cabecera del túnel, así que el puerto 25565 no se publica en el host. Ver ADR-006 en [ARQUITECTURA.md](ARQUITECTURA.md).
- La guía paso a paso está en [PLAYIT.md](PLAYIT.md).

**A verificar al implementar (#7):**
- **Proxy Protocol en el plan gratis:** playit no lo anuncia como exclusivo de Premium, pero tampoco lo confirma. Si no está disponible, se desactiva en ambos lados y se revisa ADR-006.
- **Latencia aceptable** (objetivo: ping < 80 ms). Los túneles gratis usan enrutado global (anycast); si el ping es malo, la alternativa son los túneles regionales de Premium, que son un gasto y requieren aprobación (RNF-09).

## 9. Arquitectura

Definida en [ARQUITECTURA.md](ARQUITECTURA.md): **compose modular** (stack `apofis` con `mc`, `backup` y `tunnel`) más un **panel de operaciones** en un stack separado. Ahí están los componentes, los datos, el despliegue, la seguridad, la estructura del repo y las decisiones con sus alternativas.

## 10. Flujo de trabajo y trazabilidad

El proyecto se desarrolla con **trunk-based development** en GitHub; el detalle está en [CONTRIBUTING.md](CONTRIBUTING.md). Cada cambio debe poder seguirse de punta a punta:

```
Requisito (RF-14) ─► Issue (#12) ─► Rama (feat/12-backups) ─► PR (Closes #12) ─► Commit squash en main ─► Tag (v0.2.0)
```

| ID | Requisito | Prioridad |
|---|---|---|
| RP-01 | Repositorio en GitHub; `main` es la única rama permanente y siempre desplegable | Debe |
| RP-02 | `main` protegida: solo vía PR, CI obligatoria, sin force-push, historial lineal (squash merge) | Debe |
| RP-03 | Ramas de vida corta (≤ 2 días), nombradas `tipo/<nº issue>-descripcion` | Debe |
| RP-04 | Cada PR enlaza su issue (`Closes #N`), cita los IDs de requisito afectados y usa la plantilla | Debe |
| RP-05 | Plantillas de issue: tarea, bug y solicitud de plugin; issues en blanco desactivados | Debe |
| RP-06 | Tablero en GitHub Projects (Backlog → Por hacer → En progreso → En revisión → Hecho); prioridad como etiqueta y fase como milestone | Debe |
| RP-07 | CI en cada PR: validar `docker compose config`, YAML y detectar secretos | Debe |
| RP-08 | Títulos de PR en Conventional Commits (pasan a ser el commit en `main`) | Debería |
| RP-09 | Trabajo incompleto fusionado tras un "interruptor" (perfil de Compose o variable), no en ramas largas | Debería |
| RP-10 | Tags de versión en estados probados, para poder volver atrás | Debería |

### Trabajo con IA

| ID | Requisito | Prioridad |
|---|---|---|
| RP-11 | La IA sigue el mismo flujo que una persona: parte de un issue, trabaja en una rama y entrega un PR | Debe |
| RP-12 | El merge a `main` lo hace siempre el admin humano tras revisar | Debe |
| RP-13 | `CLAUDE.md` mantiene el contexto y las reglas para la IA, versionado con el código | Debe |
| RP-14 | Las decisiones tomadas durante una tarea quedan escritas en el PR o en este documento, no solo en la conversación | Debe |
| RP-15 | Los PRs hechos con IA llevan la etiqueta `ia`; la autoría de commits y PRs es solo del admin (sin trailers ni firmas de IA) | Debería |

## 11. Supuestos y pendientes

**Supuestos**
- Todos los jugadores tienen cuenta oficial de Minecraft Java.
- Presupuesto ≈ 0.
- Al principio hay un solo admin (tú).

**Pendientes antes de implementar**
1. Especificaciones de la PC Linux, para compararlas con §6.
2. ✅ Conexión externa: decidido playit.gg con Proxy Protocol (2026-12-05); ya no hace falta confirmar el CGNAT (§8).
3. ✅ Reglas de juego: decididas el 2026-12-04 (§5 de [CONFIGURACION.md](CONFIGURACION.md)). Faltan las normas de convivencia (#11).
4. Confirmar los plugins "Debería"/"Podría" (economía, mapa web, Discord).
5. Nombre del server y dirección que usarán los jugadores.
