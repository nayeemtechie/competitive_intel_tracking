"""Offline regression runner: real network connections fail, even with secrets."""
import os
import socket
import sys
import unittest
from unittest.mock import patch

def main():
    os.environ["INTEL_OFFLINE"]="1"
    # Prevent provider credentials from being used even when invoked locally.
    for name in ("OPENAI_API_KEY","ANTHROPIC_API_KEY","GEMINI_API_KEY","LLM_API_KEY","API_BUDGET_CONFIG","API_MAX_TOTAL_TOKENS","API_MAX_ESTIMATED_COST_USD","API_MAX_API_CALLS_PER_VENDOR","API_RATES_USD_JSON"):
        os.environ.pop(name,None)
    def deny(*args, **kwargs):
        raise AssertionError("Unexpected real network connection in offline regression")
    with patch.object(socket.socket,"connect",deny), patch.object(socket.socket,"connect_ex",deny), patch.object(socket,"getaddrinfo",deny):
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover("tests"))
    return 0 if result.wasSuccessful() else 1

if __name__=="__main__": sys.exit(main())
