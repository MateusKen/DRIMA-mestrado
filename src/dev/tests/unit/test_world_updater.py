import random
import types
import unittest
from unittest import mock

from dev.tests.support import (
    DELTA_P_DET, DELTA_P_RAND, SimulationTestCase, additive_update, direction_pattern, make_agent, make_world,
    mixed_world, random_pattern, snapshot,
)
from lib.io import true_rng
from lib.simulation import MovementHandler, WorldUpdater
import lib.simulation.world_updater as world_updater_module


def eastbound_world(count, width=40, height=5):
    agents = [make_agent(f"D{index:02d}", "D", (index * 4, 2), direction_pattern("E")) for index in range(count)]
    return make_world(width, height, agents)


def x_positions(world):
    return {agent.nome: agent.posicao[0] for agent in world.agentes}


def moved_names(before, world):
    return sorted(name for name, x in x_positions(world).items() if x != before[name])


class ScriptedDraws:
    def __init__(self, order=None, neighbor_index=0):
        self.order = order
        self.neighbor_index = neighbor_index
        self.sample_calls = []

    def sample(self, population, k):
        self.sample_calls.append(k)
        return list(self.order if self.order is not None else population)[:k]

    def choice(self, sequence):
        return sequence[self.neighbor_index]


class SynchronousUpdateTest(SimulationTestCase):
    def test_interacts_before_moving(self):
        start_pattern = direction_pattern("X")
        listener = make_agent("R01", "R", (0, 0), start_pattern)
        leaving = make_agent("D01", "D", (1, 0), direction_pattern("E"))
        world = make_world(10, 10, [listener, leaving])
        random.seed(1)

        WorldUpdater.update_synchronously(world)

        self.assertPatternAlmostEqual(listener.padrao_movimento, additive_update(start_pattern, direction_pattern("E"), DELTA_P_DET))
        self.assertEqual(leaving.posicao, (2, 0))

    def test_appends_an_independent_snapshot_of_the_agents(self):
        world = mixed_world(seed=2)
        random.seed(2)

        WorldUpdater.update_synchronously(world)

        self.assertEqual(len(world.estados), 1)
        self.assertEqual(snapshot(world.estados[0]), snapshot(world.agentes))
        for live, saved in zip(world.agentes, world.estados[0]):
            self.assertIsNot(live, saved)
            self.assertIsNot(live.padrao_movimento, saved.padrao_movimento)
        recorded = snapshot(world.estados[0])
        WorldUpdater.update_synchronously(world)
        self.assertEqual(snapshot(world.estados[0]), recorded)

    def test_multiple_appends_one_state_per_iteration(self):
        world = mixed_world(seed=3)
        random.seed(3)

        WorldUpdater.update_synchronously_multiple(world, 0)
        self.assertEqual(world.estados, [])

        WorldUpdater.update_synchronously_multiple(world, 7)
        self.assertEqual(len(world.estados), 7)
        self.assertEqual(snapshot(world.estados[-1]), snapshot(world.agentes))

    def test_every_agent_moves_once_per_step(self):
        world = eastbound_world(5)

        WorldUpdater.update_synchronously(world)

        self.assertEqual(list(x_positions(world).values()), [1, 5, 9, 13, 17])

    def test_same_seed_gives_the_same_history(self):
        def run():
            world = mixed_world(seed=4)
            random.seed(4)
            WorldUpdater.update_synchronously_multiple(world, 15)
            return [snapshot(state) for state in world.estados]

        self.assertEqual(run(), run())

    def test_empty_world_only_records_empty_states(self):
        world = make_world()

        WorldUpdater.update_synchronously_multiple(world, 3)

        self.assertEqual(world.estados, [[], [], []])


