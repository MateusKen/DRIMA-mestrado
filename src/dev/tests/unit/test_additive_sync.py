import contextlib
import gzip
import io
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dev.tests.support import build_history, spawned_world, world_config
from lib.io import true_rng
from lib.io.file_handler import load_world_json_gzipped, save_world_json_gzipped
from lib.models import Agent, World
from lib.simulation.interactions import InteractionHandler
from lib.simulation.world_updater import WorldUpdater

LEGACY_CONFIG_KEYS = ("delta_p_mode", "async_sub_iterations", "usar_truerng")
DELTA_P_DET = 0.3
DELTA_P_RAND = 0.1
TOLERANCE = 1e-9


def random_pattern(generator):
    weights = [generator.random() for _ in range(9)]
    total = sum(weights)
    return [weight / total for weight in weights]


def additive_update(pattern, neighbor_pattern, delta_p):
    raised = [value + delta_p if value < other else value for value, other in zip(pattern, neighbor_pattern)]
    total = sum(raised)
    return [value / total for value in raised]


def global_delta_p(neighbor):
    return DELTA_P_DET if neighbor.tipo == "D" else DELTA_P_RAND


def build_world(agents, width=12, height=12, delta_p_mode="Global"):
    world = World(width, height, DELTA_P_DET, DELTA_P_RAND, delta_p_mode=delta_p_mode)
    world.agentes = [agent.clone() for agent in agents]
    return world


