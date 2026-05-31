
"""
Test Runner Script
Runs all tests with organized pass/fail output
"""
import subprocess
import sys
import os

# Change to api directory
os.chdir(os.path.dirname(os.path.abspath(__file__)))

def run_tests():
    """Run pytest with clear output"""
    
    print("=" * 70)
    print(" MUST HIRE API - TEST RUNNER")
    print("=" * 70)
    print()
    
    # Run pytest with organized output
    cmd = [
        sys.executable, "-m", "pytest",
        "tests/",
        "-v",                    # Verbose
        "--tb=short",            # Short traceback
        "-r", "fEsxX",           # Show failed, Errors, skipped, xfailed, Xpassed
        "--no-header",           # No pytest header
        "--color=yes",           # Colors
        "-q",                    # Less verbose test names
    ]
    
    result = subprocess.run(cmd)
    return result.returncode


def run_specific_module(module_name):
    """Run tests for specific module"""
    
    print(f" Running tests for: {module_name}")
    print("-" * 50)
    
    cmd = [
        sys.executable, "-m", "pytest",
        f"tests/test_{module_name}.py",
        "-v",
        "--tb=short",
        "-r", "fEsxX",
        "--color=yes",
    ]
    
    result = subprocess.run(cmd)
    return result.returncode


if __name__ == "__main__":
    if len(sys.argv) > 1:
        # Run specific module
        module = sys.argv[1]
        exit(run_specific_module(module))
    else:
        # Run all tests
        exit(run_tests())