class AsynchronousUpdateTest(SimulationTestCase):
    def test_empty_world_does_nothing(self):
        world = make_world()

        WorldUpdater.update_asynchronously(world, 5)
        WorldUpdater.update_asynchronously_true_rng(world, 5)

        self.assertEqual((world.agentes, world.estados), ([], []))

    def test_updates_the_requested_number_of_distinct_agents(self):
        random.seed(5)
        for iterations, expected in ((0, 0), (1, 1), (3, 3), (6, 6), (50, 6)):
            with self.subTest(iterations=iterations):
                world = eastbound_world(6)
                before = x_positions(world)

                WorldUpdater.update_asynchronously(world, iterations)

                moves = [x - before[name] for name, x in x_positions(world).items()]
                self.assertEqual(sum(moves), expected)
                self.assertTrue(all(step in (0, 1) for step in moves))

    def test_does_not_record_states(self):
        world = mixed_world(seed=6)
        random.seed(6)

        WorldUpdater.update_asynchronously(world, 4)
        WorldUpdater.update_asynchronously_multiple(world, 2, 5)

        self.assertEqual(world.estados, [])

    def test_multiple_runs_the_given_number_of_rounds(self):
        random.seed(7)
        world = eastbound_world(6)
        before = x_positions(world)

        WorldUpdater.update_asynchronously_multiple(world, 2, 5)

        self.assertEqual(sum(x - before[name] for name, x in x_positions(world).items()), 10)

    def test_picked_agents_interact_and_move_in_the_drawn_order(self):
        generator = random.Random(40)
        first = make_agent("R01", "R", (0, 0), random_pattern(generator))
        second = make_agent("R02", "R", (1, 0), random_pattern(generator))
        first_before, second_before = list(first.padrao_movimento), list(second.padrao_movimento)
        world = make_world(10, 10, [first, second])
        draws = ScriptedDraws(order=[second, first])

        with mock.patch.object(world_updater_module, "random", draws), \
                mock.patch.object(MovementHandler, "move_agent") as move:
            WorldUpdater.update_asynchronously(world, 2)

        second_after = additive_update(second_before, first_before, DELTA_P_RAND)
        first_after = additive_update(first_before, second_after, DELTA_P_RAND)
        self.assertNotEqual(first_after, additive_update(first_before, second_before, DELTA_P_RAND))
        self.assertPatternAlmostEqual(second.padrao_movimento, second_after)
        self.assertPatternAlmostEqual(first.padrao_movimento, first_after)
        self.assertEqual(move.call_args_list, [mock.call(second, world), mock.call(first, world)])
        self.assertEqual(draws.sample_calls, [2])

    def test_delta_p_follows_the_configured_mode(self):
        cases = [
            ("Global", "D", 0.07, DELTA_P_DET),
            ("Global", "R", 0.07, DELTA_P_RAND),
            ("Local", "D", 0.07, 0.07),
            ("Local", "R", 0.02, 0.02),
        ]
        generator = random.Random(41)
        for mode, kind, neighbor_delta_p, expected_delta_p in cases:
            with self.subTest(mode=mode, neighbor=kind):
                agent = make_agent("R01", "R", (0, 0), random_pattern(generator), delta_p=0.5)
                neighbor = make_agent(f"{kind}02", kind, (0, 1), random_pattern(generator), delta_p=neighbor_delta_p)
                agent_before, neighbor_before = list(agent.padrao_movimento), list(neighbor.padrao_movimento)
                world = make_world(10, 10, [agent, neighbor], delta_p_mode=mode)

                with mock.patch.object(world_updater_module, "random", ScriptedDraws(order=[agent])), \
                        mock.patch.object(MovementHandler, "move_agent"):
                    WorldUpdater.update_asynchronously(world, 1)

                self.assertPatternAlmostEqual(agent.padrao_movimento, additive_update(agent_before, neighbor_before, expected_delta_p))
                self.assertEqual(neighbor.padrao_movimento, neighbor_before)

    def test_agent_without_neighbors_only_moves(self):
        pattern = random_pattern(random.Random(42))
        lonely = make_agent("R01", "R", (0, 0), pattern)
        world = make_world(10, 10, [lonely, make_agent("D01", "D", (5, 5), direction_pattern("N"))])
        draws = ScriptedDraws(order=[lonely])
        draws.choice = mock.Mock(side_effect=AssertionError("no neighbor to draw"))

        with mock.patch.object(world_updater_module, "random", draws), \
                mock.patch.object(MovementHandler, "move_agent") as move:
            WorldUpdater.update_asynchronously(world, 1)

        self.assertEqual(lonely.padrao_movimento, pattern)
        move.assert_called_once_with(lonely, world)

    def test_deterministic_agents_never_change(self):
        random.seed(8)
        for mode in ("Global", "Local"):
            with self.subTest(mode=mode):
                world = mixed_world(seed=8, width=4, height=4, delta_p_mode=mode)
                initial = {agent.nome: list(agent.padrao_movimento) for agent in world.agentes if agent.tipo == "D"}
                for _ in range(40):
                    WorldUpdater.update_asynchronously(world, 3)
                for agent in world.agentes:
                    if agent.tipo == "D":
                        self.assertEqual(agent.padrao_movimento, initial[agent.nome])
                    else:
                        self.assertValidPattern(agent.padrao_movimento)


class TrueRngUpdateTest(SimulationTestCase):
    def test_disabled_true_rng_falls_back_to_the_random_module(self):
        self.assertIs(true_rng.get_generator(), random)

        plain, hardware = mixed_world(seed=9), mixed_world(seed=9)
        random.seed(9)
        WorldUpdater.update_synchronously_multiple(plain, 6)
        random.seed(9)
        WorldUpdater.update_synchronously_multiple_true_rng(hardware, 6)

        self.assertEqual([snapshot(state) for state in hardware.estados], [snapshot(state) for state in plain.estados])

    def test_synchronous_versions_match_for_the_same_stream(self):
        plain, hardware = mixed_world(seed=10), mixed_world(seed=10)
        random.seed(10)
        WorldUpdater.update_synchronously_multiple(plain, 12)

        with mock.patch.object(true_rng, "get_generator", return_value=random.Random(10)):
            WorldUpdater.update_synchronously_multiple_true_rng(hardware, 12)

        self.assertEqual(len(hardware.estados), 12)
        self.assertEqual([snapshot(state) for state in hardware.estados], [snapshot(state) for state in plain.estados])

    def test_asynchronous_versions_match_for_the_same_stream(self):
        plain, hardware = mixed_world(seed=11), mixed_world(seed=11)
        random.seed(11)
        WorldUpdater.update_asynchronously_multiple(plain, 3, 12)

        with mock.patch.object(true_rng, "get_generator", return_value=random.Random(11)):
            WorldUpdater.update_asynchronously_multiple_true_rng(hardware, 3, 12)

        self.assertEqual(hardware.estados, [])
        self.assertEqual(snapshot(hardware.agentes), snapshot(plain.agentes))

    def test_true_rng_versions_do_not_touch_the_random_module(self):
        world = mixed_world(seed=12)
        state = random.getstate()
        forbidden = types.SimpleNamespace(
            choice=mock.Mock(side_effect=AssertionError), choices=mock.Mock(side_effect=AssertionError),
            sample=mock.Mock(side_effect=AssertionError),
        )

        with mock.patch.object(true_rng, "get_generator", return_value=random.Random(12)), \
                mock.patch.object(world_updater_module, "random", forbidden):
            WorldUpdater.update_synchronously_true_rng(world)
            WorldUpdater.update_asynchronously_true_rng(world, 4)

        self.assertEqual(random.getstate(), state)
        self.assertEqual(len(world.estados), 1)


if __name__ == "__main__":
    unittest.main()