def cluster_agents(seed):
    generator = random.Random(seed)
    return [
        Agent(f"agent{index}", "D" if index % 3 == 0 else "R", random_pattern(generator), (index % 3, index // 3), 0.1)
        for index in range(9)
    ]


def patterns_by_name(agents):
    return {agent.nome: list(agent.padrao_movimento) for agent in agents}


def load_saved_world(path):
    with contextlib.redirect_stdout(io.StringIO()):
        data = load_world_json_gzipped(str(path))
    config = data["config"]
    world = World(
        config["largura_da_grade"], config["altura_da_grade"],
        config["delta_p_deterministico"], config["delta_p_aleatorio"],
        delta_p_mode=config.get("delta_p_mode", "Global"),
    )
    world.agentes = [
        Agent(item["nome"], item["tipo"], item["padrao_movimento"], tuple(item["posicao"]), item.get("delta_p", 0.1))
        for item in data["states"][0]
    ]
    world.estados = [[agent.clone() for agent in world.agentes]]
    return world


class RecordingGenerator:
    def __init__(self):
        self.source = random.Random(0)
        self.choice_calls = []
        self.choices_calls = 0

    def choice(self, sequence):
        self.choice_calls.append([item.nome for item in sequence])
        return sequence[-1]

    def choices(self, population, weights=None, k=1):
        self.choices_calls += 1
        return self.source.choices(population, weights=weights, k=k)


class AdditiveSynchronousRuleTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(random.setstate, random.getstate())

    def assertPatternAlmostEqual(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for actual_value, expected_value in zip(actual, expected):
            self.assertAlmostEqual(actual_value, expected_value, delta=TOLERANCE)

    def test_shuffling_agents_does_not_change_result_when_each_random_agent_has_one_neighbor(self):
        generator = random.Random(7)
        layout = [
            ("A1", "R", (0, 0)), ("A2", "R", (1, 0)),
            ("B1", "R", (4, 4)), ("B2", "D", (4, 5)),
            ("C1", "R", (8, 8)), ("C2", "R", (9, 9)),
            ("D1", "D", (0, 6)), ("D2", "R", (1, 7)),
        ]
        agents = [Agent(name, kind, random_pattern(generator), position, 0.1) for name, kind, position in layout]
        initial = patterns_by_name(agents)

        reference_world = build_world(agents)
        for agent in reference_world.agentes:
            if agent.tipo == "R":
                self.assertEqual(len(reference_world.get_neighbors(agent)), 1)
        InteractionHandler.handle_all_interactions(reference_world, rng=random.Random(0))
        reference = patterns_by_name(reference_world.agentes)

        for agent in agents:
            if agent.tipo == "R":
                self.assertNotEqual(reference[agent.nome], initial[agent.nome])

        for seed in range(20):
            shuffled_agents = list(agents)
            random.Random(seed).shuffle(shuffled_agents)
            world = build_world(shuffled_agents)
            InteractionHandler.handle_all_interactions(world, rng=random.Random(seed))
            self.assertEqual(patterns_by_name(world.agentes), reference)

    def test_each_random_agent_reads_the_previous_state_of_one_drawn_neighbor(self):
        world = build_world(cluster_agents(seed=11))
        initial = {agent.nome: agent.clone() for agent in world.agentes}
        neighbors_before = {agent.nome: world.get_neighbors(agent) for agent in world.agentes}
        generator = RecordingGenerator()

        with mock.patch("random.choice", side_effect=AssertionError("module random used for the draw")):
            InteractionHandler.handle_all_interactions(world, rng=generator)

        expected_calls = [
            [neighbor.nome for neighbor in neighbors_before[agent.nome]]
            for agent in world.agentes
            if agent.tipo == "R" and neighbors_before[agent.nome]
        ]
        self.assertEqual(generator.choice_calls, expected_calls)

        for agent in world.agentes:
            if agent.tipo == "D":
                self.assertEqual(agent.padrao_movimento, initial[agent.nome].padrao_movimento)
                continue
            drawn = initial[neighbors_before[agent.nome][-1].nome]
            expected = additive_update(initial[agent.nome].padrao_movimento, drawn.padrao_movimento, global_delta_p(drawn))
            self.assertPatternAlmostEqual(agent.padrao_movimento, expected)

    def test_agent_without_neighbors_keeps_its_pattern_and_draws_nothing(self):
        generator = random.Random(5)
        lonely = Agent("lonely", "R", random_pattern(generator), (0, 0), 0.1)
        pair = [
            Agent("left", "D", random_pattern(generator), (6, 6), 0.1),
            Agent("right", "R", random_pattern(generator), (7, 6), 0.1),
        ]
        world = build_world([lonely, *pair])
        recording = RecordingGenerator()

        InteractionHandler.handle_all_interactions(world, rng=recording)

        self.assertEqual(world.agentes[0].padrao_movimento, lonely.padrao_movimento)
        self.assertEqual(recording.choice_calls, [["left"]])

    def test_delta_p_follows_the_configured_mode(self):
        generator = random.Random(9)
        cases = [
            ("Global", "D", 0.07, DELTA_P_DET),
            ("Global", "R", 0.07, DELTA_P_RAND),
            ("Local", "D", 0.07, 0.07),
            ("Local", "R", 0.02, 0.02),
        ]
        for mode, neighbor_kind, neighbor_delta_p, expected_delta_p in cases:
            with self.subTest(delta_p_mode=mode, neighbor=neighbor_kind):
                agent = Agent("agent", "R", random_pattern(generator), (0, 0), 0.5)
                neighbor = Agent("neighbor", neighbor_kind, random_pattern(generator), (1, 0), neighbor_delta_p)
                world = build_world([agent, neighbor], delta_p_mode=mode)

                self.assertEqual(InteractionHandler.select_delta_p(world, neighbor), expected_delta_p)

                InteractionHandler.handle_all_interactions(world, rng=random.Random(0))
                expected = additive_update(agent.padrao_movimento, neighbor.padrao_movimento, expected_delta_p)
                self.assertPatternAlmostEqual(world.agentes[0].padrao_movimento, expected)

    def test_deterministic_agents_never_change_and_patterns_stay_normalized(self):
        for mode in ("Global", "Local"):
            with self.subTest(delta_p_mode=mode):
                generator = random.Random(3)
                agents = [
                    Agent(
                        f"agent{index}", generator.choice("DR"), random_pattern(generator),
                        (generator.randrange(6), generator.randrange(6)), generator.uniform(0.01, 0.3),
                    )
                    for index in range(30)
                ]
                self.assertEqual({agent.tipo for agent in agents}, {"D", "R"})
                world = build_world(agents, width=6, height=6, delta_p_mode=mode)
                initial = patterns_by_name(world.agentes)
                random.seed(5)

                for _ in range(50):
                    WorldUpdater.update_synchronously(world)
                    for agent in world.agentes:
                        self.assertAlmostEqual(sum(agent.padrao_movimento), 1.0, delta=TOLERANCE)
                        self.assertTrue(all(value >= 0 for value in agent.padrao_movimento))
                        if agent.tipo == "D":
                            self.assertEqual(agent.padrao_movimento, initial[agent.nome])

                changed = [agent for agent in world.agentes if agent.padrao_movimento != initial[agent.nome]]
                self.assertTrue(changed)
                self.assertTrue(all(agent.tipo == "R" for agent in changed))

    def test_true_rng_synchronous_update_draws_neighbors_from_the_true_rng_generator(self):
        world = build_world(cluster_agents(seed=13))
        random_agents_with_neighbors = sum(
            1 for agent in world.agentes if agent.tipo == "R" and world.get_neighbors(agent)
        )
        random_agents = sum(1 for agent in world.agentes if agent.tipo == "R")
        generator = RecordingGenerator()

        with mock.patch.object(true_rng, "get_generator", return_value=generator), \
                mock.patch("random.choice", side_effect=AssertionError("module random used for the draw")):
            WorldUpdater.update_synchronously_true_rng(world)

        self.assertEqual(len(generator.choice_calls), random_agents_with_neighbors)
        self.assertEqual(generator.choices_calls, random_agents)
        self.assertEqual(len(world.estados), 1)


class SavedWorldsTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(random.setstate, random.getstate())
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def save_world(self, name, world, config):
        path = self.folder / name
        with contextlib.redirect_stdout(io.StringIO()):
            save_world_json_gzipped(world, config, str(path))
        return path

    def save_legacy_world(self, name, world, config):
        path = self.folder / name
        legacy_config = {key: value for key, value in config.items() if key not in LEGACY_CONFIG_KEYS}
        states = [
            [
                {"nome": agent.nome, "tipo": agent.tipo, "posicao": list(agent.posicao), "padrao_movimento": agent.padrao_movimento}
                for agent in frame
            ]
            for frame in world.estados
        ]
        path.write_bytes(gzip.compress(json.dumps({"config": legacy_config, "states": states}).encode("utf-8")))
        return path

    def write_saved_worlds(self):
        random.seed(0)
        current = spawned_world(seed=90)
        build_history(current, 20)
        local = spawned_world(seed=91, width=11, height=4, count=12, delta_p_mode="Local")
        build_history(local, 20, synchronous=False, sub_iterations=3)
        legacy = spawned_world(seed=92, width=5, height=5, count=6)
        build_history(legacy, 10)
        return [
            (self.save_world("current.gz", current, world_config(current)), "Global"),
            (self.save_world("local_async.gz", local, world_config(local, modo_da_interacao=1, async_sub_iterations=3)), "Local"),
            (self.save_legacy_world("legacy.gz", legacy, world_config(legacy)), "Global"),
        ]

    def test_saved_worlds_still_load_and_run_synchronously(self):
        world_files = self.write_saved_worlds()
        self.assertFalse(true_rng.is_enabled())
        random.seed(1)

        for path, delta_p_mode in world_files:
            with self.subTest(world=path.name):
                world = load_saved_world(path)
                initial = patterns_by_name(world.agentes)
                self.assertTrue(world.agentes)
                self.assertEqual(world.delta_p_mode, delta_p_mode)

                for _ in range(5):
                    WorldUpdater.update_synchronously(world)
                for _ in range(5):
                    WorldUpdater.update_synchronously_true_rng(world)

                self.assertEqual(len(world.estados), 11)
                for agent in world.agentes:
                    self.assertTrue(0 <= agent.posicao[0] < world.largura)
                    self.assertTrue(0 <= agent.posicao[1] < world.altura)
                    if agent.tipo == "D":
                        self.assertEqual(agent.padrao_movimento, initial[agent.nome])
                    else:
                        self.assertAlmostEqual(sum(agent.padrao_movimento), 1.0, delta=1e-6)


if __name__ == "__main__":
    unittest.main()
