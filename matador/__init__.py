"""
.. include:: ../README.md
"""

from .bot import Bot, Interaction
from .http import ApiError
from .selfbot import SelfBot

__all__ = ["ApiError", "Bot", "Interaction", "SelfBot"]
