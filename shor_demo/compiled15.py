"""Dedicated N=15, a=2 circuit with short controlled-SWAP multipliers.

The eight-control, four-work-qubit construction is the circuit that produced
clear phase peaks on hardware. It is separate from the generic multiplier.
"""

import argparse

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.transpiler import generate_preset_pass_manager
from qiskit_aer import AerSimulator
from qiskit_aer.primitives import SamplerV2 as AerSampler
from qiskit_ibm_runtime import Sampler as RuntimeSampler

from .algorithm import PHASE_REGISTER, _inverse_qft, factors_from_counts
from .hardware import (
    DISPLAY_OUTCOMES,
    _select_backend,
    _service,
    phase_peak_minimum,
    significant_phase_counts,
)


N = 15
A = 2
PHASE_QUBITS = 8
WORK_QUBITS = 4


def _controlled_multiply(circuit: QuantumCircuit, control, work: QuantumRegister,
                         multiplier: int) -> None:
    """Controlled multiply by 2 or 4 mod 15 using three or two swaps."""
    if multiplier == 2:
        pairs = ((2, 3), (1, 2), (0, 1))
    elif multiplier == 4:
        pairs = ((1, 3), (0, 2))
    else:
        raise ValueError("compiled15 supports multiplier 2 or 4")
    for left, right in pairs:
        circuit.cswap(control, work[left], work[right])


def build_compiled15_circuit() -> QuantumCircuit:
    control = QuantumRegister(PHASE_QUBITS, "control")
    work = QuantumRegister(WORK_QUBITS, "work")
    phase = ClassicalRegister(PHASE_QUBITS, PHASE_REGISTER)
    circuit = QuantumCircuit(control, work, phase)
    circuit.x(work[0])  # |1>

    multiplier = A
    for qubit in control:
        circuit.h(qubit)
        if multiplier != 1:
            _controlled_multiply(circuit, qubit, work, multiplier)
        multiplier = multiplier * multiplier % N

    _inverse_qft(circuit, control)
    circuit.measure(control, phase)
    return circuit


def prepare_compiled15(backend) -> QuantumCircuit:
    circuit = build_compiled15_circuit()
    if circuit.num_qubits > backend.num_qubits:
        raise ValueError(f"{backend.name} has fewer than twelve qubits")
    pass_manager = generate_preset_pass_manager(
        optimization_level=2, backend=backend, seed_transpiler=42
    )
    return pass_manager.run(circuit)


def main() -> None:
    parser = argparse.ArgumentParser(description="Dedicated N=15, a=2 order finding")
    parser.add_argument("--shots", type=int, default=1024)
    parser.add_argument("--backend", help="physical backend name (default: least busy)")
    parser.add_argument("--instance", help="IBM Quantum Platform instance CRN")
    parser.add_argument("--prepare-only", action="store_true", help="transpile without submitting")
    parser.add_argument("--simulate", action="store_true", help="run locally with Qiskit Aer")
    args = parser.parse_args()

    if args.shots < 1:
        parser.error("shots must be positive")
    try:
        backend = (AerSimulator() if args.simulate else
                   _select_backend(_service(args.instance), args.backend, PHASE_QUBITS + WORK_QUBITS))
        isa_circuit = prepare_compiled15(backend)
    except ValueError as error:
        parser.error(str(error))

    two_qubit_gates = isa_circuit.size(lambda inst: inst.operation.num_qubits == 2)
    two_qubit_depth = isa_circuit.depth(lambda inst: inst.operation.num_qubits == 2)
    print(f"Backend: {backend.name}")
    print(f"Dedicated N={N}, a={A}, qubits=12, shots={args.shots}")
    label = "Aer circuit" if args.simulate else "ISA circuit"
    print(f"{label} depth={isa_circuit.depth()}, two-qubit depth={two_qubit_depth}, "
          f"two-qubit gates={two_qubit_gates}", flush=True)
    if args.simulate:
        print("Aer-native gate counts are not hardware resource estimates.", flush=True)
    if args.prepare_only:
        return

    sampler = (AerSampler.from_backend(backend, seed=42) if args.simulate else
               RuntimeSampler(mode=backend))
    job = sampler.run([isa_circuit], shots=args.shots)
    if not args.simulate:
        print(f"Job ID: {job.job_id()}", flush=True)
    counts = job.result()[0].data[PHASE_REGISTER].get_counts()
    sorted_counts = sorted(counts.items(), key=lambda item: -item[1])
    for bitstring, count in sorted_counts[:DISPLAY_OUTCOMES]:
        print(f"{bitstring}: {count:4d}  phase={int(bitstring, 2) / (2**PHASE_QUBITS):.5f}")
    if len(sorted_counts) > DISPLAY_OUTCOMES:
        print(f"... {len(sorted_counts) - DISPLAY_OUTCOMES} more outcomes")

    usable_counts = (counts if args.simulate else
                     significant_phase_counts(counts, args.shots, PHASE_QUBITS))
    if not args.simulate:
        print(f"Repeated phase outcomes: {len(usable_counts)} "
              f"(minimum {phase_peak_minimum(args.shots, PHASE_QUBITS)} counts each)")
    factors = factors_from_counts(usable_counts, N, A, PHASE_QUBITS)
    if factors is None:
        print("No factors recovered from this run.")
        raise SystemExit(1)
    print(f"Factors: {factors[0]} × {factors[1]} = {N}")


if __name__ == "__main__":
    main()
