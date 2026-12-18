import copy
import math
import random
import unittest

from dev.interaction.vector import (
    ALIGNMENT_TOLERANCE,
    angle_between,
    next_pattern,
    resultant,
    rotate_keeping_length,
    rotate_towards,
)
from dev.tests.support import PatternAssertions, one_hot, random_pattern, uniform_pattern

SEED = 20261217
PAIR_COUNT = 400
ANGLE_TOLERANCE = 1e-10
LENGTH_TOLERANCE = 1e-12
VALUE_TOLERANCE = 1e-12
INVALID_KAPPAS = (-0.1, -1e-12, 1.0 + 1e-12, 1.5, math.nan, math.inf, -math.inf)


def sparse_pattern(generator):
    weights = [generator.random() if generator.random() < 0.5 else 0.0 for _ in range(9)]
    if not any(weights):
        weights[generator.randrange(9)] = 1.0
    total = sum(weights)
    return [weight / total for weight in weights]


def any_pattern(generator):
    kind = generator.randrange(3)
    if kind == 0:
        return random_pattern(generator)
    if kind == 1:
        return sparse_pattern(generator)
    return one_hot(generator.randrange(9))


def neighbor_patterns(generator):
    return [any_pattern(generator) for _ in range(generator.randint(1, 8))]


def random_cases(seed=SEED, count=PAIR_COUNT):
    generator = random.Random(seed)
    cases = []
    while len(cases) < count:
        pattern = any_pattern(generator)
        target = resultant(neighbor_patterns(generator))
        if angle_between(pattern, target) < ALIGNMENT_TOLERANCE:
            continue
        cases.append((pattern, target, generator.uniform(0.01, 0.99)))
    return cases


def norm(vector):
    return math.sqrt(sum(value * value for value in vector))


def precise_angle(u, v):
    unit_u = [value / norm(u) for value in u]
    unit_v = [value / norm(v) for value in v]
    difference = norm([a - b for a, b in zip(unit_u, unit_v)])
    total = norm([a + b for a, b in zip(unit_u, unit_v)])
    return 2.0 * math.atan2(difference, total)


def small_angle_cases(seed, count):
    generator = random.Random(seed)
    cases = []
    while len(cases) < count:
        pattern = random_pattern(generator)
        shift = random_pattern(generator)
        step = 10.0 ** generator.uniform(-5.0, -1.0)
        target = normalized_by_sum([value + step * other for value, other in zip(pattern, shift)])
        if not 1e-6 <= precise_angle(pattern, target) <= 1e-2:
            continue
        cases.append((pattern, target, generator.uniform(0.01, 0.99)))
    return cases


def vector_3d(generator, low, high):
    return tuple(generator.uniform(low, high) for _ in range(3))


def advisor_equations(u, v, k):
    u1, u2, u3 = u
    v1, v2, v3 = v
    norm_u = math.sqrt(u1 ** 2 + u2 ** 2 + u3 ** 2)
    norm_v = math.sqrt(v1 ** 2 + v2 ** 2 + v3 ** 2)
    alpha = math.acos((u1 * v1 + u2 * v2 + u3 * v3) / (norm_u * norm_v))
    a = math.sin(k * alpha) / math.sin(alpha)
    b = norm_u / norm_v * math.sin((1 - k) * alpha) / math.sin(alpha)
    return [a * u1 + b * v1, a * u2 + b * v2, a * u3 + b * v3]


def normalized_by_sum(vector):
    total = sum(vector)
    return [value / total for value in vector]


class VectorTestCase(PatternAssertions, unittest.TestCase):
    def assertVectorAlmostEqual(self, actual, expected, tolerance=VALUE_TOLERANCE):
        self.assertEqual(len(actual), len(expected))
        for actual_value, expected_value in zip(actual, expected):
            self.assertAlmostEqual(actual_value, expected_value, delta=tolerance)


