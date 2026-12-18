import unittest

from dev.tests.support import direction_pattern, make_agent, make_world, snapshot
from lib.models import World


def names(agents):
    return [agent.nome for agent in agents]


class WorldConstructionTest(unittest.TestCase):
    def test_constructor_stores_the_parameters_and_starts_empty(self):
        world = World(12, 7, 0.4, 0.05, delta_p_mode="Local", mobilidade_total=False, interacoes_permitidas=["RD"])

        self.assertEqual((world.largura, world.altura), (12, 7))
        self.assertEqual((world.delta_p_det, world.delta_p_rand), (0.4, 0.05))
        self.assertEqual(world.delta_p_mode, "Local")
        self.assertFalse(world.mobilidade_total)
        self.assertEqual(world.interacoes_permitidas, ["RD"])
        self.assertEqual(world.agentes, [])
        self.assertEqual(world.estados, [])

    def test_constructor_defaults(self):
        world = World(5, 5, 0.5, 0.2)

        self.assertEqual(world.delta_p_mode, "Global")
        self.assertTrue(world.mobilidade_total)
        self.assertEqual(world.interacoes_permitidas, [])

    def test_worlds_do_not_share_their_lists(self):
        first, second = World(5, 5, 0.5, 0.2), World(5, 5, 0.5, 0.2)

        first.agentes.append(make_agent("R01", "R", (0, 0)))
        first.estados.append([])
        first.interacoes_permitidas.append("RR")

        self.assertEqual((second.agentes, second.estados, second.interacoes_permitidas), ([], [], []))

    def test_repr_and_str(self):
        world = make_world(4, 3, [make_agent("R01", "R", (1, 1))])

        self.assertEqual(repr(world), "World(4x3, agentes=1)")
        text = str(world)
        for expected in ("largura=4", "altura=3", "delta_p_deterministico=0.3", "delta_p_aleatorio=0.1", "R01"):
            self.assertIn(expected, text)


class WorldAgentRegistryTest(unittest.TestCase):
    def setUp(self):
        self.world = make_world(10, 10, [
            make_agent("D01", "D", (0, 0), direction_pattern("E")),
            make_agent("R01", "R", (1, 1)),
            make_agent("R02", "R", (2, 2)),
        ])

    def test_add_appends_new_agents_in_order(self):
        self.world.adicionar_agente(make_agent("R03", "R", (3, 3)))

        self.assertEqual(names(self.world.agentes), ["D01", "R01", "R02", "R03"])

    def test_add_ignores_an_agent_whose_name_already_exists(self):
        original = self.world.agentes[1]

        self.world.adicionar_agente(make_agent("R01", "R", (9, 9)))

        self.assertEqual(names(self.world.agentes), ["D01", "R01", "R02"])
        self.assertIs(self.world.agentes[1], original)

    def test_find_returns_the_index_or_minus_one(self):
        self.assertEqual(self.world.encontrar_agente("D01"), 0)
        self.assertEqual(self.world.encontrar_agente("R02"), 2)
        self.assertEqual(self.world.encontrar_agente("R99"), -1)

    def test_find_object_returns_the_agent_or_none(self):
        self.assertIs(self.world.encontrar_agente_obj("R01"), self.world.agentes[1])
        self.assertIsNone(self.world.encontrar_agente_obj("R99"))

    def test_find_many_uses_a_full_regex_match(self):
        self.world.adicionar_agente(make_agent("R01a", "R", (4, 4)))
        self.world.adicionar_agente(make_agent("XR05", "R", (5, 5)))

        self.assertEqual(self.world.encontrar_agentes(r"R\d+"), [1, 2])
        self.assertEqual(self.world.encontrar_agentes(r"D.*"), [0])
        self.assertEqual(self.world.encontrar_agentes("R01"), [1])
        self.assertEqual(self.world.encontrar_agentes("Z.*"), [])

    def test_find_in_state_looks_only_at_that_state(self):
        self.world.estados = [
            [agent.clone() for agent in self.world.agentes],
            [self.world.agentes[2].clone()],
        ]

        self.assertEqual(self.world.encontrar_agente_estado("R02", 0), 2)
        self.assertEqual(self.world.encontrar_agente_estado("R02", 1), 0)
        self.assertEqual(self.world.encontrar_agente_estado("D01", 1), -1)

    def test_remove_takes_the_agent_out_of_the_world_and_of_every_state(self):
        self.world.estados = [[agent.clone() for agent in self.world.agentes] for _ in range(3)]
        self.world.estados[2] = [agent for agent in self.world.estados[2] if agent.nome != "R01"]
        target = self.world.agentes[1]

        removed = self.world.remover_agente("R01")

        self.assertIs(removed, target)
        self.assertEqual(names(self.world.agentes), ["D01", "R02"])
        for state in self.world.estados:
            self.assertEqual(names(state), ["D01", "R02"])

    def test_remove_unknown_name_changes_nothing(self):
        self.world.estados = [[agent.clone() for agent in self.world.agentes]]
        before = (snapshot(self.world.agentes), snapshot(self.world.estados[0]))

        self.assertIsNone(self.world.remover_agente("R99"))
        self.assertEqual((snapshot(self.world.agentes), snapshot(self.world.estados[0])), before)

    def test_is_occupied_checks_every_agent(self):
        self.assertTrue(self.world.is_occupied((0, 0)))
        self.assertTrue(self.world.is_occupied((2, 2)))
        self.assertFalse(self.world.is_occupied((5, 5)))
        self.assertFalse(make_world(3, 3).is_occupied((0, 0)))

    def test_reset_agents_without_states_keeps_the_agents(self):
        before = list(self.world.agentes)

        self.world.reset_agents()

        self.assertEqual(self.world.agentes, before)

    def test_reset_agents_restores_independent_clones_of_the_first_state(self):
        self.world.estados = [[agent.clone() for agent in self.world.agentes]]
        first_state = snapshot(self.world.estados[0])
        for agent in self.world.agentes:
            agent.posicao = (9, 9)
            agent.padrao_movimento[0] = 0.0

        self.world.reset_agents()

        self.assertEqual(snapshot(self.world.agentes), first_state)
        for agent, saved in zip(self.world.agentes, self.world.estados[0]):
            self.assertIsNot(agent, saved)
            self.assertIsNot(agent.padrao_movimento, saved.padrao_movimento)
        self.world.agentes[0].padrao_movimento[0] = 0.5
        self.assertEqual(snapshot(self.world.estados[0]), first_state)


