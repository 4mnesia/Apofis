# Backups — Apofis

Requisitos: RF-14 a RF-16, RNF-03 (pérdida máxima ≤ 1 h) y RNF-04 (restauración ≤ 30 min). Servicio `backup` en [docker-compose.yml](../docker-compose.yml), con la imagen `itzg/mc-backup`.

## Qué se copia y cuándo

| | |
|---|---|
| **Frecuencia** | Cada hora mientras el server está encendido; la primera, 5 minutos después de arrancar |
| **Qué** | Todo `data/` (mundos y datos de los plugins: claims, registros de CoreProtect, rangos), sin los `.jar`, la caché ni los logs, que se recuperan solos |
| **Cómo** | Por RCON pausa el guardado automático del server, fuerza un guardado, copia y lo reactiva, para que la copia sea coherente aunque haya gente jugando |
| **Formato** | `tar` comprimido con zstd, en `backups/`. `backups/latest.tar.zst` apunta siempre a la última copia |
| **Retención** | Los de los últimos 7 días, con un máximo de 48 copias |
| **Al apagar** | `apofis stop` hace un backup final y lo copia a tu PC de administración antes de apagar |
| **Copia fuera del server** | En tu PC de administración (Windows o Linux), en `CarpetaBackups` de `~/.apofis.json` (por defecto `~/apofis-backups`). Se conservan las 30 más recientes (`MaxCopiasLocales`) |

`backups/` está fuera de git. Lo ideal es que esté en **otro disco** distinto del de `data/`: basta con montar ese disco en la carpeta `backups/` del repo.

## Copia en tu PC de administración (RF-15)

Si el disco o la PC del server fallan, las copias de `backups/` se perderían con ellas. Por eso la CLI las copia a tu PC:

- **`apofis backups`:** descarga por `scp` las copias que aún no tienes y borra las más antiguas por encima del límite. Una descarga cortada no se da por buena: se guarda primero como `.parcial`.
- **`apofis stop`:** lo hace solo, tras el backup final.

Para restaurar desde tu PC, primero sube la copia al server (`scp <copia> apofis:~/apofis/backups/`) y sigue los pasos de [Restaurar](#restaurar).

**Por qué no se pausan los backups sin jugadores:** la opción `PAUSE_IF_NO_PLAYERS` consulta el puerto del juego, y con Proxy Protocol (ADR-006) el server rechaza esa consulta: los backups se detendrían sin avisar. Como el server es bajo demanda, solo está encendido mientras se juega.

## Backup manual

```sh
docker compose exec backup backup now
```

Con la CLI: `apofis backup` (y `apofis backups` para traerla a tu PC).

## Restaurar

> ⚠️ Restaurar **sustituye el mundo actual** por el de la copia. Se pierde lo jugado después de esa copia. La carpeta actual no se borra: se aparta por si hay que volver atrás.

En la PC del server, desde la carpeta del repo:

```sh
ls -lh backups/                              # elige la copia (o usa latest.tar.zst)
docker compose stop mc backup
mv data "data.antes-de-restaurar-$(date +%Y%m%d-%H%M)"
mkdir data
tar -xf backups/latest.tar.zst -C data       # o el archivo elegido
docker compose up -d
docker compose logs -f mc                    # espera a "Done"
```

Al arrancar, la imagen vuelve a descargar Paper y los plugins (los `.jar` no van en las copias). Cuando compruebes en el juego que todo está bien, puedes borrar `data.antes-de-restaurar-*`.

**Probado en la CI:** cada PR hace un backup, aparta `data/`, restaura la copia y comprueba que la semilla del mundo es la misma. El tiempo de restauración queda en el log de la prueba de arranque.