class ResultantTest(VectorTestCase):
    def test_single_neighbor_is_the_neighbor(self):
        generator = random.Random(SEED)
        for _ in range(100):
            neighbor = any_pattern(generator)
            self.assertPatternAlmostEqual(resultant([neighbor]), neighbor, VALUE_TOLERANCE)

    def test_neighbor_order_does_not_change_the_resultant(self):
        generator = random.Random(SEED + 1)
        for _ in range(100):
            neighbors = neighbor_patterns(generator)
            shuffled = list(neighbors)
            generator.shuffle(shuffled)
            self.assertEqual(resultant(shuffled), resultant(neighbors))

    def test_sums_the_components_and_divides_by_their_sum(self):
        east, north = one_hot(0), one_hot(2)
        self.assertPatternAlmostEqual(resultant([east, north]), [0.5, 0.0, 0.5] + [0.0] * 6)
        self.assertPatternAlmostEqual(resultant([east, east, north]), [2 / 3, 0.0, 1 / 3] + [0.0] * 6)
        self.assertPatternAlmostEqual(resultant([east, uniform_pattern()]), [5 / 9] + [1 / 18] * 8)

    def test_is_a_valid_pattern(self):
        generator = random.Random(SEED + 2)
        for _ in range(100):
            self.assertValidPattern(resultant(neighbor_patterns(generator)), VALUE_TOLERANCE)

    def test_accepts_any_dimension(self):
        self.assertVectorAlmostEqual(resultant([(1.0, 2.0, 3.0), (3.0, 2.0, 1.0)]), [1 / 3, 1 / 3, 1 / 3])
        self.assertVectorAlmostEqual(resultant([(2.0, 6.0)]), [0.25, 0.75])

    def test_empty_list_raises(self):
        with self.assertRaises(ValueError):
            resultant([])

    def test_different_dimensions_raise(self):
        with self.assertRaises(ValueError):
            resultant([[0.5, 0.5], [0.2, 0.3, 0.5]])

    def test_zero_sum_raises(self):
        with self.assertRaises(ValueError):
            resultant([[0.0] * 9, [0.0] * 9])


class AngleBetweenTest(VectorTestCase):
    def test_known_angles(self):
        self.assertAlmostEqual(angle_between(one_hot(0), one_hot(4)), math.pi / 2, delta=ANGLE_TOLERANCE)
        self.assertAlmostEqual(angle_between((1.0, 0.0, 0.0), (1.0, 1.0, 0.0)), math.pi / 4, delta=ANGLE_TOLERANCE)
        self.assertAlmostEqual(angle_between((1.0, 0.0), (1.0, math.sqrt(3.0))), math.pi / 3, delta=ANGLE_TOLERANCE)
        self.assertEqual(angle_between(one_hot(3), one_hot(3)), 0.0)

    def test_is_symmetric(self):
        generator = random.Random(SEED + 3)
        for _ in range(100):
            u, v = any_pattern(generator), any_pattern(generator)
            self.assertEqual(angle_between(u, v), angle_between(v, u))

    def test_ignores_the_length_of_the_vectors(self):
        generator = random.Random(SEED + 4)
        for _ in range(100):
            u, v = random_pattern(generator), random_pattern(generator)
            scaled = [7.5 * value for value in v]
            self.assertAlmostEqual(angle_between(u, scaled), angle_between(u, v), delta=ANGLE_TOLERANCE)

    def test_clamps_a_cosine_rounded_past_one(self):
        u = [0.1, 0.1, 0.1]
        self.assertGreater(math.fsum(value * value for value in u) / math.hypot(*u) ** 2, 1.0)
        self.assertEqual(angle_between(u, u), 0.0)
        self.assertEqual(angle_between(u, [-value for value in u]), math.pi)

    def test_zero_vector_raises(self):
        for u, v in (([0.0] * 9, uniform_pattern()), (uniform_pattern(), [0.0] * 9), ([0.0] * 3, [0.0] * 3)):
            with self.subTest(u=u, v=v), self.assertRaises(ValueError):
                angle_between(u, v)

    def test_different_dimensions_raise(self):
        with self.assertRaises(ValueError):
            angle_between([1.0, 0.0], [1.0, 0.0, 0.0])


