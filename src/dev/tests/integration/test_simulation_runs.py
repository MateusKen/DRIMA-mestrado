import random
import unittest

from dev.tests.support import (
    DIRECTION_VECTORS, FakeTrueRNGDevice, SimulationTestCase, attached_true_rng, build_history, direction_pattern,
    make_agent, make_world, snapshot, spawned_world, step_between, uniform_pattern,
)
from lib.io import true_rng
from lib.models import World
from lib.simulation import AgentSpawner, WorldUpdater

RUN_MODES = [
    ("synchronous", True, 1),
    ("asynchronous one agent", False, 1),
    ("asynchronous three agents", False, 3),
    ("asynchronous every agent", False, 15),
]


class SimulationInvariantsMixin:
    def assertHistoryKeepsTheModel(self, world, history):
        first = history[0]
        names = [agent.nome for agent in first]
        kinds = {agent.nome: agent.tipo for agent in first}
        delta_ps = {agent.nome: agent.delta_p for agent in first}
        deterministic = {agent.nome: list(agent.padrao_movimento) for agent in first if agent.tipo == "D"}
        for step, frame in enumerate(history):
            with self.subTest(step=step):
                self.assertEqual([agent.nome for agent in frame], names)
                for agent in frame:
                    self.assertEqual(agent.tipo, kinds[agent.nome])
                    self.assertEqual(agent.delta_p, delta_ps[agent.nome])
                    self.assertTrue(0 <= agent.posicao[0] < world.largura)
                    self.assertTrue(0 <= agent.posicao[1] < world.altura)
                    self.assertValidPattern(agent.padrao_movimento)
                    if agent.tipo == "D":
                        self.assertEqual(agent.padrao_movimento, deterministic[agent.nome])


class LongRunTest(SimulationInvariantsMixin, SimulationTestCase):
    def test_every_mode_keeps_agents_patterns_and_positions_valid(self):
        for delta_p_mode in ("Global", "Local"):
            for label, synchronous, sub_iterations in RUN_MODES:
                with self.subTest(delta_p_mode=delta_p_mode, mode=label):
                    world = spawned_world(seed=50, delta_p_mode=delta_p_mode)
                    self.assertEqual({agent.tipo for agent in world.agentes}, {"D", "R"})
                    random.seed(51)

                    history = build_history(world, 80, synchronous, sub_iterations)

                    self.assertEqual(len(history), 81)
                    self.assertHistoryKeepsTheModel(world, history)
                    changed = [
                        agent.nome for agent, start in zip(history[-1], history[0])
                        if agent.padrao_movimento != start.padrao_movimento
                    ]
                    self.assertTrue(changed)
                    self.assertTrue(all(name.startswith("R") for name in changed))

    def test_same_seed_repeats_the_history_and_another_seed_does_not(self):
        def run(seed, synchronous):
            world = spawned_world(seed=52)
            random.seed(seed)
            return [snapshot(frame) for frame in build_history(world, 30, synchronous, 2)]

        for synchronous in (True, False):
            with self.subTest(synchronous=synchronous):
                self.assertEqual(run(1, synchronous), run(1, synchronous))
                self.assertNotEqual(run(1, synchronous), run(2, synchronous))

    def test_empty_world_produces_empty_frames(self):
        world = make_world()

        for synchronous in (True, False):
            with self.subTest(synchronous=synchronous):
                world.estados = [[]]
                self.assertEqual(build_history(world, 4, synchronous), [[], [], [], [], []])

    def test_synchronous_updater_records_the_same_frames_as_the_history(self):
        world = spawned_world(seed=53)
        live = World(world.largura, world.altura, world.delta_p_det, world.delta_p_rand)
        live.agentes = [agent.clone() for agent in world.estados[0]]

        random.seed(54)
        history = build_history(world, 10)
        random.seed(54)
        WorldUpdater.update_synchronously_multiple(live, 10)

        self.assertEqual([snapshot(frame) for frame in live.estados], [snapshot(frame) for frame in history[1:]])


