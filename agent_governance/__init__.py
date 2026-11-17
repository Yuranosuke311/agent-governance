"""AI エージェントの自律開発を、検証つきのルールで縛る統治レイヤー。

PJ 固有のチェックは Finding と CheckContext を使って書く。
"""

from .model import Finding
from .source import CheckContext, SourceIndex

__all__ = ["CheckContext", "Finding", "SourceIndex"]
__version__ = "0.1.0"
