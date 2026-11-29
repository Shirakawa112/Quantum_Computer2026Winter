"""Five-qubit compiled order finding for N=21, a=4.

This is a proof-of-concept circuit tailored to the known orbit
1 -> 4 -> 16 -> 1. It encodes those three residues as |00>, |01>, |10>
and fixes |11>. It is not a general factoring circuit, and it does not use
the a=2 modular multiplier from the generic demonstration.

Inspired by Skosana and Tame, Scientific Reports 11, 16599 (2021),
doi:10.1038/s41598-021-95973-w. This uses exact controlled permutations,
not their relative-phase-Toffoli optimization.
"""

import argparse
import math
from fractions import Fraction
from math import gcd, isqrt

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.circuit.library import MCXGate
from qiskit.transpiler import generate_preset_pass_manager
from qiskit_aer import AerSimulator
from qiskit_aer.primitives import SamplerV2 as AerSampler
from qiskit_ibm_runtime import Sampler as RuntimeSampler

from .algorithm import PHASE_REGISTER, _convergent_denominators, _inverse_qft
from .hardware import _select_backend, _service


N = 21
A = 4
PHASE_QUBITS = 3
WORK_QUBITS = 2
SIGNAL_BITSTRINGS = ("011", "101")


def _swap_zero_with_one(circuit: QuantumCircuit, control, work: QuantumRegister) -> None:
    """When control=1, exchange |00> and |01> in the work register."""
    circuit.append(MCXGate(2, ctrl_state=0b01), [control, work[1], work[0]])


def _swap_zero_with_two(circuit: QuantumCircuit, control, work: QuantumRegister) -> None:
    """When control=1, exchange |00> and |10> in the work register."""
    circuit.append(MCXGate(2, ctrl_state=0b01), [control, work[0], work[1]])


def _controlled_shift(circuit: QuantumCircuit, control, work: QuantumRegister, steps: int) -> None:
    """Add steps modulo 3 to encoded work states 0, 1, 2; fix state 3."""
    if steps == 1:
        _swap_zero_with_one(circuit, control, work)
        _swap_zero_with_two(circuit, control, work)
    elif steps == 2:
        _swap_zero_with_two(circuit, control, work)
        _swap_zero_with_one(circuit, control, work)
    else:
        raise ValueError("steps must be 1 or 2")


def build_compiled21_circuit() -> QuantumCircuit:
    control = QuantumRegister(PHASE_QUBITS, "control")
    work = QuantumRegister(WORK_QUBITS, "work")
    phase = ClassicalRegister(PHASE_QUBITS, PHASE_REGISTER)
    circuit = QuantumCircuit(control, work, phase)

    # |00> encodes residue 1, so the work register starts at |00>.
    for k, qubit in enumerate(control):
        circuit.h(qubit)
        _controlled_shift(circuit, qubit, work, 2**k % 3)

    _inverse_qft(circuit, control)
    circuit.measure(control, phase)
    return circuit


def prepare_compiled21(backend) -> QuantumCircuit:
    circuit = build_compiled21_circuit()
    if circuit.num_qubits > backend.num_qubits:
        raise ValueError(f"{backend.name} has fewer than five qubits")
    pass_manager = generate_preset_pass_manager(
        optimization_level=2, backend=backend, seed_transpiler=42
    )
    return pass_manager.run(circuit)


def factors_from_compiled_counts(counts: dict[str, int]) -> tuple[int, int] | None:
    """Recover the odd order of square base 4, then gcd(2**r +/- 1, 21)."""
    root = isqrt(A)
    for bitstring, _ in sorted(counts.items(), key=lambda item: -item[1]):
        if len(bitstring) != PHASE_QUBITS or any(bit not in "01" for bit in bitstring):
            raise ValueError(f"Invalid phase bitstring: {bitstring!r}")
        value = int(bitstring, 2)
        if value == 0:
            continue
        for order in _convergent_denominators(Fraction(value, 2**PHASE_QUBITS), N - 1):
            if order % 2 != 1 or pow(A, order, N) != 1:
                continue
            half_power = pow(root, order, N)
            if half_power in (1, N - 1):
                continue
            factor = gcd(half_power - 1, N)
            if 1 < factor < N:
                return tuple(sorted((factor, N // factor)))
    return None


def signal_threshold(shots: int) -> int:
    """Three-sigma threshold for two chosen bins under a uniform 3-bit null."""
    null_probability = len(SIGNAL_BITSTRINGS) / (2**PHASE_QUBITS)
    mean = shots * null_probability
    standard_deviation = math.sqrt(shots * null_probability * (1 - null_probability))
    return math.ceil(mean + 3 * standard_deviation)


def main() -> None:
    parser = argparse.ArgumentParser(description="Five-qubit compiled N=21, a=4 order finding")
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
        isa_circuit = prepare_compiled21(backend)
    except ValueError as error:
        parser.error(str(error))

    two_qubit_gates = isa_circuit.size(lambda inst: inst.operation.num_qubits == 2)
    two_qubit_depth = isa_circuit.depth(lambda inst: inst.operation.num_qubits == 2)
    print(f"Backend: {backend.name}")
    print(f"Compiled N={N}, a={A}, qubits=5, shots={args.shots}")
    label = "Aer circuit" if args.simulate else "ISA circuit"
    print(f"{label} depth={isa_circuit.depth()}, two-qubit depth={two_qubit_depth}, "
          f"two-qubit gates={two_qubit_gates}", flush=True)
    if args.simulate:
        print("Aer accepts multi-controlled gates directly; its two-qubit count "
              "is not a hardware resource estimate.", flush=True)
    if args.prepare_only:
        return
    sampler = (AerSampler.from_backend(backend, seed=42) if args.simulate else
               RuntimeSampler(mode=backend))
    job = sampler.run([isa_circuit], shots=args.shots)
    if not args.simulate:
        print(f"Job ID: {job.job_id()}", flush=True)
    counts = job.result()[0].data[PHASE_REGISTER].get_counts()
    for bitstring, count in sorted(counts.items()):
        print(f"{bitstring}: {count:4d}  phase={int(bitstring, 2) / 8:.3f}")

    signal_count = sum(counts.get(bits, 0) for bits in SIGNAL_BITSTRINGS)
    required = signal_threshold(args.shots)
    print(f"Period-3 peak counts: {signal_count}/{args.shots} (threshold: {required})")
    if signal_count < required:
        print("No clear period-3 signal; factors are not reported.")
        raise SystemExit(1)
    factors = factors_from_compiled_counts(counts)
    if factors is None:
        print("No factors recovered from the phase outcomes.")
        raise SystemExit(1)
    print(f"Factors: {factors[0]} × {factors[1]} = {N}")


if __name__ == "__main__":
    main()
