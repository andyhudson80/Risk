"""Risk-style multiplayer conquest engine and match server for program-controlled players. Standard library only."""
from .engine import Game, IllegalAction, Rules
from .board import TERRITORIES, CONTINENTS, NEIGHBOURS, EDGES

__all__ = ["Game", "IllegalAction", "Rules", "TERRITORIES", "CONTINENTS", "NEIGHBOURS", "EDGES"]
__version__ = "0.1.0"
