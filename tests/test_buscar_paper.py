"""Tests del buscador de versiones de Paper (#78). Solo la lógica: sin red, gh ni git."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".github" / "scripts"))
import buscar_paper  # noqa: E402

COMPOSE = Path(__file__).resolve().parent.parent / "docker-compose.yml"


def build(numero, canal="STABLE", mensajes=("Arreglo",)):
    return {"id": numero, "channel": canal, "commits": [{"message": m + "\n\nDetalle"} for m in mensajes]}


class TestCompose(unittest.TestCase):
    def test_lee_version_y_build_del_compose_real(self):
        texto = COMPOSE.read_text(encoding="utf-8")
        self.assertRegex(buscar_paper.valor_compose(texto, "VERSION"), r"^\d+(\.\d+)+$")
        self.assertRegex(buscar_paper.valor_compose(texto, "PAPER_BUILD"), r"^\d+$")

    def test_cambia_solo_la_build(self):
        texto = COMPOSE.read_text(encoding="utf-8")
        nuevo = buscar_paper.cambiar_build(texto, 9999)
        self.assertEqual(buscar_paper.valor_compose(nuevo, "PAPER_BUILD"), "9999")
        diferencias = [(a, b) for a, b in zip(texto.splitlines(), nuevo.splitlines()) if a != b]
        self.assertEqual(len(diferencias), 1)
        self.assertEqual(diferencias[0][1].strip(), 'PAPER_BUILD: "9999"')

    def test_sin_la_clave_falla_con_mensaje(self):
        with self.assertRaises(SystemExit):
            buscar_paper.valor_compose("services: {}\n", "PAPER_BUILD")


class TestBuilds(unittest.TestCase):
    def test_ultima_estable_ignora_beta_y_alpha(self):
        builds = [build(281, "BETA"), build(280, "ALPHA"), build(279), build(277)]
        self.assertEqual(buscar_paper.ultima_estable(builds), 279)
        self.assertIsNone(buscar_paper.ultima_estable([build(5, "ALPHA")]))

    def test_novedades_solo_de_las_builds_nuevas(self):
        builds = [build(279, mensajes=("Kick duplicados",)), build(278, mensajes=("Arreglo A", "Arreglo B")),
                  build(277, mensajes=("Ya aplicado",))]
        texto = buscar_paper.novedades(builds, 277, 279)
        self.assertEqual(texto.splitlines(), ["- Build 278: Arreglo A", "- Build 278: Arreglo B",
                                              "- Build 279: Kick duplicados"])


class TestVersiones(unittest.TestCase):
    PROYECTO = {"versions": {"26.4": ["26.4.1", "26.4", "26.4-rc-2"], "26.3": ["26.3", "26.3-rc-3"],
                             "26.2": ["26.2"]}}

    def test_sin_estable_en_la_nueva_no_avisa(self):
        self.assertIsNone(buscar_paper.version_nueva(self.PROYECTO, "26.3", lambda v: False))

    def test_avisa_de_la_mas_nueva_con_estable(self):
        estables = {"26.4"}
        self.assertEqual(buscar_paper.version_nueva(self.PROYECTO, "26.3", estables.__contains__), "26.4")
        estables.add("26.4.1")
        self.assertEqual(buscar_paper.version_nueva(self.PROYECTO, "26.3", estables.__contains__), "26.4.1")

    def test_no_mira_versiones_mas_viejas_ni_candidatas(self):
        consultadas = []
        buscar_paper.version_nueva(self.PROYECTO, "26.3", lambda v: consultadas.append(v) or False)
        self.assertEqual(consultadas, ["26.4.1", "26.4"])

    def test_versiones_finales(self):
        self.assertTrue(buscar_paper.es_version_final("26.4.1"))
        for candidata in ("26.4-rc-2", "26.4-pre-1", "26w01a"):
            self.assertFalse(buscar_paper.es_version_final(candidata), candidata)


if __name__ == "__main__":
    unittest.main()
