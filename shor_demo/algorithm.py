"""Generic Shor order finding and classical factor recovery.

The generic multiplier is a reversible basis-state permutation made from
multi-controlled X gates. It is transpilable but not efficiently scalable.
"""

from fractions import Fraction
from math import gcd, pi

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.circuit.library import MCXGate


DEFAULT_N = 15
DEFAULT_A = 2
PHASE_REGISTER = "phase"


def validate_inputs(n: int, a: int) -> None:
    if n < 5:
        raise ValueError("N must be at least 5")
    if not 1 < a < n:
        raise ValueError("a must satisfy 1 < a < N")
    if gcd(a, n) != 1:
        raise ValueError(f"a and N must be coprime (gcd={gcd(a, n)})")


def control_qubits(n: int, requested: int | None = None) -> int:
    """Return phase precision; default to twice the target width."""
    if requested is None:
        return 2 * (n - 1).bit_length()
    if requested < 2:
        raise ValueError("control qubits must be at least 2")
    return requested


def work_qubits(n: int, requested: int | None = None) -> int:
    """Return the work register width; unused states remain fixed."""
    minimum = (n - 1).bit_length()
    if requested is None:
        return minimum
    if requested < minimum:
        raise ValueError(f"work qubits must be at least {minimum} for N={n}")
    return requested


def _convergent_denominators(phase: Fraction, maximum: int):
    """Yield continued-fraction denominators, including early convergents.

    With fewer phase qubits, the closest fraction with denominator < N can
    differ from the useful earlier convergent (for example 11/64 vs 1/6).
    """
    numerator, denominator = phase.numerator, phase.denominator
    older, previous = 1, 0
    while denominator:
        quotient, remainder = divmod(numerator, denominator)
        current = quotient * previous + older
        if current > maximum:
            break
        yield current
        older, previous = previous, current
        numerator, denominator = denominator, remainder


def _swap_adjacent_states(
    circuit: QuantumCircuit, control, target: QuantumRegister, left: int, right: int
) -> None:
    """Controlled swap of basis states differing in one target bit."""
    differing = left ^ right
    if differing.bit_count() != 1:
        raise ValueError("basis states must differ in one bit")
    flipped_bit = differing.bit_length() - 1
    controls = [control] + [target[index] for index in range(len(target)) if index != flipped_bit]
    control_state = 1
    for position, bit in enumerate(index for index in range(len(target)) if index != flipped_bit):
        control_state |= ((left >> bit) & 1) << (position + 1)
    circuit.append(MCXGate(len(controls), ctrl_state=control_state), controls + [target[flipped_bit]])


def _swap_basis_states(
    circuit: QuantumCircuit, control, target: QuantumRegister, left: int, right: int
) -> None:
    """Controlled transposition of arbitrary basis states via a Gray path."""
    path = [left]
    for bit in range(len(target)):
        if (left ^ right) & (1 << bit):
            path.append(path[-1] ^ (1 << bit))
    for index in range(len(path) - 1):
        _swap_adjacent_states(circuit, control, target, path[index], path[index + 1])
    for index in range(len(path) - 2, 0, -1):
        _swap_adjacent_states(circuit, control, target, path[index - 1], path[index])


def _controlled_multiply(
    circuit: QuantumCircuit, control, target: QuantumRegister, multiplier: int, n: int
) -> None:
    """Apply controlled |x> -> |multiplier*x mod N> for x<N.

    States N through 2**len(target)-1 are fixed. The coprime multiplier
    gives a permutation over the remaining states.
    """
    seen: set[int] = set()
    for start in range(n):
        if start in seen:
            continue
        cycle = []
        value = start
        while value not in seen:
            seen.add(value)
            cycle.append(value)
            value = multiplier * value % n
        for next_value in cycle[1:]:
            _swap_basis_states(circuit, control, target, cycle[0], next_value)


def _inverse_qft(circuit: QuantumCircuit, control: QuantumRegister) -> None:
    """Inverse QFT with the output bit order matching the phase register."""
    size = len(control)
    for index in range(size // 2):
        circuit.swap(control[index], control[size - index - 1])
    for target_index in range(size):
        for control_index in range(target_index):
            angle = -pi / (2 ** (target_index - control_index))
            circuit.cp(angle, control[control_index], control[target_index])
        circuit.h(control[target_index])


def build_order_finding_circuit(
    n: int = DEFAULT_N, a: int = DEFAULT_A, phase_qubits: int | None = None,
    target_qubits: int | None = None,
) -> QuantumCircuit:
    """Estimate the order of a modulo N with a backend-independent circuit."""
    validate_inputs(n, a)
    width = work_qubits(n, target_qubits)
    control = QuantumRegister(control_qubits(n, phase_qubits), "control")
    target = QuantumRegister(width, "target")
    phase = ClassicalRegister(len(control), PHASE_REGISTER)
    circuit = QuantumCircuit(control, target, phase)

    circuit.x(target[0])
    multiplier = a
    for qubit in control:
        circuit.h(qubit)
        if multiplier != 1:
            _controlled_multiply(circuit, qubit, target, multiplier, n)
        multiplier = multiplier * multiplier % n

    _inverse_qft(circuit, control)
    circuit.measure(control, phase)
    return circuit


def factors_from_counts(
    counts: dict[str, int], n: int = DEFAULT_N, a: int = DEFAULT_A,
    phase_qubits: int | None = None,
) -> tuple[int, int] | None:
    """Recover nontrivial factors using measured phases and continued fractions.

    A phase can yield a divisor of the order or zero; those outcomes are
    rejected. This function never computes the order by a classical search.
    """
    validate_inputs(n, a)
    width = control_qubits(n, phase_qubits)
    for bitstring, _ in sorted(counts.items(), key=lambda item: -item[1]):
        bits = bitstring.replace(" ", "")
        if len(bits) != width or any(bit not in "01" for bit in bits):
            raise ValueError(f"Invalid phase bitstring: {bitstring!r}")
        value = int(bits, 2)
        if value == 0:
            continue

        phase = Fraction(value, 2**width)
        for order in _convergent_denominators(phase, n - 1):
            if order % 2 or pow(a, order, n) != 1:
                continue
            half_power = pow(a, order // 2, n)
            if half_power in (1, n - 1):
                continue
            factor = gcd(half_power - 1, n)
            if 1 < factor < n:
                return tuple(sorted((factor, n // factor)))
    return None
