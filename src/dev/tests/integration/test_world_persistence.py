import gzip
import json
import random
import tempfile
import unittest
from pathlib import Path

from dev.tests.support import (
    SimulationTestCase, build_history, direction_pattern, quiet, rebuild_world, run_step, snapshot, spawned_world,
    world_config,
)
from lib.io import file_handler
from lib.models import Agent, World
from lib.simulation import AgentSpawner


def world_parameters(world):
    return world.largura, world.altura, world.delta_p_det, world.delta_p_rand, world.delta_p_mode


class PersistenceTestCase(SimulationTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def save_and_load_gzipped(self, world, config, name="world.gz"):
        path = str(self.folder / name)
        with quiet():
            file_handler.save_world_json_gzipped(world, config, path)
            return file_handler.load_world_json_gzipped(path)

    def assertSameHistory(self, loaded, original):
        self.assertEqual(world_parameters(loaded), world_parameters(original))
        self.assertEqual(len(loaded.estados), len(original.estados))
        for step, (loaded_frame, original_frame) in enumerate(zip(loaded.estados, original.estados)):
            with self.subTest(step=step):
                self.assertEqual(snapshot(loaded_frame), snapshot(original_frame))
                for agent in loaded_frame:
                    self.assertIsInstance(agent.posicao, tuple)


class SaveAndLoadRoundTripTest(PersistenceTestCase):
    def test_gzipped_world_comes_back_without_losing_anything(self):
        cases = [("Global", True, 1), ("Local", True, 1), ("Global", False, 3), ("Local", False, 1)]
        for delta_p_mode, synchronous, sub_iterations in cases:
            with self.subTest(delta_p_mode=delta_p_mode, synchronous=synchronous):
                world = spawned_world(seed=70, delta_p_mode=delta_p_mode)
                random.seed(71)
                build_history(world, 30, synchronous, sub_iterations)
                config = world_config(world, modo_da_interacao=0 if synchronous else 1, async_sub_iterations=sub_iterations)

                data = self.save_and_load_gzipped(world, config)
                loaded = rebuild_world(data)

                self.assertEqual(data["config"], config)
                self.assertSameHistory(loaded, world)
                self.assertEqual(snapshot(loaded.agentes), snapshot(world.estados[0]))

    def test_plain_json_world_comes_back_without_losing_anything(self):
        world = spawned_world(seed=72)
        random.seed(73)
        build_history(world, 20)
        config = world_config(world)
        path = str(self.folder / "world.json")

        file_handler.save_world_json(world, config, path)
        loaded_config, states = file_handler.load_world_json(path)

        self.assertEqual(loaded_config, config)
        self.assertSameHistory(rebuild_world({"config": loaded_config, "states": states}), world)

    def test_saving_does_not_change_the_world(self):
        world = spawned_world(seed=74)
        random.seed(75)
        build_history(world, 5)
        before = [snapshot(frame) for frame in world.estados]

        self.save_and_load_gzipped(world, world_config(world))
        file_handler.save_world_json(world, world_config(world), str(self.folder / "world.json"))

        self.assertEqual([snapshot(frame) for frame in world.estados], before)
        self.assertTrue(all(isinstance(agent.posicao, tuple) for frame in world.estados for agent in frame))

    def test_reloaded_world_continues_exactly_like_the_original(self):
        world = spawned_world(seed=76)
        random.seed(77)
        build_history(world, 15)
        data = self.save_and_load_gzipped(world, world_config(world))
        generator_state = random.getstate()

        original = World(world.largura, world.altura, world.delta_p_det, world.delta_p_rand, delta_p_mode=world.delta_p_mode)
        original.agentes = [agent.clone() for agent in world.estados[-1]]
        for _ in range(15):
            run_step(original)

        loaded = rebuild_world(data)
        resumed = World(loaded.largura, loaded.altura, loaded.delta_p_det, loaded.delta_p_rand, delta_p_mode=loaded.delta_p_mode)
        resumed.agentes = [agent.clone() for agent in loaded.estados[-1]]
        random.setstate(generator_state)
        for _ in range(15):
            run_step(resumed)

        self.assertEqual(snapshot(resumed.agentes), snapshot(original.agentes))
        self.assertEqual([snapshot(frame) for frame in resumed.estados], [snapshot(frame) for frame in original.estados])

    def test_removed_agent_stays_removed_after_reloading(self):
        world = spawned_world(seed=78)
        random.seed(79)
        build_history(world, 8)
        removed_name = world.estados[0][3].nome
        world.agentes = [agent.clone() for agent in world.estados[0]]

        world.remover_agente(removed_name)
        loaded = rebuild_world(self.save_and_load_gzipped(world, world_config(world)))

        self.assertEqual(len(loaded.estados), 9)
        for frame in loaded.estados:
            self.assertEqual(len(frame), 14)
            self.assertNotIn(removed_name, [agent.nome for agent in frame])


class ConfigAndOldFilesTest(PersistenceTestCase):
    def test_config_file_rebuilds_the_same_world(self):
        world = spawned_world(seed=80, width=11, height=5, delta_p_mode="Local", delta_p_det=0.45, delta_p_rand=0.07)
        path = str(self.folder / "drima.json")
        config = world_config(world, numero_de_iteracoes=250, usar_truerng=True)

        file_handler.save_config(config, path)

        self.assertEqual(file_handler.load_config(path), config)
        self.assertEqual(world_parameters(file_handler.load_world(path)), world_parameters(world))

    def test_old_file_without_optional_values_still_loads_and_runs(self):
        old_config = {"largura_da_grade": 5, "altura_da_grade": 5, "delta_p_deterministico": 0.4,
                      "delta_p_aleatorio": 0.2, "numero_de_iteracoes": 3, "modo_da_interacao": 0}
        frame = [
            {"nome": "D01", "tipo": "D", "posicao": [0, 0], "padrao_movimento": direction_pattern("E")},
            {"nome": "R01", "tipo": "R", "posicao": [1, 0], "padrao_movimento": [1 / 9] * 9},
        ]
        path = self.folder / "old.gz"
        path.write_bytes(gzip.compress(json.dumps({"config": old_config, "states": [frame]}).encode("utf-8")))

        with quiet():
            data = file_handler.load_world_json_gzipped(str(path))
        world = rebuild_world(data)
        random.seed(81)
        build_history(world, 5)

        self.assertEqual(data["config"]["delta_p_mode"], "Global")
        self.assertEqual(data["config"]["async_sub_iterations"], 1)
        self.assertFalse(data["config"]["usar_truerng"])
        self.assertEqual([agent.delta_p for agent in world.estados[0]], [0.1, 0.1])
        self.assertEqual(len(world.estados), 6)
        self.assertGreater(world.estados[-1][1].padrao_movimento[0], 1 / 9)

    @unittest.expectedFailure
    def test_positions_read_straight_from_a_file_still_count_as_occupied(self):
        world = spawned_world(seed=82, width=4, height=4, count=6)
        data = self.save_and_load_gzipped(world, world_config(world))
        loaded = World(4, 4, 0.3, 0.1)
        for item in data["states"][0]:
            loaded.adicionar_agente(Agent(item["nome"], item["tipo"], item["padrao_movimento"], item["posicao"], item["delta_p"]))
        taken = tuple(data["states"][0][0]["posicao"])

        newcomer = AgentSpawner(loaded).spawn("R", [1 / 9] * 9, taken, 0.1)

        self.assertNotEqual(newcomer.posicao, taken)


if __name__ == "__main__":
    unittest.main()
