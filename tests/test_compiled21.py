import unittest

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import Statevector
from qiskit_ibm_runtime.fake_provider import FakeMarrakesh

from shor_demo.compiled21 import (
    _controlled_shift,
    build_compiled21_circuit,
    factors_from_compiled_counts,
    prepare_compiled21,
    signal_threshold,
)


class Compiled21Tests(unittest.TestCase):
    def test_controlled_shift_on_all_work_states(self):
        for steps in (1, 2):
            control = QuantumRegister(1, "control")
            work = QuantumRegister(2, "work")
            circuit = QuantumCircuit(control, work)
            _controlled_shift(circuit, control[0], work, steps)
            for enabled in (0, 1):
                for value in range(4):
                    with self.subTest(steps=steps, enabled=enabled, value=value):
                        initial = (value << 1) | enabled
                        actual = Statevector.from_int(initial, 8).evolve(circuit)
                        mapped = (value + steps) % 3 if enabled and value < 3 else value
                        self.assertAlmostEqual(abs(actual.data[(mapped << 1) | enabled]), 1.0)

    def test_circuit_and_odd_order_factor_recovery(self):
        circuit = build_compiled21_circuit()
        self.assertEqual(circuit.num_qubits, 5)
        self.assertEqual(circuit.num_clbits, 3)
        self.assertEqual(factors_from_compiled_counts({"011": 1}), (3, 7))
        self.assertEqual(factors_from_compiled_counts({"101": 1}), (3, 7))
        self.assertIsNone(factors_from_compiled_counts({"000": 1}))
        self.assertGreater(signal_threshold(1024), 256)

    def test_ibm_target_transpilation_is_short(self):
        backend = FakeMarrakesh()
        circuit = prepare_compiled21(backend)
        self.assertEqual(set(circuit.count_ops()) - set(backend.target.operation_names), set())
        self.assertLess(circuit.size(lambda inst: inst.operation.num_qubits == 2), 1000)


if __name__ == "__main__":
    unittest.main()
