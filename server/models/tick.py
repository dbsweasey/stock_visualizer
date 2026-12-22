from dataclasses import dataclass

@dataclass
class Tick:
    price: float
    symbol: str
    timestamp: float
    size: float = 0.0
    # Exchange trade id, used to avoid counting a trade twice after backfill
    id: int | None = None
