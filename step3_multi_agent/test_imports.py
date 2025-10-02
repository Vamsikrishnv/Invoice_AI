# test_imports.py
import sys

print("Python executable:", sys.executable)

# --- PyPDF2 test ---
try:
    import PyPDF2
    print("[OK] PyPDF2 version:", PyPDF2.__version__)
    from PyPDF2 import PdfReader
    print("[OK] PdfReader imported successfully")
except Exception as e:
    print("[FAIL] PyPDF2:", e)

# --- Box SDK test ---
try:
    import boxsdk
    from boxsdk import Client, OAuth2
    print("[OK] boxsdk imported successfully, version unknown (no __version__)")
except Exception as e:
    print("[FAIL] boxsdk:", e)

# --- Google GenAI test ---
try:
    import google.genai as genai
    print("[OK] google-genai imported successfully:", genai.__name__)
except Exception as e:
    print("[FAIL] google-genai:", e)
