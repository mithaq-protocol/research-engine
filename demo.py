"""Live demo: python3 demo.py "your question" """
import sys
from research_engine import ResearchEngine
q = sys.argv[1] if len(sys.argv) > 1 else "How do autonomous AI agents establish trust before transactions?"
card = ResearchEngine().research(q)
print(card.to_json())
