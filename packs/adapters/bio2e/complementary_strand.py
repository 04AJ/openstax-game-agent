"""The complementary strand of a DNA strand, from specific base pairing.

Biology 2e §14.3. "With specific base pairs, the sequence of one DNA strand can be predicted
from its complement" (fs-id2265995), and during replication each new strand is complementary
to its parental strand (fs-id2854117). The two strands run in opposite directions, so the
complement of a strand written 5'-3' is written 3'-5', base for base underneath it
(fs-id2300016). The specific pairs are adenine with thymine and guanine with cytosine
(the base-pairing rule of the double helix, Biology 2e §14.2, that §14.3 builds on).

Inputs:
    sequence   the strand's bases, a string of A, T, G and C (case and spaces ignored)
    direction  how the strand is written: "5'-3'" or "3'-5'" (a prime, ′ or ’ all accepted)

Output:
    template                      {sequence, direction, written}: the strand as given
    complement.sequence           the paired base under each base of the strand, in the same order
    complement.direction          the opposite direction of the strand's
    complement.written            the complement with its ends labelled, e.g. "3'-...-5'"
    complement.sequence_5_to_3    the complement read from its own 5' end
    pairs                         [[base, paired base], ...] position by position
"""

_PAIRS = {"A": "T", "T": "A", "G": "C", "C": "G"}
_DIRECTIONS = {"5'-3'": "3'-5'", "3'-5'": "5'-3'"}


def run(inputs):
    sequence = _sequence(inputs["sequence"])
    direction = _direction(inputs["direction"])
    complement = "".join(_PAIRS[base] for base in sequence)
    opposite = _DIRECTIONS[direction]
    five_to_three = complement if opposite == "5'-3'" else complement[::-1]
    return {
        "template": {"sequence": sequence, "direction": direction, "written": _written(sequence, direction)},
        "complement": {
            "sequence": complement,
            "direction": opposite,
            "written": _written(complement, opposite),
            "sequence_5_to_3": five_to_three,
        },
        "pairs": [[a, b] for a, b in zip(sequence, complement)],
    }


def _sequence(value):
    if not isinstance(value, str):
        raise ValueError(f"sequence must be a string of bases, got {value!r}")
    bases = "".join(value.split()).upper()
    if not bases:
        raise ValueError("sequence is empty")
    bad = sorted({b for b in bases if b not in _PAIRS})
    if bad:
        raise ValueError(f"sequence {value!r} has letters that are not DNA bases (A, T, G, C): {bad}")
    return bases


def _direction(value):
    if not isinstance(value, str):
        raise ValueError(f"direction must be \"5'-3'\" or \"3'-5'\", got {value!r}")
    text = "".join(value.split())
    for mark in ("′", "’", "´", "`"):
        text = text.replace(mark, "'")
    text = text.replace("–", "-").replace("—", "-").replace("to", "-")
    if text in ("5-3", "3-5"):
        text = f"{text[0]}'-{text[2]}'"
    if text not in _DIRECTIONS:
        raise ValueError(f"direction must be \"5'-3'\" or \"3'-5'\", got {value!r}")
    return text


def _written(bases, direction):
    start, end = direction.split("-")
    return f"{start}-{bases}-{end}"
