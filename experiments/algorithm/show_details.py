"""Display event-aligned expected and actual results for selected scenarios."""
import sys
from engine import ALGORITHMS, evaluate
from metrics import exact_match
from scenarios import CASES


def main():
    ids = set(sys.argv[1:])
    for case in CASES:
        if ids and case.id not in ids:
            continue
        print(f"\n{case.id} ({case.group}): {case.description}")
        print("  Reference:", list(case.expected))
        for alg in ALGORITHMS:
            result = evaluate(case, alg)
            print(f"  {alg:3}:", [r.signature() for r in result], "OK" if exact_match(result, case.expected) else "DIFF")
            if alg == "C":
                print("      Reasons:", [r.reason for r in result])

if __name__ == "__main__":
    main()
