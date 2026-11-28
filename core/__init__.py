"""Core game rules API (Andrey's zone)."""
from contracts.contracts import CoreApi
from .boundary import validate_boundary
from .game import new_game, apply_turn
from .legal import find_legal_turn
from .game import expire_turn

__all__=['validate_boundary','new_game','apply_turn','find_legal_turn','expire_turn']