class WorldNeighborhoodTest(unittest.TestCase):
    def neighbor_names(self, world, agent, radius=1):
        return sorted(neighbor.nome for neighbor in world.get_neighbors(agent, radius))

    def test_moore_neighborhood_has_the_eight_surrounding_cells(self):
        center = make_agent("C", "R", (2, 2))
        ring = [make_agent(f"N{dx}{dy}", "R", (2 + dx, 2 + dy)) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
        far = [make_agent("F1", "R", (4, 2)), make_agent("F2", "R", (0, 0)), make_agent("F3", "R", (2, 4))]
        world = make_world(7, 7, [center, *ring, *far])

        self.assertEqual(self.neighbor_names(world, center), sorted(agent.nome for agent in ring))

    def test_agent_is_never_its_own_neighbor(self):
        alone = make_agent("A", "R", (3, 3))
        world = make_world(5, 5, [alone])

        self.assertEqual(world.get_neighbors(alone), [])

    def test_agents_on_the_same_cell_are_neighbors(self):
        first, second = make_agent("A", "R", (1, 1)), make_agent("B", "D", (1, 1))
        world = make_world(5, 5, [first, second])

        self.assertEqual(world.get_neighbors(first), [second])
        self.assertEqual(world.get_neighbors(first, radius=0), [second])

    def test_neighborhood_wraps_around_every_edge(self):
        width, height = 7, 5
        corner = make_agent("corner", "R", (0, 0))
        wrapped = {
            "left": (width - 1, 0), "up": (0, height - 1), "diagonal": (width - 1, height - 1),
            "up_right": (1, height - 1), "down_left": (width - 1, 1),
        }
        others = [make_agent(name, "R", position) for name, position in wrapped.items()]
        world = make_world(width, height, [corner, *others])

        self.assertEqual(self.neighbor_names(world, corner), sorted(wrapped))

    def test_wrapping_uses_width_for_x_and_height_for_y(self):
        world = make_world(9, 4)
        origin = make_agent("origin", "R", (0, 0))
        two_rows_away = make_agent("rows", "R", (0, 2))
        two_columns_away = make_agent("columns", "R", (2, 0))
        across_height = make_agent("height", "R", (0, 3))
        across_width = make_agent("width", "R", (8, 0))
        for agent in (origin, two_rows_away, two_columns_away, across_height, across_width):
            world.adicionar_agente(agent)

        self.assertEqual(self.neighbor_names(world, origin), ["height", "width"])

    def test_radius_widens_the_neighborhood(self):
        center = make_agent("C", "R", (5, 5))
        near = make_agent("near", "R", (6, 6))
        two_away = make_agent("two", "R", (7, 3))
        three_away = make_agent("three", "R", (8, 5))
        world = make_world(20, 20, [center, near, two_away, three_away])

        self.assertEqual(self.neighbor_names(world, center, radius=0), [])
        self.assertEqual(self.neighbor_names(world, center, radius=1), ["near"])
        self.assertEqual(self.neighbor_names(world, center, radius=2), ["near", "two"])
        self.assertEqual(self.neighbor_names(world, center, radius=3), ["near", "three", "two"])

    def test_in_tiny_worlds_everybody_is_a_neighbor(self):
        for width, height in ((1, 1), (2, 2), (3, 3), (1, 3)):
            with self.subTest(size=(width, height)):
                agents = [make_agent(f"A{x}{y}", "R", (x, y)) for x in range(width) for y in range(height)]
                agents.append(make_agent("extra", "R", (0, 0)))
                world = make_world(width, height, agents)
                for agent in agents:
                    self.assertEqual(len(world.get_neighbors(agent)), len(agents) - 1)

    def test_neighbors_keep_the_world_order(self):
        agents = [make_agent(name, "R", position) for name, position in (("b", (1, 0)), ("a", (0, 1)), ("c", (1, 1)))]
        center = make_agent("center", "R", (0, 0))
        world = make_world(6, 6, [agents[0], center, agents[1], agents[2]])

        self.assertEqual(names(world.get_neighbors(center)), ["b", "a", "c"])

    def test_identity_not_name_decides_who_is_excluded(self):
        agent = make_agent("A", "R", (2, 2))
        world = make_world(5, 5, [agent])

        self.assertEqual(world.get_neighbors(agent.clone()), [agent])


if __name__ == "__main__":
    unittest.main()
