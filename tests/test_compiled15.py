import unittest

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import Statevector
from qiskit_ibm_runtime.fake_provider import FakeKingston

from shor_demo.compiled15 import _controlled_multiply, build_compiled15_circuit, prepare_compiled15


class Compiled15Tests(unittest.TestCase):
    def test_swap_networks_multiply_mod_15(self):
        for multiplier in (2, 4):
            control = QuantumRegister(1, "control")
            work = QuantumRegister(4, "work")
            circuit = QuantumCircuit(control, work)
            _controlled_multiply(circuit, control[0], work, multiplier)
            for enabled in (0, 1):
                for value in range(16):
                    with self.subTest(multiplier=multiplier, enabled=enabled, value=value):
                        initial = (value << 1) | enabled
                        actual = Statevector.from_int(initial, 32).evolve(circuit)
                        mapped = multiplier * value % 15 if enabled and value < 15 else value
                        self.assertAlmostEqual(abs(actual.data[(mapped << 1) | enabled]), 1.0)

    def test_circuit_transpiles_for_ibm_backend(self):
        self.assertEqual(build_compiled15_circuit().num_qubits, 12)
        backend = FakeKingston()
        circuit = prepare_compiled15(backend)
        self.assertEqual(set(circuit.count_ops()) - set(backend.target.operation_names), set())
        self.assertEqual(circuit.num_clbits, 8)


if __name__ == "__main__":
    unittest.main()
