import gzip
import json
import tempfile
import unittest
from pathlib import Path

from dev.tests.support import direction_pattern, make_agent, make_world, quiet
from lib.io import file_handler
from lib.models import World

DEFAULT_CONFIG = {
    "largura_da_grade": 20, "altura_da_grade": 20, "delta_p_deterministico": 0.5,
    "delta_p_aleatorio": 0.2, "numero_de_iteracoes": 100, "modo_da_interacao": 0,
    "delta_p_mode": "Global", "async_sub_iterations": 1, "usar_truerng": False,
}


def sample_config(**overrides):
    config = {
        "largura_da_grade": 6, "altura_da_grade": 4, "delta_p_deterministico": 0.3,
        "delta_p_aleatorio": 0.1, "numero_de_iteracoes": 2, "modo_da_interacao": 1,
        "delta_p_mode": "Local", "async_sub_iterations": 2, "usar_truerng": False,
    }
    config.update(overrides)
    return config


def sample_world():
    world = make_world(6, 4, [
        make_agent("D01", "D", (0, 1), direction_pattern("E"), 0.45),
        make_agent("R01", "R", (5, 3), [0.1, 0.2, 0.3, 0.05, 0.05, 0.1, 0.1, 0.05, 0.05], 0.0123456789),
    ])
    world.estados = [[agent.clone() for agent in world.agentes]]
    world.agentes[0].posicao = (1, 1)
    world.estados.append([agent.clone() for agent in world.agentes])
    return world


def expected_states(world):
    return [
        [
            {"nome": agent.nome, "tipo": agent.tipo, "posicao": list(agent.posicao),
             "padrao_movimento": agent.padrao_movimento, "delta_p": agent.delta_p}
            for agent in state
        ]
        for state in world.estados
    ]


class TemporaryFolderTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class ConfigFileTest(TemporaryFolderTestCase):
    def test_missing_file_returns_the_default_config(self):
        self.assertEqual(file_handler.load_config(str(self.folder / "missing.json")), DEFAULT_CONFIG)

    def test_save_then_load_returns_the_same_config(self):
        path = str(self.folder / "drima.json")
        config = sample_config(usar_truerng=True)

        file_handler.save_config(config, path)

        self.assertEqual(file_handler.load_config(path), config)

    def test_saved_config_is_indented_json(self):
        path = self.folder / "drima.json"

        file_handler.save_config({"largura_da_grade": 3}, str(path))

        self.assertEqual(path.read_text(), json.dumps({"largura_da_grade": 3}, indent=2))

    def test_load_fills_only_the_missing_optional_keys(self):
        path = self.folder / "old.json"
        path.write_text(json.dumps({"largura_da_grade": 9, "delta_p_mode": "Local"}))

        config = file_handler.load_config(str(path))

        self.assertEqual(config, {
            "largura_da_grade": 9, "delta_p_mode": "Local", "async_sub_iterations": 1, "usar_truerng": False,
        })

    def test_load_world_builds_the_world_from_the_config(self):
        path = str(self.folder / "drima.json")
        file_handler.save_config(sample_config(), path)

        world = file_handler.load_world(path)

        self.assertIsInstance(world, World)
        self.assertEqual(
            (world.largura, world.altura, world.delta_p_det, world.delta_p_rand, world.delta_p_mode),
            (6, 4, 0.3, 0.1, "Local"),
        )
        self.assertEqual((world.agentes, world.estados), ([], []))

    def test_load_world_without_a_file_uses_the_defaults(self):
        world = file_handler.load_world(str(self.folder / "missing.json"))

        self.assertEqual(
            (world.largura, world.altura, world.delta_p_det, world.delta_p_rand, world.delta_p_mode),
            (20, 20, 0.5, 0.2, "Global"),
        )


class JsonWorldFileTest(TemporaryFolderTestCase):
    def test_save_writes_config_and_every_state(self):
        world, config = sample_world(), sample_config()
        path = self.folder / "world.json"

        file_handler.save_world_json(world, config, str(path))

        self.assertEqual(json.loads(path.read_text()), {"config": config, "states": expected_states(world)})

    def test_load_returns_config_and_states(self):
        world, config = sample_world(), sample_config()
        path = str(self.folder / "world.json")
        file_handler.save_world_json(world, config, path)

        loaded = file_handler.load_world_json(path)

        self.assertIsInstance(loaded, tuple)
        self.assertEqual(loaded, (config, expected_states(world)))

    def test_world_without_states_saves_an_empty_list(self):
        path = str(self.folder / "empty.json")

        file_handler.save_world_json(make_world(), {"largura_da_grade": 1}, path)

        self.assertEqual(file_handler.load_world_json(path), ({"largura_da_grade": 1}, []))

    def test_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            file_handler.load_world_json(str(self.folder / "missing.json"))


class GzippedWorldFileTest(TemporaryFolderTestCase):
    def test_save_writes_gzip_compressed_json(self):
        world, config = sample_world(), sample_config()
        path = self.folder / "world.gz"

        with quiet() as output:
            file_handler.save_world_json_gzipped(world, config, str(path))

        raw = path.read_bytes()
        self.assertEqual(raw[:2], b"\x1f\x8b")
        self.assertEqual(json.loads(gzip.decompress(raw).decode("utf-8")), {"config": config, "states": expected_states(world)})
        self.assertIn(str(path), output.getvalue())

    def test_load_returns_a_dict_with_config_and_states(self):
        world, config = sample_world(), sample_config()
        path = str(self.folder / "world.gz")

        with quiet() as output:
            file_handler.save_world_json_gzipped(world, config, path)
            loaded = file_handler.load_world_json_gzipped(path)

        self.assertIsInstance(loaded, dict)
        self.assertEqual(loaded, {"config": config, "states": expected_states(world)})
        self.assertIn("carregados", output.getvalue())

    def test_load_fills_the_missing_optional_config_keys(self):
        path = str(self.folder / "old.gz")
        old_config = {"largura_da_grade": 6, "altura_da_grade": 4, "delta_p_mode": "Local"}

        with quiet():
            file_handler.save_world_json_gzipped(sample_world(), old_config, path)
            loaded = file_handler.load_world_json_gzipped(path)

        self.assertEqual(loaded["config"], {**old_config, "async_sub_iterations": 1, "usar_truerng": False})

    def test_file_without_config_is_returned_as_is(self):
        path = self.folder / "states_only.gz"
        path.write_bytes(gzip.compress(json.dumps({"states": [[]]}).encode("utf-8")))

        with quiet():
            loaded = file_handler.load_world_json_gzipped(str(path))

        self.assertEqual(loaded, {"states": [[]]})

    def test_missing_file_raises(self):
        missing = str(self.folder / "missing.gz")

        with self.assertRaises(FileNotFoundError) as caught:
            file_handler.load_world_json_gzipped(missing)

        self.assertIn(missing, str(caught.exception))

    def test_float_values_survive_exactly(self):
        world = make_world(3, 3, [make_agent("R01", "R", (2, 2), [1 / 3, 1 / 7, 1 / 11, 0.1 + 0.2, 0, 0, 0, 0, 0], 1 / 3)])
        world.estados = [[agent.clone() for agent in world.agentes]]
        path = str(self.folder / "floats.gz")

        with quiet():
            file_handler.save_world_json_gzipped(world, {}, path)
            loaded = file_handler.load_world_json_gzipped(path)

        saved_agent = loaded["states"][0][0]
        self.assertEqual(saved_agent["padrao_movimento"], world.agentes[0].padrao_movimento)
        self.assertEqual(saved_agent["delta_p"], 1 / 3)


if __name__ == "__main__":
    unittest.main()