class DeterministicTrajectoryTest(SimulationTestCase):
    def test_deterministic_agents_follow_their_direction_in_synchronous_mode(self):
        world = spawned_world(seed=55, width=9, height=7, count=20)
        random.seed(56)

        history = build_history(world, 40)

        for index, start in enumerate(history[0]):
            if start.tipo != "D":
                continue
            dx, dy = DIRECTION_VECTORS[start.padrao_movimento.index(1.0)]
            for step, frame in enumerate(history):
                expected = ((start.posicao[0] + dx * step) % 9, (start.posicao[1] + dy * step) % 7)
                self.assertEqual(frame[index].posicao, expected)

    def test_asynchronous_steps_change_at_most_the_drawn_number_of_agents(self):
        for sub_iterations in (1, 2, 5):
            with self.subTest(sub_iterations=sub_iterations):
                world = spawned_world(seed=57, count=12)
                random.seed(58)
                history = build_history(world, 40, synchronous=False, sub_iterations=sub_iterations)
                for before, after in zip(history, history[1:]):
                    touched = [
                        old.nome for old, new in zip(before, after)
                        if old.posicao != new.posicao or old.padrao_movimento != new.padrao_movimento
                    ]
                    self.assertLessEqual(len(touched), sub_iterations)
                    for old, new in zip(before, after):
                        if old.tipo == "D":
                            step = step_between(old.posicao, new.posicao, world.largura, world.altura)
                            self.assertIn(step, ((0, 0), DIRECTION_VECTORS[old.padrao_movimento.index(1.0)]))


class ConvergenceTest(SimulationTestCase):
    def resting_pair(self, delta_p_mode="Global", leader_delta_p=0.5):
        leader = make_agent("D01", "D", (1, 1), direction_pattern("X"), leader_delta_p)
        follower = make_agent("R01", "R", (0, 0), uniform_pattern(), 0.05)
        world = make_world(3, 3, [leader, follower], delta_p_mode=delta_p_mode)
        world.estados = [[agent.clone() for agent in world.agentes]]
        return world

    def stay_weights(self, history):
        return [frame[1].padrao_movimento[8] for frame in history]

    def test_random_agent_converges_to_a_resting_deterministic_agent(self):
        for label, synchronous, steps in (("synchronous", True, 60), ("asynchronous", False, 300)):
            with self.subTest(mode=label):
                random.seed(59)
                history = build_history(self.resting_pair(), steps, synchronous)
                weights = self.stay_weights(history)
                self.assertTrue(all(later >= earlier for earlier, later in zip(weights, weights[1:])))
                self.assertGreater(weights[-1], 0.9999)
                self.assertEqual(history[-1][0].posicao, (1, 1))

    def test_synchronous_step_uses_the_configured_delta_p(self):
        for delta_p_mode, expected_delta_p in (("Global", 0.3), ("Local", 0.5)):
            with self.subTest(delta_p_mode=delta_p_mode):
                random.seed(60)
                history = build_history(self.resting_pair(delta_p_mode), 1)
                self.assertAlmostEqual(self.stay_weights(history)[1], (1 / 9 + expected_delta_p) / (1 + expected_delta_p))


class TrueRngPipelineTest(SimulationInvariantsMixin, SimulationTestCase):
    def test_whole_pipeline_runs_on_the_hardware_generator(self):
        device = FakeTrueRNGDevice(seed=61)
        untouched = random.getstate()

        with attached_true_rng(device):
            ok, _ = true_rng.set_enabled(True)
            self.assertTrue(ok)
            world = World(7, 6, 0.3, 0.1)
            spawner = AgentSpawner(world)
            for _ in range(12):
                spawner.spawn_randomly_true_rng()
            world.estados = [[agent.clone() for agent in world.agentes]]
            synchronous = build_history(world, 25, use_true_rng=True)
            asynchronous_world = World(7, 6, 0.3, 0.1, delta_p_mode="Local")
            asynchronous_world.estados = [[agent.clone() for agent in world.estados[0]]]
            asynchronous = build_history(asynchronous_world, 25, synchronous=False, sub_iterations=3, use_true_rng=True)
            served = device.bytes_served
            true_rng.set_enabled(False)

        self.assertEqual(random.getstate(), untouched)
        self.assertGreater(served, 0)
        self.assertFalse(device.ports[0].is_open)
        self.assertEqual(len({agent.posicao for agent in world.estados[0]}), 12)
        self.assertHistoryKeepsTheModel(world, synchronous)
        self.assertHistoryKeepsTheModel(asynchronous_world, asynchronous)


if __name__ == "__main__":
    unittest.main()
