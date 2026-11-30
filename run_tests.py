#!/usr/bin/env python3
"""Automated Test Runner for SURYA-GRID Kanpur."""
import unittest
import sys
from pathlib import Path

def main():
    root_dir = Path(__file__).resolve().parent
    tests_dir = root_dir / "tests"
    print("=" * 60)
    print("RUNNING SURYA-GRID KANPUR AUTOMATED TEST SUITE")
    print(f"Directory: {tests_dir}")
    print("=" * 60)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(tests_dir), pattern="test_*.py")

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("=" * 60)
    print(f"Total Tests Run : {result.testsRun}")
    print(f"Successes       : {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures        : {len(result.failures)}")
    print(f"Errors          : {len(result.errors)}")
    print("=" * 60)

    if result.wasSuccessful():
        print("ALL TESTS PASSED WITH 100% SUCCESS!")
        return 0
    else:
        print("SOME TESTS FAILED.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
