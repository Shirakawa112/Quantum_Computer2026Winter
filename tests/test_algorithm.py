import unittest

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import Statevector

from shor_demo.algorithm import (
    _controlled_multiply,
    build_order_finding_circuit,
    control_qubits,
    factors_from_counts,
    validate_inputs,
    work_qubits,
)


class MultiplierTests(unittest.TestCase):
    def test_generic_multiplier_is_controlled_modular_permutation(self):
        for n, multiplier, width in ((15, 2, 4), (15, 4, 4), (15, 7, 4),
                                     (21, 2, 5), (15, 2, 5)):
            control = QuantumRegister(1, "control")
            target = QuantumRegister(width, "target")
            circuit = QuantumCircuit(control, target)
            _controlled_multiply(circuit, control[0], target, multiplier, n)
            for enabled in (0, 1):
                for value in range(2**width):
                    with self.subTest(n=n, multiplier=multiplier, enabled=enabled, value=value):
                        initial = (value << 1) | enabled
                        actual = Statevector.from_int(initial, 2 ** (width + 1)).evolve(circuit)
                        mapped = multiplier * value % n if enabled and value < n else value
                        expected = (mapped << 1) | enabled
                        self.assertAlmostEqual(abs(actual.data[expected]), 1.0)

    def test_phase_postprocessing_uses_selected_inputs(self):
        self.assertEqual(factors_from_counts({"0010101010": 1}, 21, 2), (3, 7))
        self.assertEqual(factors_from_counts({"001011": 1}, 21, 2, 6), (3, 7))
        self.assertEqual(control_qubits(21), 10)
        self.assertEqual(control_qubits(21, 6), 6)
        self.assertIsNone(factors_from_counts({"0000000000": 1}, 21, 2))
        self.assertEqual(build_order_finding_circuit(21, 2, 6).num_qubits, 11)
        self.assertEqual(build_order_finding_circuit(15, 2, 6, 5).num_qubits, 11)
        self.assertEqual(work_qubits(15, 5), 5)
        self.assertEqual(control_qubits(21, 11), 11)

    def test_invalid_inputs(self):
        for n, a in ((4, 3), (15, 1), (15, 3), (15, 16)):
            with self.subTest(n=n, a=a), self.assertRaises(ValueError):
                validate_inputs(n, a)
        with self.assertRaises(ValueError):
            work_qubits(21, 4)


if __name__ == "__main__":
    unittest.main()
