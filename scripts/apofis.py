#!/usr/bin/env python3
"""CLI de administración de Apofis (issues #10, #46, #54, #70, #74 y #80).

Desde la PC del admin opera el server por SSH: funciona igual en Windows, Linux y macOS,
con Python 3.10 o posterior (solo la biblioteca estándar) y el cliente OpenSSH (ssh y
scp). La configuración se lee de ~/.apofis.json (plantilla:
scripts/apofis.config.example.json).

En la propia PC del server funciona sin configuración: usa Docker directamente.
Sin argumentos abre un menú interactivo.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import posixpath
import re
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

RUTA_CONFIG = Path.home() / ".apofis.json"
# Carpeta del repo en la que está esta CLI
REPO = Path(__file__).resolve().parent.parent

# Estado del server en un solo viaje por SSH (ver comando_script).
ESTADO_REMOTO = r"""
id=$(docker compose ps -q mc 2>/dev/null)
if [ -z "$id" ]; then echo "Estado:    apagado"; exit 0; fi
limpiar() { sed -E 's/\x1b\[[0-9;]*m//g; s/§.//g'; }
echo "Estado:    $(docker inspect -f '{{.State.Status}}{{if .State.Health}} ({{.State.Health.Status}}){{end}}' "$id")"
echo "Jugadores: $(docker compose exec -T mc rcon-cli minecraft:list 2>/dev/null | limpiar | head -1)"
echo "TPS:       $(docker compose exec -T mc rcon-cli tps 2>/dev/null | limpiar | head -1)"
echo "RAM:       $(docker stats --no-stream --format '{{.MemUsage}}' "$id")"
echo "Mundo:     $(du -shc data/world data/world_nether data/world_the_end 2>/dev/null | tail -1 | cut -f1)"
echo "Disco:     $(df -h . | awk 'NR==2 {print $4 " libres de " $2}')"
ultimo=$(ls -t backups/ 2>/dev/null | grep -v '^latest' | head -1)
echo "Backup:    ${ultimo:-ninguno}"
tunel=$(docker compose ps -a --format '{{.State}}' tunnel 2>/dev/null | head -1)
echo "Túnel:     ${tunel:-no creado}"
"""

# Terminal del server (#70): el log en vivo y, debajo, los comandos por RCON. Así se ven
# también las respuestas que algunos plugins (LuckPerms, spark) escriben en el log en
# lugar de devolverlas por RCON. El log va en segundo plano, donde bash le da una entrada
# estándar vacía, para no quitarle el teclado a rcon-cli.
CONSOLA = r"""
echo "Terminal de Apofis: escribe comandos sin '/'. Para salir: exit o Ctrl+C (el server sigue encendido)."
docker compose logs -f --tail 20 --no-log-prefix mc &
logs=$!
trap 'kill $logs 2>/dev/null' EXIT
sleep 1
docker compose exec mc rcon-cli
"""

# Nombre de las copias que crea itzg/mc-backup: world-AAAAMMDD-HHMMSS.tar.zst
PATRON_COPIA = re.compile(r"^.+-\d{8}-\d{6}\.(tar\.zst|tar\.gz|tgz)$")


class ErrorApofis(Exception):
    """Error esperado: se muestra al usuario sin traza."""


# ---------------------------------------------------------------- configuración


def normalizar_config(datos: dict, origen: str = "la configuración") -> dict:
    """Valida el JSON de configuración y aplica los valores por defecto.

    Con "Host": "local" la CLI corre en la propia PC del server y no usa SSH.
    """
    local = datos.get("Host") == "local"
    obligatorios = ("Host",) if local else ("Host", "Usuario", "RutaRepo")
    faltan = [campo for campo in obligatorios if not datos.get(campo)]
    if faltan:
        raise ErrorApofis(f"Faltan campos en {origen}: {', '.join(faltan)}")
    carpeta = datos.get("CarpetaBackups") or str(Path.home() / "apofis-backups")
    return {
        "local": local,
        "host": datos["Host"],
        "usuario": datos.get("Usuario") or "",
        "ruta_repo": datos.get("RutaRepo") or str(REPO),
        "puerto": int(datos.get("Puerto") or 22),
        "mac": datos.get("Mac") or "",
        "broadcast": datos.get("Broadcast") or "255.255.255.255",
        "carpeta_backups": Path(carpeta).expanduser(),
        "max_copias": int(datos.get("MaxCopiasLocales") or 1),
    }


def en_el_server(repo: Path = REPO, sistema: str = os.name) -> bool:
    """La CLI corre en la propia PC del server: Linux, el repo con su .env y Docker."""
    return (sistema == "posix" and (repo / "docker-compose.yml").is_file()
            and (repo / ".env").is_file() and shutil.which("docker") is not None)


def cargar_config(ruta: Path = RUTA_CONFIG, repo: Path = REPO) -> dict:
    if not ruta.exists():
        # En la PC del server no hace falta configurar nada: se opera en local (#70)
        if en_el_server(repo):
            return normalizar_config({"Host": "local", "RutaRepo": str(repo)})
        raise ErrorApofis(
            f"No existe {ruta}. Copia scripts/apofis.config.example.json a esa ruta y ajusta los valores."
        )
    try:
        # utf-8-sig: acepta el archivo aunque un editor de Windows le haya puesto BOM
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ErrorApofis(f"{ruta} no es un JSON válido: {error}") from error
    return normalizar_config(datos, str(ruta))


# ------------------------------------------------------------------------- SSH


def destino(cfg: dict) -> str:
    return f"{cfg['usuario']}@{cfg['host']}"


def comando_ssh(cfg: dict, bash: str, interactivo: bool = False) -> list[str]:
    """Comando ssh que ejecuta `bash` en la carpeta del repo, en la PC del server."""
    opciones = ["-t"] if interactivo else ["-o", "BatchMode=yes"]
    remoto = f"cd {shlex.quote(cfg['ruta_repo'])} && {bash}"
    return ["ssh", "-p", str(cfg["puerto"]), *opciones, destino(cfg), remoto]


def comando_servidor(cfg: dict, bash: str, interactivo: bool = False) -> list[str]:
    """Comando que ejecuta `bash` en la carpeta del repo del server: por SSH desde la PC
    del admin, o directamente si la CLI corre en el propio server (#70)."""
    if cfg["local"]:
        return ["bash", "-c", f"cd {shlex.quote(cfg['ruta_repo'])} && {bash}"]
    return comando_ssh(cfg, bash, interactivo)


def exigir_pc_admin(cfg: dict, que: str) -> None:
    if cfg["local"]:
        raise ErrorApofis(f"{que} se hace desde tu PC de administración, no desde el server.")


def ejecutar(argumentos: list[str], capturar: bool = False, teclado: bool = False) -> subprocess.CompletedProcess:
    """Ejecuta un comando. Sin `teclado`, su entrada estándar va vacía: así ni ssh ni
    `docker compose exec -T` se comen lo que escribes en el menú mientras tanto (#74)."""
    try:
        return subprocess.run(
            argumentos, capture_output=capturar, text=True, encoding="utf-8", errors="replace",
            stdin=None if teclado else subprocess.DEVNULL,
        )
    except FileNotFoundError as error:
        pista = " Instala el cliente OpenSSH (ssh y scp)." if argumentos[0] in ("ssh", "scp") else ""
        raise ErrorApofis(f"No se encontró '{argumentos[0]}'.{pista}") from error


def comando_script(script: str) -> str:
    """Comando que ejecuta un script de varias líneas en el server.

    Viaja en base64 para no depender de comillas ni saltos de línea entre sistemas, y
    como argumento de `bash -c`, no por la entrada estándar: `docker compose exec -T`
    lee esa entrada y se tragaría el resto del script (#66).
    """
    codificado = base64.b64encode(script.strip().encode("utf-8")).decode("ascii")
    return f'bash -c "$(echo {codificado} | base64 -d)"'


def remoto(cfg: dict, bash: str, interactivo: bool = False, capturar: bool = False):
    return ejecutar(comando_servidor(cfg, bash, interactivo), capturar, teclado=interactivo)


def ssh_disponible(cfg: dict) -> bool:
    if cfg["local"]:
        return True
    argumentos = ["ssh", "-p", str(cfg["puerto"]), "-o", "BatchMode=yes",
                  "-o", "ConnectTimeout=5", destino(cfg), "true"]
    return ejecutar(argumentos, capturar=True).returncode == 0


def esperar_servidor(cfg: dict, segundos: int = 300) -> bool:
    """Espera a que el server responda por RCON."""
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        prueba = "docker compose exec -T mc rcon-cli minecraft:list >/dev/null 2>&1"
        if remoto(cfg, prueba, capturar=True).returncode == 0:
            return True
        time.sleep(5)
    return False


# ---------------------------------------------------------------- Wake-on-LAN


def paquete_wol(mac: str) -> bytes:
    """Paquete mágico: 6 bytes 0xFF seguidos de la MAC repetida 16 veces."""
    partes = re.split(r"[:-]", mac.strip())
    if len(partes) != 6 or not all(re.fullmatch(r"[0-9A-Fa-f]{2}", p) for p in partes):
        raise ErrorApofis(f"MAC no válida: {mac!r} (formato AA:BB:CC:DD:EE:FF)")
    return b"\xff" * 6 + bytes(int(p, 16) for p in partes) * 16


def enviar_wol(mac: str, broadcast: str) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexion:
        conexion.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        conexion.sendto(paquete_wol(mac), (broadcast, 9))


# ------------------------------------------------------------------- backups


def es_copia(nombre: str) -> bool:
    return bool(PATRON_COPIA.match(nombre)) and not nombre.startswith("latest")


def plan_descargas(remotas: list[str], locales: set[str]) -> list[str]:
    """Copias del server que aún no están en la PC de administración."""
    return sorted(n for n in remotas if es_copia(n) and n not in locales)


def plan_poda(locales: list[str], maximo: int) -> list[str]:
    """Copias locales más antiguas que sobran para quedarse con `maximo`."""
    copias = sorted(n for n in locales if es_copia(n))
    if maximo <= 0 or len(copias) <= maximo:
        return []
    return copias[: len(copias) - maximo]


def descargar_backups(cfg: dict) -> None:
    """Copia a la PC de administración los backups nuevos del server (RF-15, #46)."""
    exigir_pc_admin(cfg, "Copiar los backups a tu PC")
    listado = remoto(cfg, "ls -1 backups/ 2>/dev/null", capturar=True)
    if listado.returncode != 0:
        raise ErrorApofis("No se pudo listar backups/ en el server.")
    carpeta: Path = cfg["carpeta_backups"]
    carpeta.mkdir(parents=True, exist_ok=True)
    locales = {p.name for p in carpeta.iterdir() if p.is_file()}
    nuevas = plan_descargas(listado.stdout.split(), locales)
    for nombre in nuevas:
        origen = posixpath.join(cfg["ruta_repo"], "backups", nombre)
        parcial = carpeta / (nombre + ".parcial")
        copia = ejecutar(["scp", "-P", str(cfg["puerto"]), "-o", "BatchMode=yes",
                          f"{destino(cfg)}:{origen}", str(parcial)])
        if copia.returncode != 0:
            parcial.unlink(missing_ok=True)
            raise ErrorApofis(f"Falló la descarga de {nombre}.")
        # Solo se da por buena al terminar: una descarga cortada no cuenta como copia
        parcial.replace(carpeta / nombre)
        print(f"  descargado {nombre}")
    sobrantes = plan_poda([p.name for p in carpeta.iterdir() if p.is_file()], cfg["max_copias"])
    for nombre in sobrantes:
        (carpeta / nombre).unlink()
    print(f"Backups en {carpeta}: {len(nuevas)} nuevos, {len(sobrantes)} antiguos borrados "
          f"(se guardan los {cfg['max_copias']} más recientes).")


# ---------------------------------------------------------------- pregenerar


def comandos_pregenerar(radio: int) -> list[str]:
    """Comandos de Chunky: el mundo normal alrededor del spawn y el Nether en proporción (÷ 8)."""
    if radio <= 0:
        raise ErrorApofis("El radio debe ser un número de bloques mayor que 0.")
    return [
        "chunky world world", "chunky spawn", f"chunky radius {radio}", "chunky start",
        "chunky world world_nether", "chunky center 0 0", f"chunky radius {max(radio // 8, 1)}", "chunky start",
    ]


# ------------------------------------------------------------------- comandos


def mostrar_estado(cfg: dict) -> None:
    salida = remoto(cfg, comando_script(ESTADO_REMOTO), capturar=True)
    print(salida.stdout, end="")
    if salida.returncode != 0:
        raise ErrorApofis(salida.stderr.strip() or "No se pudo obtener el estado.")


def cmd_wake(cfg: dict, _args) -> None:
    exigir_pc_admin(cfg, "Encender la PC con Wake-on-LAN")
    if not cfg["mac"]:
        raise ErrorApofis("Falta el campo 'Mac' en la configuración para usar Wake-on-LAN.")
    enviar_wol(cfg["mac"], cfg["broadcast"])
    print("Paquete de Wake-on-LAN enviado.")


def cmd_start(cfg: dict, _args) -> None:
    if not ssh_disponible(cfg):
        if not cfg["mac"]:
            raise ErrorApofis("La PC del server no responde por SSH y no hay MAC configurada para despertarla.")
        print("La PC no responde: enviando Wake-on-LAN...")
        enviar_wol(cfg["mac"], cfg["broadcast"])
        limite = time.monotonic() + 180
        while not ssh_disponible(cfg):
            if time.monotonic() > limite:
                raise ErrorApofis("La PC no respondió por SSH en 3 minutos.")
            time.sleep(5)
    print("Levantando el stack...")
    if remoto(cfg, "docker compose up -d").returncode != 0:
        raise ErrorApofis("docker compose up falló. ¿Falta secrets/playit_secret_key? Ver docs/PLAYIT.md.")
    print("Esperando a que Paper esté listo...")
    if not esperar_servidor(cfg):
        raise ErrorApofis("El server no respondió en 5 minutos. Revisa: apofis logs")
    print("Apofis en línea.")
    mostrar_estado(cfg)


def avisar_y_esperar(cfg: dict, que: str, segundos: int) -> None:
    """Avisa en el chat de que el server `que` (se apagará, se reiniciará) y espera."""
    if segundos > 0:
        mensaje = shlex.quote(f"minecraft:say El server {que} en {segundos} segundos")
        remoto(cfg, f"docker compose exec -T mc rcon-cli {mensaje} >/dev/null", capturar=True)
        print(f"Aviso enviado al chat; esperando {segundos} s...")
        time.sleep(segundos)


def cmd_stop(cfg: dict, args) -> None:
    avisar_y_esperar(cfg, "se apagará", args.aviso)
    print("Backup final...")
    if remoto(cfg, "docker compose exec -T backup backup now").returncode != 0:
        print("Aviso: el backup final falló; se apaga igualmente (queda el último backup horario).")
    if cfg["local"]:
        print("El backup queda en backups/. Para copiarlo a tu PC: apofis backups desde ahí.")
    else:
        print("Copiando los backups a esta PC...")
        try:
            descargar_backups(cfg)
        except ErrorApofis as error:
            print(f"Aviso: {error}")
    print("Apagando (Paper guarda el mundo al cerrar)...")
    if remoto(cfg, "docker compose down").returncode != 0:
        raise ErrorApofis("docker compose down falló. Revisa: apofis logs")
    print("Apofis apagado.")
    if args.apagar_pc:
        print("Apagando la PC del server (pedirá tu contraseña de sudo)...")
        remoto(cfg, "sudo shutdown -h now", interactivo=True)


def cmd_restart(cfg: dict, args) -> None:
    avisar_y_esperar(cfg, "se reiniciará", args.aviso)
    print("Reiniciando (Paper guarda el mundo al cerrar)...")
    if remoto(cfg, "docker compose restart mc").returncode != 0:
        raise ErrorApofis("docker compose restart falló. Revisa: apofis logs")
    # El túnel comparte la red de mc: al reiniciarse mc, el túnel debe volver a unirse a ella
    remoto(cfg, "docker compose restart tunnel >/dev/null 2>&1", capturar=True)
    print("Esperando a que Paper esté listo...")
    if not esperar_servidor(cfg):
        raise ErrorApofis("El server no respondió en 5 minutos. Revisa: apofis logs")
    print("Apofis en línea.")


def cmd_status(cfg: dict, _args) -> None:
    mostrar_estado(cfg)


def cmd_console(cfg: dict, _args) -> None:
    remoto(cfg, comando_script(CONSOLA), interactivo=True)


def cmd_logs(cfg: dict, _args) -> None:
    remoto(cfg, "docker compose logs -f --tail 100 mc", interactivo=True)


def cmd_backup(cfg: dict, _args) -> None:
    if remoto(cfg, "docker compose exec -T backup backup now").returncode != 0:
        raise ErrorApofis("El backup falló. ¿Está encendido el server?")
    print("Backup hecho.")


def cmd_backups(cfg: dict, _args) -> None:
    descargar_backups(cfg)


def cmd_pregenerar(cfg: dict, args) -> None:
    if args.pausar:
        comandos = ["chunky pause"]
    elif args.continuar:
        comandos = ["chunky continue"]
    else:
        comandos = comandos_pregenerar(args.radio)
    for comando in comandos:
        rcon(cfg, comando)
    if args.pausar:
        print("Pregeneración pausada. Continúa con: apofis pregenerar --continuar")
    elif args.continuar:
        print("Pregeneración reanudada.")
    else:
        print(f"Pregeneración iniciada: radio {args.radio} en el mundo normal y {max(args.radio // 8, 1)} "
              "en el Nether. Sigue el progreso con: apofis logs")


# Copia del mundo antes de aplicar una actualización (#80): el backup nuevo, guardado fuera
# de backups/ para que no lo reemplace el siguiente backup horario (docs/BACKUPS.md)
COPIA_PREVIA = (
    "docker compose exec -T backup backup now >/dev/null && mkdir -p ~/apofis-guardadas "
    "&& cp -L backups/latest.tar.zst ~/apofis-guardadas/antes-de-actualizar.tar.zst"
)


def cmd_actualizar(cfg: dict, args) -> None:
    """Trae lo último de main al server y lo aplica (#80, ADR-009)."""
    if remoto(cfg, "git fetch -q origin main", capturar=True).returncode != 0:
        raise ErrorApofis("No se pudo consultar GitHub desde el server.")
    locales = remoto(cfg, "git status --porcelain --untracked-files=no", capturar=True).stdout.strip()
    if locales:
        raise ErrorApofis(f"El repo del server tiene cambios locales; no se actualiza:\n{locales}")
    pendientes = remoto(cfg, "git rev-list --count HEAD..origin/main", capturar=True).stdout.strip()
    if pendientes in ("", "0"):
        print("El server ya tiene lo último de main.")
        return
    archivos = remoto(cfg, "git diff --name-only HEAD origin/main", capturar=True).stdout.split()
    # Solo el compose y config/ cambian el server; scripts y docs no piden reiniciar
    reiniciar = any(a == "docker-compose.yml" or a.startswith("config/") for a in archivos)
    encendido = bool(remoto(cfg, "docker compose ps -q --status running mc", capturar=True).stdout.strip())
    if reiniciar and encendido:
        if args.solo_sin_jugadores and not rcon(cfg, "minecraft:list").startswith("There are 0 "):
            print("Hay jugadores conectados: la actualización se deja para otro momento.")
            return
        print("Guardando una copia del mundo en ~/apofis-guardadas/antes-de-actualizar.tar.zst...")
        if remoto(cfg, COPIA_PREVIA).returncode != 0:
            raise ErrorApofis("No se pudo guardar la copia previa; no se actualiza.")
    print(f"Trayendo {pendientes} cambio(s) de main...")
    if remoto(cfg, "git merge -q --ff-only origin/main").returncode != 0:
        raise ErrorApofis("git merge --ff-only falló. Revisa el repo del server.")
    if not reiniciar:
        print("Actualizado. No cambió nada del server, así que no hace falta reiniciar.")
    elif not encendido:
        print("Actualizado. El server está apagado: los cambios se aplican al encenderlo.")
    else:
        print("Aplicando los cambios (se recrea el stack)...")
        if remoto(cfg, "docker compose up -d --force-recreate").returncode != 0:
            raise ErrorApofis("docker compose up falló. Revisa: apofis logs")
        if not esperar_servidor(cfg):
            raise ErrorApofis("El server no respondió en 5 minutos. Revisa: apofis logs")
        print("Actualizado y en línea.")


def rcon(cfg: dict, comando: str) -> str:
    """Manda un comando a la consola del server y devuelve la respuesta, sin colores."""
    resultado = remoto(cfg, f"docker compose exec -T mc rcon-cli {shlex.quote(comando)}", capturar=True)
    if resultado.returncode != 0:
        raise ErrorApofis(f"Falló '{comando}'. ¿Está encendido el server?")
    return limpiar(resultado.stdout)


# ----------------------------------------------------------------------- menú

ESC = "\033["
AMARILLO, AZUL, CIAN, GRIS, ROJO = "1;38;5;220", "1;38;5;33", "38;5;45", "38;5;245", "38;5;203"
# Nombres de perfil de Minecraft: de 3 a 16 letras, números o guion bajo
NOMBRE_VALIDO = re.compile(r"^[A-Za-z0-9_]{3,16}$")
CODIGOS = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|§.")
ICONO = REPO / "config" / "server-icon.png"


def limpiar(texto: str) -> str:
    """Quita los colores de la terminal y los códigos § de Minecraft."""
    return CODIGOS.sub("", texto).strip()


def con_color() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def pintar(texto: str, codigo: str) -> str:
    return f"{ESC}{codigo}m{texto}{ESC}0m" if con_color() else texto


def leer_png(ruta: Path) -> list[list[tuple[int, int, int]]] | None:
    """Píxeles RGB de un PNG de 8 bits (RGB o RGBA, sin entrelazar), o None si no se puede."""
    try:
        datos = ruta.read_bytes()
    except OSError:
        return None
    if datos[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos, idat, cabecera = 8, b"", None
    while pos + 8 <= len(datos):
        largo = int.from_bytes(datos[pos:pos + 4], "big")
        tipo, cuerpo = datos[pos + 4:pos + 8], datos[pos + 8:pos + 8 + largo]
        if tipo == b"IHDR":
            cabecera = struct.unpack(">IIBBBBB", cuerpo)
        elif tipo == b"IDAT":
            idat += cuerpo
        elif tipo == b"IEND":
            break
        pos += 12 + largo
    if cabecera is None:
        return None
    ancho, alto, bits, tipo_color, _, _, entrelazado = cabecera
    canales = {2: 3, 6: 4}.get(tipo_color)
    if bits != 8 or canales is None or entrelazado:
        return None
    try:
        crudo = zlib.decompress(idat)
    except zlib.error:
        return None
    paso = ancho * canales
    if len(crudo) < alto * (paso + 1):
        return None
    filas, anterior = [], bytearray(paso)
    for y in range(alto):
        inicio = y * (paso + 1)
        filtro, fila = crudo[inicio], bytearray(crudo[inicio + 1:inicio + 1 + paso])
        # Deshace el filtro de cada fila (especificación PNG, sección 9)
        for i in range(paso):
            a = fila[i - canales] if i >= canales else 0
            b = anterior[i]
            c = anterior[i - canales] if i >= canales else 0
            if filtro == 1:
                fila[i] = (fila[i] + a) & 255
            elif filtro == 2:
                fila[i] = (fila[i] + b) & 255
            elif filtro == 3:
                fila[i] = (fila[i] + (a + b) // 2) & 255
            elif filtro == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                fila[i] = (fila[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
            elif filtro != 0:
                return None
        filas.append([tuple(fila[x * canales:x * canales + 3]) for x in range(ancho)])
        anterior = fila
    return filas


def portada(ruta: Path = ICONO, lado: int = 32, color: bool | None = None) -> list[str]:
    """El ícono del server (#72) dibujado en la terminal: cada ▀ pinta dos píxeles.

    Al reducir la imagen promedia cada bloque de píxeles, para que una foto se vea suave (#76).
    """
    pixeles = leer_png(ruta)
    if not (con_color() if color is None else color) or not pixeles:
        return []
    paso = min(len(pixeles), len(pixeles[0])) // lado
    if paso < 1:
        return []
    def media(fila: int, columna: int) -> tuple[int, int, int]:
        bloque = [pixeles[fila * paso + dy][columna * paso + dx] for dy in range(paso) for dx in range(paso)]
        return tuple(sum(p[i] for p in bloque) // len(bloque) for i in range(3))

    lineas = []
    for y in range(0, lado, 2):
        celdas = []
        for x in range(lado):
            r1, g1, b1 = media(y, x)
            r2, g2, b2 = media(y + 1, x)
            celdas.append(f"{ESC}38;2;{r1};{g1};{b1}m{ESC}48;2;{r2};{g2};{b2}m▀")
        lineas.append("".join(celdas) + f"{ESC}0m")
    return lineas


def preguntar(texto: str) -> str:
    try:
        return input(texto).strip()
    except EOFError:
        return "0"  # sin más entrada: se sale del menú


def confirmar(texto: str) -> bool:
    return preguntar(f"{texto} [s/N]: ").lower() in ("s", "si", "sí")


def pedir_nombre() -> str | None:
    nombre = preguntar("Nombre del jugador (Enter para cancelar): ")
    if not nombre:
        return None
    if not NOMBRE_VALIDO.match(nombre):
        raise ErrorApofis("Nombre no válido: de 3 a 16 letras, números o _, como en Minecraft.")
    return nombre


def cabecera(cfg: dict, titulo: str) -> None:
    if con_color():
        print(f"{ESC}2J{ESC}H", end="")
    donde = "en la PC del server" if cfg["local"] else f"por SSH a {destino(cfg)}"
    texto = [
        pintar("✦ INCA KOLA SERVER ✦", AMARILLO),
        pintar("Apofis · survival con sabor nacional", GRIS),
        "",
        f"Conectado {donde}",
        "",
        pintar(f"▸ {titulo.upper()}", CIAN),
    ]
    arte = portada() if shutil.get_terminal_size((80, 24)).columns >= 76 else []
    if not arte:
        print("\n".join(texto))
    else:
        margen = (len(arte) - len(texto)) // 2
        for i, linea in enumerate(arte):
            j = i - margen
            print(f"{linea}   {texto[j] if 0 <= j < len(texto) else ''}")
    print()


def elegir(cfg: dict, titulo: str, etiquetas: list[str], salida: str) -> int | None:
    """Muestra un menú numerado y devuelve la opción elegida (desde 0), o None para salir."""
    while True:
        cabecera(cfg, titulo)
        for numero, etiqueta in enumerate(etiquetas, 1):
            print(f"  {pintar(str(numero).rjust(2), AMARILLO)}  {etiqueta}")
        print(f"  {pintar(' 0', GRIS)}  {salida}")
        opcion = preguntar("\nElige una opción: ")
        if opcion == "0":
            return None
        if opcion.isdigit() and 1 <= int(opcion) <= len(etiquetas):
            return int(opcion) - 1
        if opcion:
            print(pintar("Opción no válida.", ROJO))
            preguntar(pintar("Enter para seguir", GRIS))


def submenu(cfg: dict, titulo: str, opciones: list[tuple]) -> None:
    """Cada opción es (etiqueta, acción) o (etiqueta, acción, pausar)."""
    while True:
        elegida = elegir(cfg, titulo, [o[0] for o in opciones], "Volver")
        if elegida is None:
            return
        etiqueta, accion, *resto = opciones[elegida]
        print(pintar(f"\n▸ {etiqueta}\n", CIAN))
        try:
            accion()
        except ErrorApofis as error:
            print(pintar(f"Error: {error}", ROJO))
        except KeyboardInterrupt:
            print()
        if not resto or resto[0]:
            preguntar(pintar("\nEnter para volver al menú", GRIS))


def menu(cfg: dict) -> None:
    """Menú interactivo (#74), al estilo de minecraft-manager. Solo opera: los cambios de
    configuración (reglas, plugins, whitelist activada) van por PR, como todo lo demás."""
    if os.name == "nt":
        os.system("")  # activa los colores en la consola clásica de Windows

    def opciones_de(**valores) -> argparse.Namespace:
        return argparse.Namespace(**valores)

    def mostrar(comando: str) -> None:
        print(rcon(cfg, comando) or "(sin respuesta)")

    def con_nombre(plantilla: str, nota: str = ""):
        def accion() -> None:
            nombre = pedir_nombre()
            if nombre:
                mostrar(plantilla.format(nombre))
                if nota:
                    print(pintar(nota, GRIS))
        return accion

    def aviso_segun_jugadores() -> int:
        # Sin nadie conectado no hace falta esperar al aviso del chat
        return 0 if rcon(cfg, "minecraft:list").startswith("There are 0 ") else 30

    def detener() -> None:
        if confirmar("¿Apagar el server?"):
            cmd_stop(cfg, opciones_de(aviso=aviso_segun_jugadores(), apagar_pc=False))

    def reiniciar() -> None:
        if confirmar("¿Reiniciar el server?"):
            cmd_restart(cfg, opciones_de(aviso=aviso_segun_jugadores()))

    def rango() -> None:
        nombre = pedir_nombre()
        if not nombre:
            return
        grupo = {"1": "default", "2": "mod", "3": "admin"}.get(preguntar("Rango: 1) jugador  2) mod  3) admin: "))
        if not grupo:
            raise ErrorApofis("Opción no válida.")
        rcon(cfg, f"lp user {nombre} parent set {grupo}")
        print(f"Listo: {nombre} pasa a {grupo}. LuckPerms lo confirma en el log (Terminal del server).")

    def actualizar() -> None:
        if confirmar("¿Traer lo último de main? Si cambió la configuración, el server se reinicia"):
            cmd_actualizar(cfg, opciones_de(solo_sin_jugadores=False))

    def pregenerar(pausar: bool = False, continuar: bool = False) -> None:
        if pausar or continuar or confirmar("¿Pregenerar el centro del mapa? Mejor sin nadie jugando"):
            cmd_pregenerar(cfg, opciones_de(radio=3000, pausar=pausar, continuar=continuar))

    def direccion() -> None:
        valor = remoto(cfg, "sed -n 's/^DIRECCION_PUBLICA=//p' .env", capturar=True).stdout.strip()
        if valor:
            print(f"Dirección para tus amigos: {pintar(valor, AMARILLO)}")
        else:
            print("Aún no está anotada: ponla en DIRECCION_PUBLICA, en el .env del server. "
                  "La ves en el panel de playit.")

    def tunel() -> None:
        salida = remoto(cfg, "docker compose ps -a --format '{{.Status}}' tunnel; "
                             "docker compose logs --tail 300 --no-log-prefix tunnel 2>&1 "
                             "| grep -aE 'tunnels loaded|InvalidAgentKey|failed to start' | tail -2",
                        capturar=True).stdout
        salida = re.sub(r"token: [^ }]+", "token: <oculto>", limpiar(salida))
        print(salida or "El túnel no está creado.")

    servidor = [
        ("Ver estado", lambda: cmd_status(cfg, None)),
        ("Terminal del server (log en vivo y comandos)", lambda: cmd_console(cfg, None), False),
        ("Solo logs en vivo", lambda: cmd_logs(cfg, None), False),
        ("Iniciar", lambda: cmd_start(cfg, None)),
        ("Reiniciar", reiniciar),
        ("Detener", detener),
        ("Actualizar (traer lo último de main)", actualizar),
    ]
    if not cfg["local"]:
        servidor.append(("Encender la PC (Wake-on-LAN)", lambda: cmd_wake(cfg, None)))
    nota_env = "Si está en {} del .env del server, quítalo también de ahí o volverá al reiniciar."
    jugadores = [
        ("Ver conectados", lambda: mostrar("minecraft:list")),
        ("Ver whitelist", lambda: mostrar("whitelist list")),
        ("Añadir a la whitelist", con_nombre("whitelist add {}")),
        ("Quitar de la whitelist", con_nombre("whitelist remove {}", nota_env.format("WHITELIST"))),
        ("Dar OP", con_nombre("op {}")),
        ("Quitar OP", con_nombre("deop {}", nota_env.format("OPS"))),
        ("Banear", con_nombre("ban {}")),
        ("Desbanear", con_nombre("pardon {}")),
        ("Cambiar rango (jugador, mod, admin)", rango),
    ]
    mundo = [("Backup ahora", lambda: cmd_backup(cfg, None))]
    if not cfg["local"]:
        mundo.append(("Traer el último backup a esta PC", lambda: cmd_backups(cfg, None)))
    mundo += [
        ("Ver semilla", lambda: mostrar("seed")),
        ("Pregenerar el mapa (radio 3000)", pregenerar),
        ("Pausar la pregeneración", lambda: pregenerar(pausar=True)),
        ("Continuar la pregeneración", lambda: pregenerar(continuar=True)),
    ]
    red = [
        ("Dirección para tus amigos", direccion),
        ("Estado del túnel", tunel),
        ("Panel de playit (web)", lambda: print("https://playit.gg/account/tunnels")),
    ]
    categorias = [("Servidor", servidor), ("Jugadores", jugadores),
                  ("Mundo y backups", mundo), ("Red y túnel", red)]
    while True:
        elegida = elegir(cfg, "Menú principal", [nombre for nombre, _ in categorias], "Salir")
        if elegida is None:
            return
        submenu(cfg, *categorias[elegida])


def cmd_menu(cfg: dict, _args) -> None:
    menu(cfg)


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apofis",
        description="Administra el server de Minecraft Apofis: por SSH desde tu PC, o en el propio "
                    "server. Sin comando abre el menú.",
    )
    sub = parser.add_subparsers(dest="comando", metavar="comando")
    sub.add_parser("menu", help="menú interactivo (también sin comando)").set_defaults(func=cmd_menu)
    sub.add_parser("start", help="enciende la PC si hace falta, levanta el stack y espera a Paper").set_defaults(func=cmd_start)
    stop = sub.add_parser("stop", help="avisa, hace un backup final, lo copia a esta PC y apaga")
    stop.add_argument("--aviso", type=int, default=30, help="segundos de aviso en el chat (0 = sin aviso)")
    stop.add_argument("--apagar-pc", action="store_true", help="apaga también la PC del server")
    stop.set_defaults(func=cmd_stop)
    restart = sub.add_parser("restart", help="avisa en el chat y reinicia el server")
    restart.add_argument("--aviso", type=int, default=30, help="segundos de aviso en el chat (0 = sin aviso)")
    restart.set_defaults(func=cmd_restart)
    sub.add_parser("status", help="estado, jugadores, TPS, RAM, mundo, disco, backup y túnel").set_defaults(func=cmd_status)
    sub.add_parser("console", help="terminal del server: log en vivo y comandos (RCON)").set_defaults(func=cmd_console)
    sub.add_parser("logs", help="logs del server en vivo").set_defaults(func=cmd_logs)
    sub.add_parser("backup", help="backup manual inmediato en el server").set_defaults(func=cmd_backup)
    sub.add_parser("backups", help="copia a esta PC los backups nuevos del server").set_defaults(func=cmd_backups)
    act = sub.add_parser("actualizar", help="trae lo último de main al server y lo aplica, con copia previa")
    act.add_argument("--solo-sin-jugadores", action="store_true",
                     help="no reinicia si hay alguien conectado (lo usa la tarea nocturna)")
    act.set_defaults(func=cmd_actualizar)
    sub.add_parser("wake", help="enciende la PC del server (Wake-on-LAN)").set_defaults(func=cmd_wake)
    preg = sub.add_parser("pregenerar", help="pregenera el centro del mapa con Chunky (sin nadie jugando)")
    preg.add_argument("--radio", type=int, default=3000, help="radio en bloques alrededor del spawn (por defecto 3000)")
    accion = preg.add_mutually_exclusive_group()
    accion.add_argument("--pausar", action="store_true", help="pausa la pregeneración en curso")
    accion.add_argument("--continuar", action="store_true", help="reanuda una pregeneración pausada")
    preg.set_defaults(func=cmd_pregenerar)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Salida en UTF-8 en todos los sistemas, también cuando va por una tubería en Windows
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            # line_buffering: cada línea sale al momento, en orden con la de docker
            flujo.reconfigure(encoding="utf-8", line_buffering=True)
    parser = crear_parser()
    args = parser.parse_args(argv)
    if args.comando is None and not sys.stdin.isatty():
        parser.print_help()  # sin teclado no hay menú posible
        return 2
    try:
        getattr(args, "func", cmd_menu)(cargar_config(), args)
    except ErrorApofis as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