class RotationTest(VectorTestCase):
    def test_kappa_zero_gives_the_target(self):
        for pattern, target, _ in random_cases(count=100):
            self.assertPatternAlmostEqual(rotate_towards(pattern, target, 0.0), target, VALUE_TOLERANCE)

    def test_kappa_one_keeps_the_pattern(self):
        for pattern, target, _ in random_cases(count=100):
            self.assertPatternAlmostEqual(rotate_towards(pattern, target, 1.0), pattern, VALUE_TOLERANCE)

    def test_random_pairs_end_at_kappa_alpha(self):
        for index, (pattern, target, kappa) in enumerate(random_cases()):
            with self.subTest(index=index, kappa=kappa):
                alpha = angle_between(pattern, target)
                rotated = rotate_towards(pattern, target, kappa)
                self.assertValidPattern(rotated, VALUE_TOLERANCE)
                self.assertAlmostEqual(angle_between(rotated, target), kappa * alpha, delta=ANGLE_TOLERANCE)

    def test_rotation_keeps_the_length_before_normalization(self):
        for index, (pattern, target, kappa) in enumerate(random_cases()):
            with self.subTest(index=index, kappa=kappa):
                alpha = angle_between(pattern, target)
                rotated = rotate_keeping_length(pattern, target, kappa)
                self.assertAlmostEqual(norm(rotated), norm(pattern), delta=LENGTH_TOLERANCE * norm(pattern))
                self.assertAlmostEqual(angle_between(rotated, target), kappa * alpha, delta=ANGLE_TOLERANCE)
                self.assertAlmostEqual(angle_between(pattern, rotated), (1 - kappa) * alpha, delta=ANGLE_TOLERANCE)

    def test_small_angles_above_the_tolerance_still_rotate(self):
        for index, (pattern, target, kappa) in enumerate(small_angle_cases(SEED + 16, 200)):
            with self.subTest(index=index, kappa=kappa):
                alpha = precise_angle(pattern, target)
                rotated = rotate_towards(pattern, target, kappa)
                self.assertNotEqual(rotated, pattern)
                self.assertValidPattern(rotated, VALUE_TOLERANCE)
                self.assertAlmostEqual(precise_angle(rotated, target), kappa * alpha, delta=1e-12)

    def test_matches_the_advisor_equations_in_three_dimensions(self):
        generator = random.Random(SEED + 5)
        cases = [((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.5), ((0.2, 0.3, 0.5), (0.6, 0.1, 0.3), 0.5)]
        cases += [(vector_3d(generator, 0.0, 5.0), vector_3d(generator, 0.0, 5.0), generator.random()) for _ in range(200)]
        for index, (u, v, k) in enumerate(cases):
            with self.subTest(index=index, u=u, v=v, k=k):
                expected = normalized_by_sum(advisor_equations(u, v, k))
                self.assertVectorAlmostEqual(rotate_towards(u, v, k), expected)
        self.assertVectorAlmostEqual(rotate_towards((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.5), [0.5, 0.5, 0.0])

    def test_matches_the_advisor_equations_before_normalization(self):
        generator = random.Random(SEED + 6)
        for index in range(200):
            u, v, k = vector_3d(generator, -5.0, 5.0), vector_3d(generator, -5.0, 5.0), generator.random()
            with self.subTest(index=index, u=u, v=v, k=k):
                self.assertVectorAlmostEqual(rotate_keeping_length(u, v, k), advisor_equations(u, v, k), 1e-10)

    def test_equal_patterns_do_not_change(self):
        generator = random.Random(SEED + 7)
        for _ in range(200):
            pattern = any_pattern(generator)
            kappa = generator.random()
            for target in (list(pattern), [3.0 * value for value in pattern], resultant([pattern] * generator.randint(1, 8))):
                self.assertEqual(rotate_towards(pattern, target, kappa), pattern)
                self.assertEqual(rotate_keeping_length(pattern, target, kappa), pattern)

    def test_does_not_create_negative_components(self):
        for pattern, target, kappa in random_cases(seed=SEED + 8):
            self.assertTrue(all(value >= 0.0 for value in rotate_keeping_length(pattern, target, kappa)))

    def test_clears_negative_rounding_residues(self):
        pattern = [0.6, 0.4, -1e-17] + [0.0] * 6
        self.assertLess(rotate_keeping_length(pattern, one_hot(0), 0.5)[2], 0.0)
        rotated = rotate_towards(pattern, one_hot(0), 0.5)
        self.assertEqual(rotated[2], 0.0)
        self.assertValidPattern(rotated, VALUE_TOLERANCE)

    def test_accepts_the_kappa_extremes(self):
        pattern, target = one_hot(0), one_hot(2)
        self.assertPatternAlmostEqual(rotate_towards(pattern, target, 0.0), target)
        self.assertPatternAlmostEqual(rotate_towards(pattern, target, 1.0), pattern)

    def test_kappa_outside_the_unit_interval_raises(self):
        pattern, target = one_hot(0), one_hot(2)
        for kappa in INVALID_KAPPAS:
            for function in (rotate_towards, rotate_keeping_length):
                with self.subTest(function=function.__name__, kappa=kappa), self.assertRaises(ValueError):
                    function(pattern, target, kappa)
                with self.subTest(function=function.__name__, kappa=kappa, aligned=True), self.assertRaises(ValueError):
                    function(pattern, pattern, kappa)

    def test_zero_vectors_raise(self):
        for function in (rotate_towards, rotate_keeping_length):
            for pattern, target in (([0.0] * 9, one_hot(0)), (one_hot(0), [0.0] * 9)):
                with self.subTest(function=function.__name__, pattern=pattern, target=target), self.assertRaises(ValueError):
                    function(pattern, target, 0.5)


class NextPatternTest(VectorTestCase):
    def test_without_neighbors_returns_an_equal_copy(self):
        pattern = random_pattern(random.Random(SEED + 9))
        for neighbors in ([], (), iter([])):
            result = next_pattern(pattern, neighbors, 0.5)
            self.assertEqual(result, pattern)
            self.assertIsNot(result, pattern)
        self.assertEqual(next_pattern(tuple(pattern), [], 0.5), pattern)

    def test_rotates_towards_the_resultant_of_the_neighbors(self):
        generator = random.Random(SEED + 10)
        for _ in range(200):
            pattern, neighbors, kappa = any_pattern(generator), neighbor_patterns(generator), generator.random()
            self.assertEqual(next_pattern(pattern, neighbors, kappa), rotate_towards(pattern, resultant(neighbors), kappa))

    def test_leaves_the_agent_out_of_the_resultant(self):
        generator = random.Random(SEED + 11)
        for _ in range(100):
            pattern, neighbors = random_pattern(generator), neighbor_patterns(generator)
            self.assertPatternAlmostEqual(next_pattern(pattern, neighbors, 0.0), resultant(neighbors), VALUE_TOLERANCE)

    def test_single_neighbor_sets_the_angle_to_kappa_alpha(self):
        generator = random.Random(SEED + 12)
        for _ in range(100):
            pattern, neighbor, kappa = random_pattern(generator), random_pattern(generator), generator.uniform(0.01, 0.99)
            alpha = angle_between(pattern, neighbor)
            result = next_pattern(pattern, [neighbor], kappa)
            self.assertAlmostEqual(angle_between(result, neighbor), kappa * alpha, delta=ANGLE_TOLERANCE)

    def test_neighbor_order_does_not_change_the_result(self):
        generator = random.Random(SEED + 13)
        for _ in range(100):
            pattern, neighbors, kappa = any_pattern(generator), neighbor_patterns(generator), generator.random()
            shuffled = list(neighbors)
            generator.shuffle(shuffled)
            self.assertEqual(next_pattern(pattern, shuffled, kappa), next_pattern(pattern, neighbors, kappa))

    def test_neighbors_with_the_same_pattern_do_not_change_it(self):
        generator = random.Random(SEED + 14)
        for _ in range(100):
            pattern = any_pattern(generator)
            self.assertEqual(next_pattern(pattern, [list(pattern)] * generator.randint(1, 8), generator.random()), pattern)

    def test_kappa_outside_the_unit_interval_raises(self):
        pattern = uniform_pattern()
        for kappa in INVALID_KAPPAS:
            for neighbors in ([], [one_hot(0)]):
                with self.subTest(kappa=kappa, neighbors=neighbors), self.assertRaises(ValueError):
                    next_pattern(pattern, neighbors, kappa)


class InputsAreNotModifiedTest(VectorTestCase):
    def test_functions_return_new_lists_and_keep_their_inputs(self):
        generator = random.Random(SEED + 15)
        pattern = random_pattern(generator)
        target = random_pattern(generator)
        neighbors = [random_pattern(generator) for _ in range(4)]
        before = copy.deepcopy((pattern, target, neighbors))
        results = [
            resultant(neighbors),
            resultant([pattern]),
            rotate_keeping_length(pattern, target, 0.5),
            rotate_keeping_length(pattern, pattern, 0.5),
            rotate_towards(pattern, target, 0.5),
            rotate_towards(pattern, pattern, 0.5),
            next_pattern(pattern, neighbors, 0.5),
            next_pattern(pattern, [], 0.5),
        ]
        angle_between(pattern, target)
        self.assertEqual((pattern, target, neighbors), before)
        for result in results:
            self.assertIsInstance(result, list)
            self.assertIsNot(result, pattern)
            self.assertIsNot(result, target)
            self.assertTrue(all(result is not neighbor for neighbor in neighbors))

    def test_accepts_tuples(self):
        pattern = tuple(one_hot(0))
        target = tuple(one_hot(2))
        self.assertIsInstance(resultant((pattern, target)), list)
        self.assertIsInstance(rotate_keeping_length(pattern, target, 0.5), list)
        self.assertIsInstance(rotate_towards(pattern, target, 0.5), list)
        self.assertIsInstance(next_pattern(pattern, (target,), 0.5), list)
        self.assertIsInstance(next_pattern(pattern, (), 0.5), list)


if __name__ == "__main__":
    unittest.main()
