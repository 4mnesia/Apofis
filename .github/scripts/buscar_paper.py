#!/usr/bin/env python3
"""Busca versiones nuevas de Paper (#78, ADR-008). Lo ejecuta cada día el workflow "Paper".

- Build estable más nueva para la versión de Minecraft actual: abre un issue y un PR que
  cambia PAPER_BUILD en docker-compose.yml. La CI del PR arranca el server con esa build.
- Versión de Minecraft más nueva con alguna build estable: solo abre un issue, porque
  subir de versión no tiene vuelta atrás para el mundo y hay que revisar los plugins.

Variables de entorno:
- GH_TOKEN: token para gh y git. Con el del admin (secreto ACTUALIZADOR_TOKEN) el PR lanza
  la CI; GitHub no la lanza para los PR creados con el GITHUB_TOKEN del workflow.
- PUEDE_ABRIR_PR=true: hay token del admin, así que se abre el PR además del issue.
- SIMULAR=1: solo muestra lo que haría.

Guía: docs/ACTUALIZACIONES.md
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

API = "https://fill.papermc.io/v3/projects/paper"
COMPOSE = Path("docker-compose.yml")
# El único autor de los commits es el admin (CLAUDE.md)
AUTOR_NOMBRE = "4mnesia"
AUTOR_CORREO = "134973064+4mnesia@users.noreply.github.com"
ETIQUETAS = "tipo:tarea,area:infra"


# ---------------------------------------------------------------- lógica pura


def valor_compose(texto: str, clave: str) -> str:
    """Valor de una variable del servicio en docker-compose.yml (p. ej. VERSION: "26.3")."""
    coincidencia = re.search(rf'^\s*{clave}:\s*"?([^"\n]+?)"?\s*$', texto, re.M)
    if not coincidencia:
        raise SystemExit(f"No encontré {clave} en {COMPOSE}")
    return coincidencia.group(1)


def cambiar_build(texto: str, build: int) -> str:
    """docker-compose.yml con PAPER_BUILD cambiado, sin tocar nada más."""
    nuevo, cambios = re.subn(r'^(\s*PAPER_BUILD:\s*)"?\d+"?', rf'\g<1>"{build}"', texto, flags=re.M)
    if cambios != 1:
        raise SystemExit(f"Esperaba una línea PAPER_BUILD en {COMPOSE} y encontré {cambios}")
    return nuevo


def ultima_estable(builds: list[dict]) -> int | None:
    ids = [b["id"] for b in builds if b.get("channel") == "STABLE"]
    return max(ids) if ids else None


def es_version_final(version: str) -> bool:
    """26.4.1 sí; 26.4-rc-2 o 26.4-pre-1 no."""
    return re.fullmatch(r"\d+(\.\d+)+", version) is not None


def version_nueva(proyecto: dict, actual: str, tiene_estable) -> str | None:
    """La versión más nueva con build estable, si es más nueva que la actual.

    La API lista las versiones de la más nueva a la más vieja; al llegar a la actual se para.
    """
    for grupo in proyecto["versions"].values():
        for version in grupo:
            if version == actual:
                return None
            if es_version_final(version) and tiene_estable(version):
                return version
    return None


def novedades(builds: list[dict], desde: int, hasta: int) -> str:
    """Lista de cambios de las builds (desde, hasta], para la descripción del PR."""
    lineas = []
    for build in sorted(builds, key=lambda b: b["id"]):
        if desde < build["id"] <= hasta:
            for commit in build.get("commits", []):
                mensaje = commit.get("message", "").strip().splitlines()[0] if commit.get("message") else ""
                lineas.append(f"- Build {build['id']}: {mensaje}")
    return "\n".join(lineas) or "- (Paper no publicó la lista de cambios)"


# ------------------------------------------------------------------- acciones


def simular() -> bool:
    return os.environ.get("SIMULAR") == "1"


def leer_json(url: str):
    # PaperMC pide un User-Agent que identifique al proyecto
    pedido = urllib.request.Request(url, headers={"User-Agent": "apofis (github.com/4mnesia/Apofis)"})
    with urllib.request.urlopen(pedido, timeout=30) as respuesta:
        return json.load(respuesta)


def builds_de(version: str) -> list[dict]:
    return leer_json(f"{API}/versions/{version}/builds")


def ejecutar(*argumentos: str) -> str:
    return subprocess.run(argumentos, check=True, text=True, capture_output=True).stdout.strip()


def issue_abierto(titulo: str) -> str | None:
    """URL del issue abierto con ese título exacto, si existe."""
    salida = ejecutar("gh", "issue", "list", "--state", "open", "--search", f'"{titulo}" in:title',
                      "--json", "title,url")
    return next((i["url"] for i in json.loads(salida) if i["title"] == titulo), None)


def abrir_issue(titulo: str, cuerpo: str) -> str:
    existente = issue_abierto(titulo)
    if existente:
        print(f"Ya existe: {existente}")
        return existente
    if simular():
        print(f"[simulación] abriría el issue «{titulo}»")
        return "https://github.com/simulacion/issues/0"
    url = ejecutar("gh", "issue", "create", "--title", titulo, "--body", cuerpo, "--label", ETIQUETAS,
                   "--assignee", AUTOR_NOMBRE)
    print(f"Issue abierto: {url}")
    return url


def proponer_build(version: str, actual: int, nueva: int, builds: list[dict]) -> None:
    rama = f"chore/paper-{version}-build-{nueva}"
    if json.loads(ejecutar("gh", "pr", "list", "--head", rama, "--state", "all", "--json", "number")):
        print(f"La build {nueva} ya se propuso (rama {rama}); no se repite.")
        return
    cambios = novedades(builds, actual, nueva)
    url_issue = abrir_issue(
        f"Actualizar Paper {version} a la build {nueva}",
        f"Paper publicó builds estables nuevas para {version}: de la {actual} a la {nueva}.\n\n"
        f"### Cambios\n\n{cambios}\n\n"
        "Lo abre el workflow **Paper** (#78, ADR-008). Guía: `docs/ACTUALIZACIONES.md`.",
    )
    if os.environ.get("PUEDE_ABRIR_PR") != "true":
        print("::warning::Sin el secreto ACTUALIZADOR_TOKEN solo se abre el issue (docs/ACTUALIZACIONES.md).")
        return
    numero = url_issue.rstrip("/").rsplit("/", 1)[-1]
    if simular():
        print(f"[simulación] abriría el PR desde {rama} con PAPER_BUILD \"{nueva}\" (Closes #{numero})")
        return
    COMPOSE.write_text(cambiar_build(COMPOSE.read_text(encoding="utf-8"), nueva), encoding="utf-8")
    repo = os.environ["GITHUB_REPOSITORY"]
    ejecutar("git", "switch", "-c", rama)
    ejecutar("git", "-c", f"user.name={AUTOR_NOMBRE}", "-c", f"user.email={AUTOR_CORREO}",
             "commit", "-qam", f"chore(deps): Paper {version} build {nueva}")
    ejecutar("git", "push", "-q", f"https://x-access-token:{os.environ['GH_TOKEN']}@github.com/{repo}.git",
             f"HEAD:refs/heads/{rama}")
    cuerpo = (
        f"## Issue\n\nCloses #{numero}\n\n"
        f"## Qué cambia\n\n`PAPER_BUILD` de **{actual}** a **{nueva}** (Paper {version}, canal estable). "
        "Requisitos: RF-01, RF-23.\n\n"
        f"### Cambios de Paper\n\n{cambios}\n\n"
        "## Cómo lo probé\n\nLa prueba de arranque de la CI levanta el server con esta build y comprueba "
        "plugins, reglas, backup y restauración. Tras el merge, el server la aplica (docs/ACTUALIZACIONES.md).\n\n"
        "Abierto por el workflow **Paper** (#78, ADR-008)."
    )
    url_pr = ejecutar("gh", "pr", "create", "--base", "main", "--head", rama, "--title",
                      f"chore(deps): Paper {version} build {nueva}", "--body", cuerpo, "--label", ETIQUETAS,
                      "--assignee", AUTOR_NOMBRE)
    print(f"PR abierto: {url_pr}")
    # Un PR de una build anterior que siga abierto queda sustituido por este
    anteriores = json.loads(ejecutar("gh", "pr", "list", "--state", "open", "--json", "number,headRefName"))
    for pr in anteriores:
        if pr["headRefName"].startswith(f"chore/paper-{version}-build-") and pr["headRefName"] != rama:
            ejecutar("gh", "pr", "close", str(pr["number"]), "--delete-branch",
                     "--comment", f"Sustituido por {url_pr} (build {nueva}).")
            print(f"Cerrado el PR #{pr['number']}, sustituido por la build {nueva}.")


def avisar_version(version: str, actual: str) -> None:
    abrir_issue(
        f"Nueva versión de Minecraft con Paper estable: {version}",
        f"Paper ya tiene builds **estables** para Minecraft {version}. El server está en {actual}.\n\n"
        "Subir de versión no tiene vuelta atrás para el mundo, así que no se propone solo (ADR-008).\n\n"
        "### Antes de subir\n\n"
        "- [ ] Backup guardado fuera de `backups/` (`docs/BACKUPS.md`)\n"
        "- [ ] Los plugins de `MODRINTH_PROJECTS` tienen versión para la nueva\n"
        "- [ ] PR con `VERSION` y `PAPER_BUILD` nuevos, y la prueba de arranque en verde\n"
        "- [ ] Revisar ViaVersion (ADR-007) y CONFIGURACION §1\n\n"
        "Lo abre el workflow **Paper** (#78).",
    )


def main() -> int:
    texto = COMPOSE.read_text(encoding="utf-8")
    version = valor_compose(texto, "VERSION")
    actual = int(valor_compose(texto, "PAPER_BUILD"))
    builds = builds_de(version)
    nueva = ultima_estable(builds)
    print(f"Paper {version}: build actual {actual}, última estable {nueva}")
    if nueva and nueva > actual:
        proponer_build(version, actual, nueva, builds)
    otra = version_nueva(leer_json(API), version, lambda v: ultima_estable(builds_de(v)) is not None)
    if otra:
        print(f"Hay una versión de Minecraft más nueva con Paper estable: {otra}")
        avisar_version(otra, version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
