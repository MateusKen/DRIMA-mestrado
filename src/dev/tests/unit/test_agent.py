import unittest

from dev.tests.support import PatternAssertions, direction_pattern
from lib.models import Agent


class AgentTest(PatternAssertions, unittest.TestCase):
    def test_constructor_keeps_every_attribute(self):
        pattern = direction_pattern("N")
        agent = Agent("R01", "R", pattern, (3, 4), 0.05)

        self.assertEqual(agent.nome, "R01")
        self.assertEqual(agent.tipo, "R")
        self.assertIs(agent.padrao_movimento, pattern)
        self.assertEqual(agent.posicao, (3, 4))
        self.assertEqual(agent.delta_p, 0.05)

    def test_clone_copies_every_attribute_into_a_new_object(self):
        agent = Agent("D02", "D", direction_pattern("SW"), (7, 1), 0.4)

        clone = agent.clone()

        self.assertIsNot(clone, agent)
        self.assertIsInstance(clone, Agent)
        self.assertEqual(
            (clone.nome, clone.tipo, clone.padrao_movimento, clone.posicao, clone.delta_p),
            (agent.nome, agent.tipo, agent.padrao_movimento, agent.posicao, agent.delta_p),
        )

    def test_clone_does_not_share_the_pattern_list(self):
        agent = Agent("R01", "R", [0.5, 0.5] + [0.0] * 7, (0, 0), 0.1)

        clone = agent.clone()
        clone.padrao_movimento[0] = 0.9
        clone.posicao = (5, 5)

        self.assertIsNot(clone.padrao_movimento, agent.padrao_movimento)
        self.assertEqual(agent.padrao_movimento[0], 0.5)
        self.assertEqual(agent.posicao, (0, 0))

    def test_normalize_divides_every_weight_by_the_total(self):
        agent = Agent("R01", "R", [1.0, 3.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 4.0], (0, 0), 0.1)

        agent.normalizar_padroes()

        self.assertPatternAlmostEqual(agent.padrao_movimento, [0.125, 0.375, 0, 0, 0, 0, 0, 0, 0.5])
        self.assertValidPattern(agent.padrao_movimento)

    def test_normalize_keeps_a_pattern_that_already_sums_to_one(self):
        pattern = [0.1, 0.2, 0.3, 0.4, 0.0, 0.0, 0.0, 0.0, 0.0]
        agent = Agent("R01", "R", list(pattern), (0, 0), 0.1)

        agent.normalizar_padroes()

        self.assertPatternAlmostEqual(agent.padrao_movimento, pattern)

    def test_normalize_leaves_an_all_zero_pattern_untouched(self):
        agent = Agent("R01", "R", [0.0] * 9, (0, 0), 0.1)

        agent.normalizar_padroes()

        self.assertEqual(agent.padrao_movimento, [0.0] * 9)

    def test_repr_shows_name_type_and_position(self):
        agent = Agent("R07", "R", direction_pattern("E"), (2, 9), 0.1)

        self.assertEqual(repr(agent), "Agent(R07, tipo=R, pos=(2, 9))")


if __name__ == "__main__":
    unittest.main()
